"""Avisos que imprime celda.ciclo al arrancar, antes del primer movimiento, para que quien mira la consola vea con que va a mover el robot:
que agarre usa, si la camara esta calibrada de verdad o es aproximada, con que resolucion trabaja y a que alturas va.

Son funciones puras que devuelven el texto (los tests comprueban lo que dicen). Todo en ASCII: la consola de Windows no siempre admite mas.
Lo que se avisa sale siempre, haya o no camara: sin ella dice «no aplica» en vez de callarse.
"""
from __future__ import annotations

import unicodedata

from .planificacion import NoAgarrable, altura_agarre

# Lo que escribe calibracion.camara en info['origen'] del camara.json cuando la calibracion se ha hecho con el tablero. Cualquier otro
# origen (el modelo cenital de vision.ver_camara, un ejemplo sintetico...) es una aproximacion, no una medida.
ORIGEN_CALIBRACION_MEDIDA = "calibracion.camara"


def _n(valor) -> str:
    return f"{float(valor):g}"


def _ascii(texto) -> str:
    """Sin tildes ni signos raros (lo que viene de un camara.json puede llevarlos y la consola de Windows no siempre los admite)."""
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")


def _tam(tam) -> str:
    return "sin indicar" if tam is None else f"{int(tam[0])}x{int(tam[1])}"


def linea_agarre(cfg, cuerda_de_rapid: bool = False) -> list[str]:
    """«AGARRE: CUERDA +40 mm sobre la tapa» o «AGARRE: PAREDES (modo ...)». Si el PC agarra por la cuerda pero RAPID no esta en ese modo
    (la cuerda viene del JSON del PC), la app del FlexPendant dibuja y comprueba otro agarre: se avisa con una segunda linea."""
    if cfg.cuerda_altura is not None:
        if cuerda_de_rapid:
            return [f"AGARRE: CUERDA +{_n(cfg.cuerda_altura)} mm sobre la tapa (la manda RAPID: agarreModo = cuerda)"]
        return [f"AGARRE: CUERDA +{_n(cfg.cuerda_altura)} mm sobre la tapa (viene de celda.cuerda_altura_mm del JSON del PC)",
                "!!! AVISO: en RAPID agarreModo no es cuerda (2): la app del FlexPendant dibuja y comprueba el agarre por paredes y el PC "
                "va a usar la cuerda. Pon agarreModo = cuerda y la altura de la cuerda en Parametros de la app para que coincidan !!!"]
    if cfg.agarre_modo == "tapa":
        modo = f"modo tapa: los dedos cierran {_n(cfg.agarre_hundimiento)} mm por debajo de la tapa"
    else:
        modo = f"modo porcentaje: {_n(cfg.agarre_porcentaje)} % del alto de la caja"
    return [f"AGARRE: PAREDES ({modo}; minimo {_n(cfg.agarre_minimo)} mm sobre la base)"]


def lineas_calibracion(fuente) -> list[str]:
    """«CALIBRACION DE LA CAMARA: MEDIDA» (viene del tablero) o «APROXIMADA» (modelo cenital): esta ultima, como aviso destacado."""
    if getattr(fuente, "es_fija", False):
        c = fuente.leer(0)
        return [f"!!! SIN CAMARA: la caja es la fija del JSON ({_n(c.largo)} x {_n(c.ancho)} x {_n(c.alto)} mm, giro {_n(c.giro_deg)} grados) y no se mide !!!",
                "!!! Tiene que estar donde diga Recogida X, Y de la app (posicion de la caja = Fija) y con ese giro: el PC no lo comprueba !!!"]
    modelo = getattr(fuente, "modelo", None)
    if modelo is None:
        return ["CALIBRACION DE LA CAMARA: no aplica (la caja no sale de una camara calibrada)"]
    return lineas_de_dudas(modelo) + _lineas_de_origen(modelo)


def lineas_de_dudas(modelo) -> list[str]:
    """«!!! CALIBRACION SOSPECHOSA ...»: lo que no es creible de la calibracion (ModeloCamara.dudas); vacio si no hay dudas o el modelo no las da."""
    dudas = getattr(modelo, "dudas", None)
    if not callable(dudas):
        return []
    try:
        lista = list(dudas())
    except Exception:  # noqa: BLE001 - un modelo raro no debe tirar el arranque: es solo un aviso
        return []
    if not lista:
        return []
    return ["!!! CALIBRACION SOSPECHOSA: " + "; ".join(lista) + " !!!",
            "!!! No te fies de las posiciones de la camara: calibra otra vez con el tablero tocando las esquinas (python -m calibracion.app_camara) !!!"]


def _lineas_de_origen(modelo) -> list[str]:
    info = getattr(modelo, "info", None) or {}
    origen = str(info.get("origen", "sin indicar"))
    if origen == ORIGEN_CALIBRACION_MEDIDA:
        errores = []
        if isinstance(info.get("rms_px"), (int, float)):
            errores.append(f"reproyeccion {info['rms_px']:.2f} px")
        if isinstance(info.get("rms_validacion_mm"), (int, float)):
            errores.append(f"validacion {info['rms_validacion_mm']:.1f} mm")
        elif isinstance(info.get("rms_toques_mm"), (int, float)):
            errores.append(f"puntos tocados {info['rms_toques_mm']:.1f} mm")
        if info.get("fecha"):
            errores.append(f"del {str(info['fecha'])[:10]}")
        # el camara.json de la ventana (calibracion.app_camara) dice como se hizo: con el tablero puesto «en casa» (sin tocar esquinas con el
        # robot) o con solo el campo de vision, la posicion es aproximada aunque se haya usado el tablero. Los ficheros sin esos datos no cambian.
        motivos = []
        if info.get("intrinsecos_de_fotos") is False:
            motivos.append("los intrinsecos no salen de fotos del tablero" + (f" ({_ascii(info['intrinsecos'])})" if info.get("intrinsecos") else ""))
        if info.get("posicion") == "casa":
            motivos.append("el tablero se puso en casa, sin tocar esquinas con el robot")
        if motivos:
            return ["!!! CALIBRACION DE LA CAMARA: APROXIMADA (con el tablero, pero " + "; ".join(motivos) + (f"; {', '.join(errores)}" if errores else "") + ") !!!",
                    "!!! Las posiciones en mm pueden fallar varios milimetros: comprueba con el flexometro antes de fiarte de ellas !!!"]
        return ["CALIBRACION DE LA CAMARA: MEDIDA (con el tablero" + (": " + ", ".join(errores) if errores else "") + ")"]
    return [f"!!! CALIBRACION DE LA CAMARA: APROXIMADA ({origen}) !!!",
            "!!! Las posiciones en mm pueden fallar varios centimetros: calibra con el tablero (python -m calibracion.app_camara) antes de "
            "fiarte de ellas !!!"]


def linea_resolucion(cfg, fuente) -> str:
    """La resolucion configurada (camara.origen.tam), la de la calibracion y la que entrega la camara. Si no coinciden, se destaca."""
    modelo = getattr(fuente, "modelo", None)
    if modelo is None:
        return "RESOLUCION: no aplica (no hay camara)"
    configurada = ((getattr(cfg, "camara", None) or {}).get("origen") or {}).get("tam")
    calibrada = tuple(modelo.tam)
    entregada = getattr(fuente, "tam_entregado", None)
    texto = (f"RESOLUCION: configurada {_tam(configurada)}, calibrada {_tam(calibrada)}, entregada por la camara "
             f"{'aun sin imagen' if entregada is None else _tam(entregada)}")
    conocidas = {tuple(int(v) for v in t) for t in (configurada, calibrada, entregada) if t is not None}
    if len(conocidas) > 1:
        return f"!!! {texto}: NO COINCIDEN. La camara tiene que dar la resolucion con la que se calibro !!!"
    return texto


def linea_alturas(cfg, caja) -> str:
    """z_cinta, z_mesa, alto de la caja, h (la altura a la que agarra la pinza sobre la base de la caja) y holguraSuelta, y las z del TCP
    que salen de ahi: el robot agarra a z_cinta + h y suelta a z_mesa + h + holguraSuelta."""
    base = f"ALTURAS: z_cinta {_n(cfg.z_cinta)} mm, z_mesa {_n(cfg.z_mesa)} mm, alto de la caja {_n(caja.alto)} mm"
    try:
        h = altura_agarre(caja, cfg)
    except NoAgarrable as e:
        return f"{base}, holguraSuelta {_n(cfg.holgura_suelta)} mm. La pinza no puede agarrar esta caja: {e}"
    if cfg.cuerda_altura is not None:
        h_texto = f"h = {_n(h)} mm (alto {_n(caja.alto)} + cuerda {_n(cfg.cuerda_altura)})"
    else:
        h_texto = f"h = {_n(h)} mm (altura del agarre sobre la base de la caja)"
    return (f"{base}, {h_texto}, holguraSuelta {_n(cfg.holgura_suelta)} mm. El TCP agarra a z = {_n(cfg.z_cinta + h)} mm y suelta a "
            f"z = {_n(cfg.z_mesa + h + cfg.holgura_suelta)} mm")


def linea_configuracion(ruta, cfg, fuente) -> str:
    """Lo primero que escribe el PC: que configuracion ha cargado y si va con camara, sin camara (caja fija) o en simulacion. Sin esto, lanzar la
    configuracion sin camara cuando se queria probar la camara solo se nota porque «no se abre»."""
    if getattr(fuente, "es_fija", False):
        modo = ("SIN CAMARA: la caja es siempre la fija del JSON y no se abre ninguna camara (para usar la camara, la configuracion tiene que llevar "
                "la seccion 'camara' en vez de percepcion.caja_fija)")
    elif cfg.modo_simulacion:
        modo = "SIMULACION: las cajas salen de caja.csv"
    else:
        cam = cfg.camara or {}
        origen = cam.get("origen") or {}
        modo = (f"CON CAMARA ({_ascii(origen.get('tipo', 'origen sin indicar'))}" + (f", indice {origen['indice']}" if "indice" in origen else "")
                + (f"; calibracion {_ascii(cam['calibracion'])}" if cam.get("calibracion") else "") + ")")
    return f"Configuracion: {_ascii(ruta)} -> {modo}"


def avisos_de_ajustes(cfg, fuente, cuerda_de_rapid: bool = False) -> list[str]:
    """Lo que se sabe en cuanto RAPID ha dado los ajustes: el agarre y la calibracion de la camara."""
    return linea_agarre(cfg, cuerda_de_rapid) + lineas_calibracion(fuente)


def linea_parametros(cfg) -> str:
    """Los parametros con los que el PC va a mover el robot, tal como los dio RAPID: los que hay que mirar antes de dar CAJA EN POSICION.
    Un valor mal puesto (la altura de la cinta, la posicion de la caja, el largo de la pinza...) lleva el robot a un sitio equivocado sin
    que nada avise, asi que se dicen todos juntos. Lo de la pinza (confirmacion y pausas) es de RAPID y se mira en la app."""
    if cfg.recogida_modo == "fija":
        caja = f"caja FIJA en ({_n(cfg.centro_recogida[0])}, {_n(cfg.centro_recogida[1])})"
    else:
        caja = (f"caja por CAMARA, esperada en ({_n(cfg.centro_recogida[0])}, {_n(cfg.centro_recogida[1])}) +-({_n(cfg.recogida_tol[0])}, "
                f"{_n(cfg.recogida_tol[1])}) mm, " + ("si queda fuera NO me muevo" if cfg.recogida_estricta else "!!! si queda fuera VOY IGUALMENTE !!!"))
    cuerda = f"cuerda +{_n(cfg.cuerda_altura)} mm" if cfg.cuerda_altura is not None else "agarre por paredes"
    return (f"PARAMETROS A VIGILAR: {caja} | z_cinta {_n(cfg.z_cinta)} mm | z_mesa {_n(cfg.z_mesa)} mm | largo de la pinza {_n(cfg.largo_herramienta_mm)} mm "
            f"| {cuerda} | holgura al soltar {_n(cfg.holgura_suelta)} mm | velocidad {_n(cfg.velocidad)} mm/s | alcance maximo {_n(cfg.alcance_max)} mm")


def avisos_de_caja(cfg, fuente, caja) -> list[str]:
    """Lo que se sabe con la primera caja medida (la camara ya ha entregado imagen): la resolucion, las alturas y los parametros a vigilar."""
    return [linea_resolucion(cfg, fuente), linea_alturas(cfg, caja), linea_parametros(cfg)]
