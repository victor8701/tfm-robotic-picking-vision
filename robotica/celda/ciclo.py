"""Ciclo de la celda: el PC lleva cada caja por EGM a traves del puente y coordina la pinza con
RAPID por socket.

Uso (con el puente en marcha, primero el PC y despues RAPID):
    cd robotica
    python -m celda.ciclo celda/config_celda.json

El avance entre puntos se decide por posicion (tolerancias), nunca por tiempo. El periodo solo
marca el ritmo de envio del objetivo, que el puente necesita al menos cada 0,1 s.
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

_RAIZ = Path(__file__).resolve().parents[1]  # robotica/
sys.path.insert(0, str(_RAIZ))  # paquete nucleo
sys.path.insert(0, str(_RAIZ / "ros2" / "robotica_bimanual"))  # ClientePuente, sin rclpy

from nucleo.geometria import angulo, error_pose, interpolar  # noqa: E402
from robotica_bimanual.cliente_puente import ClientePuente  # noqa: E402
from robotica_bimanual.convertir import pose_desde_estado_puente  # noqa: E402

from .config import GIRO_PUENTE_RAD_S, HOLGURA_SUELTA_MAX_MM, VELOCIDAD_PUENTE_MM_S, Config, cargar  # noqa: E402
from . import avisos, memoria
from .percepcion import centro_parada, crear_fuente  # noqa: E402
from .planificacion import (  # noqa: E402
    Mesa, NoAgarrable, Reparto, SinSitio, Tramo, a_brida, altura_agarre, envolver_giro, planificar, validar_puntos)
from vision.visor import crear_visor, ejecutar_con_visor  # noqa: E402
from .rapid_puente import RapidPorPuente  # noqa: E402
from .socket_rapid import ServidorRapid  # noqa: E402

# Con que empieza la respuesta de T_COM a cada mensaje del PC (MOD_CajaPinza.mod, main_pinza). Sirve para reconocer una respuesta que llega
# tarde y es de otra pregunta.
_DATOS_PARA_LA_APP = ("ok",)
RESPUESTAS = {
    "caja": ("caja:",), "lote": ("lote:",), "tanda": ("tanda:",), "mesa": ("mesa:",), "reparto": ("reparto:",),
    "recogida": ("recogida:",), "agarre": ("agarre:",), "celda": ("celda:",), "camara": ("camara:",),
    "giro": ("giro_ok", "giro_mal"), "camara_info": ("camara_ok", "camara_mal"), "camara_lista": ("camara_ok", "camara_mal"),
    "medida": _DATOS_PARA_LA_APP, "puesta": _DATOS_PARA_LA_APP, "ocupacion": _DATOS_PARA_LA_APP,
    "adelante": _DATOS_PARA_LA_APP, "llena": _DATOS_PARA_LA_APP, "parar": _DATOS_PARA_LA_APP,
    "cerrar": ("cerrada", "fallo_pinza"), "abrir": ("abierta", "fallo_pinza"), "fin_caja": ("fin_ok", "fallo_egm"),
}
TODAS_LAS_RESPUESTAS = tuple(sorted({p for ps in RESPUESTAS.values() for p in ps}))


class Celda:
    # Espera maxima a las respuestas de RAPID a lote y giro. Contestan al instante: si no llega nada, el
    # modulo de RAPID es una version sin esos mensajes.
    ESPERA_PREGUNTA_S = 5.0
    # Sin datagramas del robot durante tanto tiempo, el EGM esta parado (ABORTAR de la app, Stop en RAPID...): se
    # deja de mandar objetivos en vez de esperar a que se agoten las iteraciones.
    ESPERA_EGM_PARADO_S = 3.0
    # Respuesta de RAPID a cerrar, abrir y fin_caja (la mas larga, fin_caja, tarda como mucho tiempoConv + 10 s).
    ESPERA_RESPUESTA_S = 40.0
    # Mientras espera el arranque de la tanda, cada cuanto se pregunta a RAPID la carpeta de fotos que ha elegido la app y cada cuanto se le
    # vuelve a dar la lista de carpetas del PC.
    ESPERA_CAMARA_S = 1.0
    ESPERA_LISTA_CAMARA_S = 30.0
    # Cada cuanto se pregunta a RAPID si ha llegado una caja, y como mucho cada cuanto se le cuenta la medida en curso.
    PAUSA_CAJA_S = 0.2
    PAUSA_MEDIDA_S = 0.25
    # Reset y Play en RobotStudio recrean el socket de T_COM: si el PC arranca antes, su primera pregunta se pierde en el socket viejo. Se
    # pregunta «caja» con esta espera cada vez y se aguanta sin respuesta hasta ESPERA_ARRANQUE_S antes de darlo por parado.
    ESPERA_CAJA_S = 4.0
    ESPERA_ARRANQUE_S = 90.0
    # Mientras RAPID dice que aun no hay caja, cada cuanto se le recuerda al usuario a que se espera.
    AVISO_SIN_CAJA_S = 20.0
    # Tras «adelante», lo que se espera a que T_ROB1 abra el EGM antes de dar el error (si no, el PC se quedaria esperando para siempre).
    ESPERA_EGM_S = 30.0
    # Una pregunta a RAPID contesta en milisegundos: si tarda mas de esto se avisa (ayuda a ver donde se va el tiempo).
    AVISO_LENTA_S = 1.5

    def __init__(self, cfg: Config, fuente, puente, rapid: ServidorRapid):
        self.cfg = cfg
        self.fuente = fuente
        self.puente = puente
        self.rapid = rapid
        self._n_rapid: int | None = None  # cajas de la tanda segun RAPID (la app del FlexPendant), tras 'lote'
        self._mesa: Mesa | None = None    # zona de deposito segun RAPID (la app), tras 'mesa'
        self._reparto: Reparto | None = None   # donde va cada caja en la mesa
        self._hasta_llenar = False        # app: modoTanda 1, sin numero de cajas, hasta que una no quepa
        self._seguir_llenando = False     # app: seguir con lo que ya habia en la mesa (por defecto, de cero)
        self._llena = False
        self._medida_enviada: tuple[float, int] = (0.0, -1)   # cuando se conto la ultima medida y en que estado
        # Funcion opcional que recibe un dict por cada hecho (inicio, caja, pinza, fin): el nodo de ROS 2 lo publica en /celda/estado.
        self.informar = None
        # Carpeta de fotos de ensayo (camara.raiz_carpetas): la elige la app, la lista la da el PC. None = aun no se ha preguntado.
        self._camara_ok = True
        self._camara_carpeta: str | None = None
        self._camara_t = 0.0
        self._camara_lista_t: float | None = None
        self._tiradas = 0                 # respuestas atrasadas de RAPID que se han tirado (solo se avisan las primeras)
        self._lentas = 0                  # preguntas que RAPID ha contestado despacio (solo se avisan las primeras)
        self._cuerda_json = getattr(cfg, "cuerda_altura", None)   # celda.cuerda_altura_mm del JSON: vale si RAPID no esta en agarreModo 2
        self._cuerda_de_rapid = False     # la cuerda que se usa viene de RAPID (agarreModo 2) y no del JSON

    def _informar(self, **datos) -> None:
        if self.informar is not None:
            try:
                self.informar(datos)
            except Exception:   # noqa: BLE001 - informar nunca debe parar el ciclo
                pass

    def ejecutar(self) -> None:
        self._informar(evento="inicio")
        self._vaciar_respuestas(0.15)       # lo que T_COM contestara a una ejecucion anterior del PC no es de esta
        i = 0
        while True:
            try:
                hay_caja = self._esperar_caja()
            except ConnectionError as e:    # Reset y Play (o parar y arrancar) cierra el socket de T_COM
                if i > 0:
                    raise RuntimeError("RAPID se ha reiniciado a mitad de la tanda (Reset y Play): vuelve a lanzar el PC") from e
                print("Celda: RAPID se ha reiniciado (Reset y Play). Aun no habia ninguna caja hecha: vuelvo a esperarle...")
                self.rapid.esperar_cliente()
                self._vaciar_respuestas(0.15)
                continue
            if not hay_caja:
                print(f"Celda: tanda terminada: {i} en la mesa.")
                break                       # RAPID dice que no vienen mas
            if not self._caja(i):
                break                       # mesa llena: fin normal de la tanda
            i += 1
            # Caja a caja (caja.csv de una linea), el numero se puede cambiar durante la tanda: manda el caja:fin de RAPID.
            if not getattr(self.fuente, "por_caja", False) and i >= self._total_cajas():
                break
        self.rapid.enviar("fin_programa")
        self._informar(evento="fin", cajas=i, llena=self._llena)

    def _total_cajas(self) -> int:
        """Cajas de la tanda. La cuenta la lleva RAPID (la ajusta la app del FlexPendant): se pregunta con
        'lote' al empezar la primera caja. En simulacion, ademas, RAPID escribe caja.csv con una linea por
        caja y las dos cuentas deben coincidir. Hay que llamarlo despues de empezar la primera caja:
        antes, RAPID puede no haber escrito aun el fichero."""
        total = getattr(self.fuente, "total", lambda: None)()
        if self._n_rapid is None:
            return int(total) if total is not None else self.cfg.n_cajas
        if total is not None and int(total) != self._n_rapid:
            raise RuntimeError(f"caja.csv tiene {int(total)} cajas y RAPID va a hacer {self._n_rapid}: "
                               "el fichero no es de esta tanda")
        return self._n_rapid

    def _respuesta(self, mensaje: str, espera: float) -> str:
        """La respuesta de RAPID a `mensaje`. El puente reenvia los bytes tal cual, sin numerar ni separar mensajes: si el PC pregunto cuando
        T_COM no estaba en marcha (antes de Play, o tras un Stop), T_COM contesta tarde, ya con otra pregunta en curso. Una respuesta que es
        de otra pregunta se tira (y se avisa) y se sigue esperando la buena; una que no es de ninguna se devuelve para que quien pregunto
        diga que no la entiende. TimeoutError si la buena no llega en `espera` segundos."""
        propias = RESPUESTAS.get(mensaje.split(":")[0])
        fin = time.monotonic() + espera
        while True:
            r = self.rapid.recibir(max(fin - time.monotonic(), 0.05))
            if propias is None or r.startswith(propias) or not r.startswith(TODAS_LAS_RESPUESTAS):
                return r
            self._tiradas += 1
            if self._tiradas <= 3:
                print(f"Celda: tiro la respuesta atrasada {r[:40]!r} (es de una pregunta anterior; ahora espero la de '{mensaje.split(':')[0]}').")

    def _preguntar(self, mensaje: str, espera: float | None = None) -> str:
        espera = self.ESPERA_PREGUNTA_S if espera is None else espera
        t0 = time.monotonic()
        self.rapid.enviar(mensaje)
        try:
            r = self._respuesta(mensaje, espera)
            lenta = time.monotonic() - t0
            if lenta > self.AVISO_LENTA_S and self._lentas < 5:
                self._lentas += 1
                print(f"Celda: RAPID ha tardado {lenta:.1f} s en contestar a '{mensaje.split(':')[0]}' (lo normal es una fraccion de segundo).")
            return r
        except TimeoutError as e:
            raise RuntimeError(f"RAPID no contesta a '{mensaje.split(':')[0]}' en {espera:g} s: o T_COM tiene un "
                               "MOD_CajaPinza antiguo sin ese mensaje (cargalo en T_ROB1 y T_COM), o T_COM esta parado (mira en RobotStudio "
                               "que T_ROB1 y T_COM esten en marcha y no «stopped», y el Event log: un error de T_COM deja el socket abierto "
                               "sin contestar)") from e

    def _sincronizar_lote(self) -> None:
        """Pregunta a RAPID cuantas cajas tiene la tanda y en que modo esta (los ajusta la app del
        FlexPendant): asi el PC no puede discrepar ni en la cuenta ni en el modo."""
        r = self._preguntar("lote")
        partes = r.split(":")
        if len(partes) != 3 or partes[0] != "lote" or partes[2] not in ("sim", "real") or not partes[1].isdigit():
            raise RuntimeError(f"RAPID respondio {r!r} a 'lote' (se esperaba lote:<n>:<sim|real>)")
        if (partes[2] == "sim") != self.cfg.modo_simulacion:
            raise RuntimeError(
                "RAPID esta en modo " + ("simulacion" if partes[2] == "sim" else "real") + " y el PC en "
                + ("simulacion" if self.cfg.modo_simulacion else "real")
                + " (modo_simulacion de la configuracion): cambia uno de los dos")
        self._n_rapid = int(partes[1])
        if self._n_rapid < 1:
            raise RuntimeError("RAPID dice que la tanda tiene 0 cajas")
        modo, seguir = self._numeros("tanda", "tanda", "tanda:<modoTanda>:<seguirLlenando>", 2)
        self._hasta_llenar, self._seguir_llenando = modo == 1.0, seguir == 1.0
        self._leer_mesa()
        self._leer_ajustes()

    def _actualizar_mesa(self) -> None:
        """La zona de la mesa se puede cambiar de tamano durante la tanda (simulacion): se vuelve a pedir con cada caja y las ya
        puestas siguen donde estan."""
        vieja = self._mesa
        self._leer_mesa()
        if self._mesa != vieja and self._reparto is not None:
            self._reparto.cambiar_mesa(self._mesa)
            print(f"Celda: la zona de la mesa es ahora de {self._mesa.largo:g} x {self._mesa.ancho:g} mm")

    def _leer_mesa(self) -> None:
        """Pide a RAPID la zona de la mesa donde se dejan las cajas y los limites del robot (los pone la app del
        FlexPendant; los limites son PERS de MOD_CajaPinza.mod). El limite del EGM y el alcance se aplican a todos
        los puntos que se manden; la ventana por eje se deriva del limite (100 mm menos, como en la configuracion)."""
        r = self._preguntar("mesa")
        partes = r.split(":")
        esperado = "mesa:<x0>:<y0>:<largo>:<ancho>:<z>:<hueco>:<egmMaxPos>:<alcanceMax>"
        if len(partes) != 9 or partes[0] != "mesa":
            raise RuntimeError(f"RAPID respondio {r!r} a 'mesa' (se esperaba {esperado})")
        try:
            x0, y0, largo, ancho, z, hueco, egm_max, alcance = (float(v) for v in partes[1:])
        except ValueError:
            raise RuntimeError(f"RAPID respondio {r!r} a 'mesa' (se esperaba {esperado})") from None
        if largo == 0.0 or ancho == 0.0 or hueco < 0.0 or egm_max <= 100.0 or alcance <= 0.0:
            raise RuntimeError(f"Medidas de la mesa no validas en RAPID: {r!r}")
        giro, junta, ancho_dedo, radio_base = self._numeros(
            "reparto", "reparto", "reparto:<mesaGiro>:<mesaJunta>:<anchoDedo>:<radioBase>", 4)
        if junta < 0.0 or ancho_dedo < 0.0 or radio_base < 0.0:
            raise RuntimeError("Ajustes del reparto no validos en RAPID: mesaJunta, anchoDedo y radioBase no pueden ser negativos")
        # (x0, y0) es la esquina que se mide; el signo de largo y ancho dice hacia donde sigue la mesa
        self._mesa = Mesa.desde_esquina(x0, y0, largo, ancho, z, hueco, giro, junta, ancho_dedo)
        self.cfg = replace(self.cfg, desviacion_egm_max=egm_max, alcance_max=alcance, ventana_semiancho=egm_max - 100.0,
                           z_mesa=z, radio_base=radio_base)

    def _numeros(self, mensaje: str, nombre: str, esperado: str, n: int, opcionales: int = 0) -> list[float]:
        """Pide a RAPID un grupo de ajustes y devuelve sus n numeros (formato nombre:v1:v2:...), mas hasta `opcionales` que una version
        antigua de MOD_CajaPinza.mod no manda (entonces la lista es mas corta)."""
        r = self._preguntar(mensaje)
        partes = r.split(":")
        if not n + 1 <= len(partes) <= n + 1 + opcionales or partes[0] != nombre:
            raise RuntimeError(f"RAPID respondio {r!r} a '{mensaje}' (se esperaba {esperado})")
        try:
            return [float(v) for v in partes[1:]]
        except ValueError:
            raise RuntimeError(f"RAPID respondio {r!r} a '{mensaje}' (se esperaba {esperado})") from None

    def _leer_ajustes(self) -> None:
        """Pide a RAPID los ajustes de puesta en marcha (ventana Parametros de la app; son PERS de MOD_CajaPinza.mod):
        recogida, agarre y celda (alturas, herramienta, punto seguro, velocidad y suelo). Los valores incoherentes se
        rechazan aqui, antes de mover nada."""
        modo, x, y, tol_x, tol_y, off_x, off_y, off_giro, t_cam = self._numeros(
            "recogida", "recogida", "recogida:<modo>:<x>:<y>:<tolX>:<tolY>:<offX>:<offY>:<offGiro>:<tMaxCamara>", 9)
        if modo not in (0.0, 1.0) or tol_x < 0.0 or tol_y < 0.0 or t_cam < 0.0:
            raise RuntimeError("Ajustes de recogida no validos en RAPID: revisa modo, tolerancias y tiempo de camara")
        a_modo, porc, hund, minimo, solape, apertura, grosor, giro_pinza = self._numeros(
            "agarre", "agarre", "agarre:<modo>:<porcentaje>:<hundimiento>:<minimo>:<solape>:<apertura>:<grosor>:<giroPinza>", 8)
        # agarreModo 2 = por la cuerda: agarreHundimiento pasa a ser los mm de la cuerda SOBRE la tapa
        cuerda = a_modo == 2.0
        if (a_modo not in (0.0, 1.0, 2.0) or not 0.0 < porc <= 100.0 or hund < 0.0 or minimo < 0.0 or solape < 0.0
                or apertura < 0.0 or grosor < 0.0):
            raise RuntimeError("Ajustes de agarre no validos en RAPID: revisa modo, porcentaje, alturas y medidas de la pinza")
        valores = self._numeros(
            "celda", "celda", "celda:<zCinta>:<margenAprox>:<tcpZ>:<seguroX>:<seguroY>:<seguroZ>:<velocidad>:<zMinima>[:<holguraSuelta>]",
            8, opcionales=1)
        z_cinta, margen, tcp_z, seg_x, seg_y, seg_z, velocidad, z_minima = valores[:8]
        holgura = valores[8] if len(valores) > 8 else 0.0     # un MOD_CajaPinza.mod antiguo no la manda
        if margen < 0.0 or tcp_z <= 0.0 or not 1.0 <= velocidad <= VELOCIDAD_PUENTE_MM_S or z_minima < 0.0:
            raise RuntimeError("Ajustes de la celda no validos en RAPID: revisa margen, tcpZ, velocidad "
                               f"(1 a {VELOCIDAD_PUENTE_MM_S:g} mm/s) y zMinima")
        if not 0.0 <= holgura <= HOLGURA_SUELTA_MAX_MM:
            raise RuntimeError(f"holguraSuelta de RAPID no valida ({holgura:g} mm): tiene que estar entre 0 y {HOLGURA_SUELTA_MAX_MM:g} mm")
        self.cfg = replace(
            self.cfg,
            recogida_modo="camara" if modo == 1.0 else "fija", centro_recogida=(x, y), recogida_tol=(tol_x, tol_y),
            camara_offset=(off_x, off_y), camara_offset_giro=off_giro, t_max_camara=t_cam,
            agarre_modo="tapa" if a_modo == 1.0 else "porcentaje", agarre_porcentaje=porc, agarre_hundimiento=hund,
            agarre_minimo=minimo, solape_minimo=solape, apertura_pinza=apertura, grosor_dedo=grosor, giro_pinza=giro_pinza,
            # sin modo cuerda en RAPID, vale lo que diga el JSON del PC (celda.cuerda_altura_mm), si lo hay
            cuerda_altura=hund if cuerda else self._cuerda_json, holgura_suelta=holgura,
            z_cinta=z_cinta, margen_aproximacion=margen, largo_herramienta_mm=tcp_z, ventana_inicio=(seg_x, seg_y, seg_z),
            velocidad=velocidad, z_minima=z_minima)
        self._cuerda_de_rapid = cuerda
        configurar = getattr(self.fuente, "configurar", None)
        if configurar is not None:   # la camara usa la altura de la cinta, el punto de recogida y la espera maxima de RAPID
            configurar(self.cfg)
        if self._mesa is not None and self.cfg.grosor_dedo > 0.0 and self._mesa.hueco < self.cfg.grosor_dedo:
            raise RuntimeError(f"El hueco entre cajas ({self._mesa.hueco:g} mm, mesaHueco) es menor que el grosor del "
                               f"dedo ({self.cfg.grosor_dedo:g} mm, grosorDedo): la pinza no puede entrar entre dos cajas")

    def _resolver_recogida(self, caja):
        """Donde esta la caja que se va a agarrar. Simulacion: la que da el sensor de final de cinta (se calcula con
        la medida y el giro de la caja y con recogidaX). Real, 'fija': el punto recogidaX/recogidaY para todas.
        Real, 'camara': el de la camara mas su correccion, y solo si cae dentro de la zona permitida (si no, el PC
        se para: nunca se cae al punto fijo a ciegas). La camara tambien corrige el giro."""
        cfg = self.cfg
        if cfg.modo_simulacion:
            if cfg.sensor_cinta_y is None:
                return caja
            x = cfg.centro_recogida[0]
            if getattr(self.fuente, "por_caja", False) and caja.centro is not None:     # lo ancho de la cinta: el de caja.csv
                x = caja.centro[0]
            return replace(caja, centro=centro_parada(caja.largo, caja.ancho, caja.giro_deg, x, cfg.sensor_cinta_y))
        if cfg.recogida_modo == "fija":
            return replace(caja, centro=cfg.centro_recogida)
        if caja.centro is None:
            if getattr(self.fuente, "es_fija", False):
                raise RuntimeError("RAPID tiene la posicion de la caja en Camara y este PC no tiene camara (percepcion.caja_fija): "
                                   "pon Posicion de la caja = Fija en la app (Parametros > Recogida)")
            raise RuntimeError("Recogida en modo camara y la camara no ha dado la posicion de la caja")
        x = caja.centro[0] + cfg.camara_offset[0]
        y = caja.centro[1] + cfg.camara_offset[1]
        dx, dy = x - cfg.centro_recogida[0], y - cfg.centro_recogida[1]
        if abs(dx) > cfg.recogida_tol[0] or abs(dy) > cfg.recogida_tol[1]:
            fuera = (f"La camara pone la caja en ({x:.0f}, {y:.0f}), a ({dx:+.0f}, {dy:+.0f}) mm del punto de recogida "
                     f"({cfg.centro_recogida[0]:g}, {cfg.centro_recogida[1]:g}), fuera de la zona permitida "
                     f"(+-{cfg.recogida_tol[0]:g}, +-{cfg.recogida_tol[1]:g} mm, recogidaTolX/Y)")
            if cfg.recogida_estricta:
                raise RuntimeError(fuera + ": no me muevo")
            print(f"Celda: !!! {fuera}. Voy igualmente (recogida_estricta = false): la camara puede estar mal calibrada !!!")
        return replace(caja, centro=(x, y), giro_deg=envolver_giro(caja.giro_deg + cfg.camara_offset_giro))

    def _comprobar_caja(self, caja, n: int) -> None:
        """Rechaza la caja n antes de moverla si la pinza no puede agarrarla (altura, apertura)."""
        try:
            altura_agarre(caja, self.cfg)
        except NoAgarrable as e:
            raise RuntimeError(f"La caja {n} no se puede agarrar: {e}") from None

    def _paso_limitado(self, origen, objetivo, t_s: float):
        """Pose intermedia hacia el objetivo yendo como mucho a cfg.velocidad (mm/s) y, en el giro, a la fraccion
        correspondiente de la velocidad de giro del puente. t_s: segundos desde que se salio de origen."""
        v = self.cfg.velocidad
        dist = float(np.linalg.norm(np.asarray(objetivo.t) - np.asarray(origen.t)))
        giro = angulo(origen.q, objetivo.q)
        duracion = max(dist / v, giro / (GIRO_PUENTE_RAD_S * v / VELOCIDAD_PUENTE_MM_S))
        if duracion <= 0.0:
            return objetivo
        return interpolar(origen, objetivo, min(1.0, t_s / duracion))

    def _preparar_mesa(self) -> None:
        """Empieza el reparto de la mesa: de cero o, si la app pide seguir llenando, con lo guardado. Con un numero fijo de cajas
        conocidas de antemano (caja.csv de la simulacion) se comprueba la tanda entera antes de mover nada: si alguna no cabe, se
        para aqui con el motivo. Con camara o hasta llenar, las medidas llegan caja a caja."""
        self._reparto = Reparto(self._mesa)
        if self.cfg.estado_mesa:
            if self._seguir_llenando:
                try:
                    self._reparto.puestas = memoria.cargar(self.cfg.estado_mesa, self._mesa)
                except ValueError as e:
                    raise RuntimeError(f"No puedo seguir llenando: {e}. Vacia la mesa y empieza de cero") from None
                print(f"Celda: sigo llenando, ya hay {self._reparto.colocadas} cajas en la mesa")
            else:
                memoria.guardar(self.cfg.estado_mesa, self._mesa, [])
        elif self._seguir_llenando:
            raise RuntimeError("No puedo seguir llenando: este PC no guarda lo que hay en la mesa (estado_mesa)")
        self._publicar_mesa(range(self._reparto.colocadas))
        total_conocido = getattr(self.fuente, "total", lambda: None)()
        if total_conocido is None or self._hasta_llenar:
            return
        prueba = self._reparto.copia()
        for j in range(int(total_conocido)):
            caja = self._resolver_recogida(self.fuente.leer(j))
            self._comprobar_caja(caja, j + 1)
            try:
                prueba.colocar(caja, self.cfg)
            except SinSitio as e:
                # la causa va primero y corta: de este mensaje la app del FlexPendant solo ensena los 70 primeros caracteres
                resto = " Agranda la zona, reduce el hueco o la junta, o baja el numero de cajas." if e.causa == "llena" else ""
                raise RuntimeError(f"{e.resumen} (caja {j + 1} de {int(total_conocido)}). {e.detalle}{resto}") from None

    # ---------------------------------------------------------------- lo que se le cuenta a la app (por RAPID)
    def _decir(self, mensaje: str) -> None:
        r = self._preguntar(mensaje)
        if r != "ok":
            raise RuntimeError(f"RAPID respondio {r!r} a '{mensaje.split(':')[0]}', se esperaba 'ok'")

    def _publicar_caja(self, k: int, en_camino: bool = False) -> None:
        """La caja k (desde 0) de la mesa. en_camino: aun no esta, es donde la va a dejar: va con el alto en negativo y la app
        la pinta en azul hasta que llega la buena."""
        x, y, largo, ancho, alto, giro = self._reparto.descripcion(k)
        self._decir(f"puesta:{k + 1}:{x:.0f}:{y:.0f}:{largo:.0f}:{ancho:.0f}:{-alto if en_camino else alto:.0f}:{giro:.1f}")

    def _publicar_mesa(self, nuevas) -> None:
        """Las cajas de la mesa (indices desde 0) y cuanto esta ocupada, para la vista de la app."""
        for k in nuevas:
            self._publicar_caja(k)
        self._decir(f"ocupacion:{self._reparto.colocadas}:{self._reparto.ocupacion():.0f}")

    def _avisar_medida(self, estado: int, muestras: int, caja) -> None:
        """La medida en curso, para la app: cuando cambia de estado y, si no, cada PAUSA_MEDIDA_S como mucho."""
        ahora = time.monotonic()
        if estado == self._medida_enviada[1] and estado != 3 and ahora - self._medida_enviada[0] < self.PAUSA_MEDIDA_S:
            return
        self._medida_enviada = (ahora, estado)
        if caja is None:
            valores = "0:0:0:0:0:0"
        else:
            x, y = caja.centro if caja.centro is not None else self.cfg.centro_recogida
            valores = f"{caja.largo:.0f}:{caja.ancho:.0f}:{caja.alto:.0f}:{caja.giro_deg:.1f}:{x:.0f}:{y:.0f}"
        self._decir(f"medida:{estado}:{muestras}:{valores}")

    def _parar_en_rapid(self, motivo: str) -> None:
        """Antes de abrir el EGM: dice a RAPID que pare y por que (lo ensena la app). Nunca tapa el error original."""
        try:
            self._decir("parar:" + motivo.replace("\n", " ").replace(":", ",")[:70])
        except Exception:   # noqa: BLE001
            pass

    @staticmethod
    def _avisar(lineas: list[str]) -> None:
        """Los avisos de arranque (celda.avisos): siempre, en consola y antes de mover nada."""
        for linea in lineas:
            print("Celda: " + linea)

    def _avisar_giro(self, caja) -> None:
        """Cuenta a RAPID el giro de la caja que ha leido el PC; la app lo muestra junto al que puso RAPID."""
        r = self._preguntar(f"giro:{caja.giro_deg:.1f}")
        if r != "giro_ok":
            raise RuntimeError(f"RAPID respondio {r!r} al giro, se esperaba 'giro_ok'")

    def _esperar_caja(self) -> bool:
        """Espera a que RAPID diga que hay una caja al final de la cinta (sensor o boton). El EGM aun esta cerrado.

        Se aguanta que T_COM tarde en contestar: tras Reset y Play de RobotStudio su socket se recrea y el puente sigue dando por conectado el
        viejo un momento. Se vuelve a preguntar hasta ESPERA_ARRANQUE_S y, al terminar, se tiran las respuestas atrasadas para que ninguna se
        tome por la de la pregunta siguiente."""
        fin = time.monotonic() + self.ESPERA_ARRANQUE_S
        avisado = False
        confirmando = False
        ultimo_aviso = time.monotonic()
        while True:
            try:
                r = self._preguntar("caja", self.ESPERA_CAJA_S)
            except RuntimeError as e:
                if not isinstance(e.__cause__, TimeoutError):
                    raise
                confirmando = False
                if time.monotonic() >= fin:
                    raise RuntimeError(f"{e} (llevo {self.ESPERA_ARRANQUE_S:g} s preguntando)") from e.__cause__
                if not avisado:
                    print("Celda: RAPID (T_COM) aun no contesta; sigo preguntando. ¿Esta el programa en marcha (Play) en T_ROB1 y T_COM? "
                          "Si acabas de dar Reset y Play, es normal...")
                    avisado = True
                continue
            if r.startswith("caja:fin"):
                return False
            if r.startswith("caja:si"):
                if confirmando:
                    return True
                # Una respuesta «si» puede ser de cuando RAPID aun no tenia la caja o ya la habia dado: se tira lo atrasado y se pregunta
                # otra vez antes de medir (un «adelante» dado sin que T_ROB1 lo espere se pierde y la tanda se para a los 65 s).
                self._vaciar_respuestas()
                confirmando = True
                continue
            confirmando = False
            if not r.startswith("caja:no"):
                raise RuntimeError(f"RAPID respondio {r!r} a 'caja' (se esperaba caja:no o caja:si:<n>)")
            if time.monotonic() - ultimo_aviso >= self.AVISO_SIN_CAJA_S:
                print("Celda: RAPID dice que aun no hay caja. Pulsa INICIAR y CAJA EN POSICION en la app (o activa CajaEnRecogida; con "
                      "cajas a mano, PONER CAJA) si aun no lo has hecho; sigo esperando.")
                ultimo_aviso = time.monotonic()
            self._sincronizar_camara()
            time.sleep(self.PAUSA_CAJA_S)

    def _vaciar_respuestas(self, espera: float = 0.1) -> None:
        """Tira lo que RAPID haya contestado tarde a preguntas anteriores (como mucho unas pocas)."""
        for _ in range(10):
            try:
                self.rapid.recibir(espera)
            except TimeoutError:
                return

    def _caja(self, i: int) -> bool:
        """La caja que ha llegado: medirla, buscarle sitio y, si cabe, llevarla. False si no cabe (mesa llena). Todo lo que se
        puede comprobar se comprueba antes de decir «adelante», con el robot quieto y sin EGM."""
        # Cuanto tarda cada fase desde que RAPID da la caja por lista: T_ROB1 espera la decision como mucho tMaxCamara + tMaxPc.
        t_caja = t_fase = time.monotonic()
        fases: list[str] = []

        def fase(nombre: str) -> None:
            nonlocal t_fase
            ahora = time.monotonic()
            fases.append(f"{nombre} {ahora - t_fase:.1f} s")
            t_fase = ahora

        try:
            if i == 0:
                self._sincronizar_lote()
                fase("ajustes")
                self._avisar(avisos.avisos_de_ajustes(self.cfg, self.fuente, self._cuerda_de_rapid))
            elif self.cfg.modo_simulacion and getattr(self.fuente, "por_caja", False):
                self._actualizar_mesa()
            self._medida_enviada = (0.0, -1)
            medir = getattr(self.fuente, "medir", None)
            if medir is not None:
                caja = medir(i, self._avisar_medida)
            else:                                   # una fuente sin medida: una lectura es la caja
                caja = self.fuente.leer(i)
                self._avisar_medida(3, 1, caja)
            fase("medida")
            if i == 0:
                self._avisar(avisos.avisos_de_caja(self.cfg, self.fuente, caja))
                self._preparar_mesa()
            caja = self._resolver_recogida(caja)
            self._comprobar_caja(caja, i + 1)
            self._avisar_giro(caja)
            try:
                destino = self._reparto.colocar(caja, self.cfg)
            except SinSitio as e:
                if self._reparto.colocadas == 0:
                    raise RuntimeError(f"{e.resumen}. {e.detalle}") from None
                self._llena = True
                motivo = "" if e.causa == "llena" else f" ({e.resumen})"
                print(f"Celda: mesa llena con {self._reparto.colocadas} cajas ({self._reparto.ocupacion():.0f} % ocupada). La caja "
                      f"{caja.largo:.0f} x {caja.ancho:.0f} x {caja.alto:.0f} mm se queda en la cinta{motivo}.")
                self._decir("llena")
                self._informar(evento="llena", cajas=self._reparto.colocadas, ocupacion=round(self._reparto.ocupacion(), 1))
                return False
            tramos = planificar(caja, self.cfg, destino)
            validar_puntos(tramos, self.cfg)
            sin_fin = self._hasta_llenar or getattr(self.fuente, "por_caja", False)
            total = "hasta llenar" if self._hasta_llenar else "" if sin_fin else f"de {self._total_cajas()}"
        except (RuntimeError, ValueError, IndexError, FileNotFoundError) as e:
            self._parar_en_rapid(str(e))
            raise
        donde = "" if caja.centro is None else (f", recoge en ({caja.centro[0]:.0f}, {caja.centro[1]:.0f}), a "
                                                f"{(caja.centro[0] ** 2 + caja.centro[1] ** 2) ** 0.5:.0f} mm de la base")
        donde += f", la coge a {altura_agarre(caja, self.cfg):.0f} mm de su base"
        print(f"Celda: caja {i + 1}{' ' + total if total else ''} ({caja.largo:.0f} x {caja.ancho:.0f} x {caja.alto:.0f} mm, giro {caja.giro_deg:.0f} "
              f"grados{donde}) -> mesa ({destino.x:.0f}, {destino.y:.0f})" + ("" if destino.por_arriba else ", entrando de lado"))
        self._informar(evento="caja", n=i + 1, total=None if sin_fin else self._total_cajas(), largo=caja.largo,
                       ancho=caja.ancho, alto=caja.alto, giro=caja.giro_deg,
                       x=None if caja.centro is None else caja.centro[0], y=None if caja.centro is None else caja.centro[1],
                       destino=[destino.x, destino.y])
        fase("reparto")
        self._publicar_caja(self._reparto.colocadas - 1, en_camino=True)
        self._decir("adelante")
        print(f"Celda: 'adelante' dado a los {time.monotonic() - t_caja:.1f} s de dar RAPID la caja por lista ({', '.join(fases)}). "
              "Espero a que T_ROB1 abra el EGM.")
        self._esperar_arranque_egm()
        for tramo in tramos:
            self._seguir(tramo)
            if tramo.accion_final == "cerrar":
                self._pedir("cerrar", "cerrada")
            elif tramo.accion_final == "abrir":
                self._pedir("abrir", "abierta")
                if self.cfg.estado_mesa:       # ya esta en la mesa: se guarda aunque algo falle despues
                    memoria.guardar(self.cfg.estado_mesa, self._mesa, self._reparto.puestas)
                self._publicar_mesa([self._reparto.colocadas - 1])
            elif tramo.accion_final == "fin_caja":
                # RAPID espera a que el EGM termine (el robot queda convergido en la salida unos
                # segundos, sin que el PC haga nada) y contesta fin_ok: sin esa respuesta, la
                # siguiente orden podria llegar pegada a esta en el socket.
                self._pedir("fin_caja", "fin_ok")
        return True

    def _esperar_arranque_egm(self) -> dict:
        """Espera a que RAPID arranque la sesion EGM de la caja: los datagramas aumentan."""
        base = None
        fin = time.monotonic() + self.ESPERA_EGM_S
        while True:
            e = self.puente.estado()
            if e.get("estado") == "fallo":
                raise RuntimeError(f"puente en fallo antes de la caja: {e.get('codigo')}")
            ciclos = int(e.get("ciclos", 0))
            if base is None:
                base = ciclos
            elif ciclos > base + 5:
                return e
            if time.monotonic() >= fin:
                raise RuntimeError(f"RAPID contesto 'ok' a 'adelante' pero el EGM no ha arrancado en {self.ESPERA_EGM_S:g} s. Mira en el "
                                   "FlexPendant si T_ROB1 sigue en marcha: si ya habia salido «El PC no ha contestado a la caja», "
                                   "'adelante' llego tarde y hay que dar Reset y Play")
            time.sleep(self.cfg.periodo_s)

    # ---------------------------------------------------------------- carpeta de fotos de ensayo (la elige la app)
    def _camara_activa(self) -> bool:
        """Solo en Real, con camara.raiz_carpetas, con una fuente que sepa cambiar de carpeta y antes de que empiece la tanda (despues, la app ya
        no deja cambiar los ajustes)."""
        return (self._camara_ok and self._n_rapid is None and not self.cfg.modo_simulacion
                and bool((self.cfg.camara or {}).get("raiz_carpetas")) and hasattr(self.fuente, "usar_carpeta"))

    def _sincronizar_camara(self) -> None:
        """Mientras el PC espera a que arranque la tanda: da a la app la lista de carpetas de fotos (camara_lista), pregunta cual ha elegido
        (camara), la abre y le dice cuantas fotos tiene (camara_info). Un RAPID sin estos mensajes (modulo antiguo) lo desactiva con un aviso."""
        if not self._camara_activa():
            return
        ahora = time.monotonic()
        if ahora - self._camara_t < self.ESPERA_CAMARA_S:
            return
        self._camara_t = ahora
        try:
            if self._camara_lista_t is None or ahora - self._camara_lista_t >= self.ESPERA_LISTA_CAMARA_S:
                self._camara_lista_t = ahora
                self._dar_lista_de_carpetas()
            r = self._preguntar("camara")
            if not r.startswith("camara:"):
                raise RuntimeError(f"RAPID respondio {r!r} a 'camara'")
            carpeta = r[len("camara:"):].strip()
            if carpeta != self._camara_carpeta:
                self._abrir_carpeta(carpeta)
        except RuntimeError as e:
            self._camara_ok = False
            print(f"Celda: sin carpeta de fotos desde la app ({e})")

    def _raiz_carpetas(self) -> Path:
        return Path(self.cfg.camara["raiz_carpetas"])

    def _dar_lista_de_carpetas(self) -> None:
        from vision.proveedores import listar_carpetas, trocear_nombres
        nombres = listar_carpetas(self._raiz_carpetas())
        trozos, omitidos = trocear_nombres(nombres)
        if omitidos and self._camara_carpeta is None:
            print(f"Celda: {omitidos} carpetas de fotos no caben en la lista de la app (3 mensajes de 65 caracteres)")
        for k in (1, 2, 3):
            r = self._preguntar(f"camara_lista:{k}:{trozos[k - 1] if k <= len(trozos) else ''}")
            if r != "camara_ok":
                raise RuntimeError(f"RAPID respondio {r!r} a la lista de carpetas")

    def _abrir_carpeta(self, carpeta: str) -> None:
        """Pone la carpeta que ha elegido la app ('' = la camara de la configuracion) y le cuenta cuantas fotos tiene."""
        from vision.proveedores import listar_carpetas
        if carpeta == "":
            self.fuente.restaurar_origen()
            n = self.fuente.n_imagenes()
            # lo que dice la configuracion del PC: puede ser una carpeta de fotos o una camara en vivo (que no tiene «fotos»)
            estado = ("en vivo: " if n is None else "la de la configuracion: ") + self.fuente.origen()
            n = n or 0
        elif carpeta not in listar_carpetas(self._raiz_carpetas()):
            n, estado = 0, "no esta en la lista"
        else:
            try:
                n, estado = self.fuente.usar_carpeta(self._raiz_carpetas() / carpeta), "ok"
            except ValueError as e:
                n, estado = 0, str(e).replace("\n", " ")[:55]
        self._camara_carpeta = carpeta
        self._informar(evento="camara", carpeta=carpeta, fotos=n, estado=estado)
        print(f"Celda: camara = {carpeta or 'la de la configuracion'} ({n} fotos, {estado})")
        r = self._preguntar(f"camara_info:{n}:{estado[:55]}")
        if r != "camara_ok":
            raise RuntimeError(f"RAPID respondio {r!r} a camara_info")

    def _seguir(self, tramo: Tramo) -> None:
        """Lleva el robot por cada punto del tramo. Avanza cuando la brida real esta dentro de tolerancia; en los puntos de paso
        (tramo.de_paso) basta con que pase cerca (tolerancia_paso, sin mirar el giro), asi no frena en ellos.

        Los puntos del planificador son del TCP de la pinza, pero EGM y el puente trabajan con la
        brida. Por eso el objetivo se convierte antes de enviarlo y de medir el error.
        """
        ciclos_vistos, desde = None, time.monotonic()
        enviado = None                      # el ultimo objetivo mandado
        for indice, punto in enumerate(tramo.puntos):
            objetivo = a_brida(punto, self.cfg.largo_herramienta_mm)
            de_paso = indice in tramo.de_paso
            # para limitar la velocidad (solo si es menor que la del puente): se sigue desde lo ultimo mandado, no desde el robot,
            # que tras un punto de paso va por detras
            origen, t_origen = enviado, time.monotonic()
            enviado = None
            for _ in range(self.cfg.max_iteraciones):
                e = self.puente.estado()
                if e.get("estado") == "fallo":
                    raise RuntimeError(f"{tramo.nombre}: puente en fallo: {e.get('codigo')}")
                ciclos = int(e.get("ciclos", 0))
                if ciclos != ciclos_vistos:
                    ciclos_vistos, desde = ciclos, time.monotonic()
                elif time.monotonic() - desde > self.ESPERA_EGM_PARADO_S:
                    raise RuntimeError(f"{tramo.nombre}: el robot ha dejado de enviar datagramas EGM hace "
                                       f"{time.monotonic() - desde:.0f} s: ¿tanda abortada o programa parado en RAPID?")
                real = pose_desde_estado_puente(e["real"])
                dt, dr = error_pose(real, objetivo)
                if de_paso:
                    if np.linalg.norm(dt) <= max(self.cfg.tolerancia_paso, self.cfg.tolerancia_pos):
                        break
                elif np.linalg.norm(dt) <= self.cfg.tolerancia_pos and np.linalg.norm(dr) <= self.cfg.tolerancia_rot:
                    break
                enviado = objetivo
                if self.cfg.velocidad < VELOCIDAD_PUENTE_MM_S:
                    if origen is None:
                        origen, t_origen = real, time.monotonic()
                    enviado = self._paso_limitado(origen, objetivo, time.monotonic() - t_origen)
                r = self.puente.objetivo(enviado)
                if not r.get("ok"):
                    raise RuntimeError(
                        f"{tramo.nombre}: el puente rechaza la brida {enviado.t.round(1).tolist()}: {r}")
                time.sleep(self.cfg.periodo_s)
            else:
                raise RuntimeError(f"{tramo.nombre}: no llega al punto {punto.t.round(1).tolist()}")

    def _pedir(self, orden: str, esperada: str) -> None:
        t0 = time.monotonic()
        self.rapid.enviar(orden)
        try:
            r = self._respuesta(orden, self.ESPERA_RESPUESTA_S)
        except TimeoutError:
            raise RuntimeError(f"RAPID no ha contestado a '{orden}' en {self.ESPERA_RESPUESTA_S:g} s: "
                               "¿tanda abortada o programa parado?") from None
        if r in ("fallo_pinza", "fallo_egm"):
            if r == "fallo_egm":
                motivo = "T_ROB1 no paro el EGM"
            elif orden == "abrir":
                motivo = "la pinza no confirmo la apertura: PinzaCerrada no bajo a 0"
            else:
                motivo = "la pinza no confirmo el agarre: PinzaCerrada no subio a 1"
            raise RuntimeError(f"RAPID: {r} ({motivo}) al ejecutar '{orden}'")
        if r != esperada:
            raise RuntimeError(f"RAPID respondio '{r}' a '{orden}', se esperaba '{esperada}'")
        if orden in ("cerrar", "abrir"):
            self._informar(evento="pinza", orden=orden, respuesta=r, segundos=round(time.monotonic() - t0, 2))
            # Asi se ve en la consola del PC que la orden salio y que RAPID la confirmo (la senal PinzaCerrada cambio).
            print(f"Pinza: {orden} -> {r} ({time.monotonic() - t0:.1f} s)")


def crear_rapid(cfg: Config):
    """El canal con RAPID que dice la configuracion: a traves del puente (socket_rapid.via = "puente") o con el PC de servidor ("pc")."""
    if cfg.rapid_via == "puente":
        return RapidPorPuente(cfg.puente_host, cfg.puente_puerto, cfg.rapid_espera_s)
    return ServidorRapid(cfg.rapid_ip, cfg.rapid_puerto, cfg.rapid_espera_s)


def donde_espera_rapid(cfg: Config) -> str:
    return (f"al socket de RAPID del puente (control en {cfg.puente_host}:{cfg.puente_puerto})" if cfg.rapid_via == "puente"
            else f"a RAPID en {cfg.rapid_ip}:{cfg.rapid_puerto}")


USO = ("uso: python -m celda.ciclo celda/config_celda.json [--indice N | --url URL]\n"
       "  --indice N  cámara USB que abre (anula camara.origen.indice del JSON): 0 suele ser la del portátil y 1, la webcam externa;\n"
       "              vision.ver_camara --listar --ver enseña cuál es cuál\n"
       "  --url URL   en vez de una cámara USB, el móvil: la página propia (https://servidor/c/clave, la misma que abre el teléfono) o el vídeo de\n"
       "              una aplicación (http://IP:puerto/video)")


def aplicar_indice_de_camara(cfg: Config, indice: int | None, url: str | None = None) -> Config:
    """La configuración con otra cámara, si se pide: una USB (--indice) o la del móvil por red (--url). Solo vale con un origen 'opencv'."""
    if indice is None and not url:
        return cfg
    origen = ((cfg.camara or {}).get("origen") or {})
    if cfg.modo_simulacion or origen.get("tipo") != "opencv":
        raise ValueError("--indice y --url solo valen en modo Real con una cámara USB o de móvil (camara.origen.tipo = opencv)")
    if indice is not None and indice < 0:
        raise ValueError("--indice es el número de la cámara: 0, 1, 2...")
    camara = json.loads(json.dumps(cfg.camara))
    if url:
        camara["origen"]["url"] = url
    else:
        camara["origen"]["indice"] = int(indice)
        camara["origen"].pop("url", None)
    return replace(cfg, camara=camara)


def main(argv: list[str]) -> None:
    args = argv[1:]
    indice, url = None, None
    for opcion in ("--indice", "--url"):
        if opcion in args:
            i = args.index(opcion)
            try:
                valor = args[i + 1]
                if opcion == "--indice":
                    indice = int(valor)
                else:
                    url = valor
                    if valor.startswith("--"):
                        raise ValueError
            except (IndexError, ValueError):
                print(f"{opcion} necesita su valor ({'el número de la cámara: 0, 1, 2...' if opcion == '--indice' else 'la dirección de la cámara del móvil'})\n" + USO)
                return
            args = args[:i] + args[i + 2:]
    if len(args) != 1 or (indice is not None and url):
        print(USO)
        return
    cfg = aplicar_indice_de_camara(cargar(args[0]), indice, url)
    if url:
        print(f"Cámara del móvil: {url}")
    elif indice is not None:
        print(f"Cámara USB: índice {indice}")
    fuente = crear_fuente(cfg)
    print(avisos.linea_configuracion(args[0], cfg, fuente))
    visor = crear_visor(fuente, cfg)   # ventana en tiempo real si camara.visor = true (el ciclo pasa a un hilo; la ventana, al principal)
    puente = ClientePuente(cfg.puente_host, cfg.puente_puerto, timeout_s=2.0)
    rapid = crear_rapid(cfg)
    print(f"Esperando {donde_espera_rapid(cfg)}...")

    def ciclo():
        rapid.esperar_cliente()
        Celda(cfg, fuente, puente, rapid).ejecutar()
        print("Celda: todas las cajas recogidas.")
    try:
        if visor is None:
            ciclo()
        else:
            ejecutar_con_visor(ciclo, visor)
    finally:
        rapid.cerrar()
        puente.cerrar()


if __name__ == "__main__":
    main(sys.argv)
