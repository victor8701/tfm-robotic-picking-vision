"""Percepcion de la caja: en simulacion, las medidas que genero RAPID en caja.csv;
en el laboratorio, la camara (vision/, calibracion/camara.py). La interfaz es la misma: leer(i) -> Caja."""
from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class Caja:
    largo: float
    ancho: float
    alto: float
    giro_deg: float
    # Centro de la caja (x, y) en mm respecto a la base. None = el centro de recogida de la config.
    centro: tuple[float, float] | None = None


def centro_parada(largo: float, ancho: float, giro_deg: float, centro_x: float, sensor_y: float):
    """Donde queda el centro de la caja cuando el sensor de final de cinta la para.

    La cinta lleva la caja en +y y se para cuando su cara delantera toca el plano del sensor
    (y = sensor_y). Con giro 0, el largo va en x. Es lo que veria una camara en la simulacion.
    """
    g = math.radians(giro_deg)
    medio_y = (largo / 2.0) * abs(math.sin(g)) + (ancho / 2.0) * abs(math.cos(g))
    return (centro_x, sensor_y - medio_y)


def _linea(texto: str, n: int) -> Caja:
    partes = texto.strip().split(";")
    if len(partes) not in (4, 8):
        raise ValueError(f"caja.csv, linea {n}: se esperan 4 campos (largo;ancho;alto;giro) u 8 (caja a mano) y hay {len(partes)}")
    largo, ancho, alto, giro = (float(p) for p in partes[:4])
    if min(largo, ancho, alto) <= 0.0:
        raise ValueError(f"caja.csv, linea {n}: las dimensiones deben ser positivas")
    if not -90.0 <= giro < 90.0:
        raise ValueError(f"caja.csv, linea {n}: el giro debe estar en [-90, 90)")
    # 8 campos = caja puesta a mano desde la app: ...;x;y;zCinta;n. El centro es el que se ha pedido.
    centro = (float(partes[4]), float(partes[5])) if len(partes) == 8 else None
    return Caja(largo, ancho, alto, giro, centro)


class FuenteCsv:
    """Cajas de la simulacion. RAPID escribe caja.csv al arrancar, asi que el fichero se lee
    en la primera caja (no al crear la fuente, que puede ser antes que RAPID)."""

    def __init__(self, ruta, centro_x: float | None = None, sensor_y: float | None = None):
        self._ruta = Path(ruta)
        self._centro_x = centro_x
        self._sensor_y = sensor_y
        self._cajas: list[Caja] | None = None
        # RAPID escribe una sola linea por caja (la caja en curso, 8 campos) y se vuelve a leer con cada una. Sin app (fichero de
        # 4 campos) es la lista entera de la tanda.
        self.por_caja = False

    def _cargar(self) -> list[Caja]:
        if not self._ruta.is_file():
            raise FileNotFoundError(f"no existe {self._ruta}: ¿esta RAPID en marcha y ha generado caja.csv?")
        lineas = [ln for ln in self._ruta.read_text(encoding="utf-8").splitlines() if ln.strip()]
        cajas = [_linea(ln, n) for n, ln in enumerate(lineas, start=1)]
        self.por_caja = any(ln.count(";") == 7 for ln in lineas)
        if self.por_caja:
            return cajas
        if self._sensor_y is None or self._centro_x is None:
            return cajas
        return [Caja(c.largo, c.ancho, c.alto, c.giro_deg,
                     centro_parada(c.largo, c.ancho, c.giro_deg, self._centro_x, self._sensor_y)) for c in cajas]

    def _leer_una(self, i: int) -> Caja:
        self._cajas = self._cargar()
        linea = [ln for ln in self._ruta.read_text(encoding="utf-8").splitlines() if ln.strip()]
        numero = int(float(linea[0].split(";")[7])) if self.por_caja and len(linea) == 1 else None
        if numero != i + 1:
            raise IndexError(f"caja.csv no tiene la caja {i + 1} (tiene la {numero})")
        return self._cajas[0]

    def leer(self, i: int) -> Caja:
        if self._cajas is None:
            self._cajas = self._cargar()
        if self.por_caja:
            return self._leer_una(i)
        if not 0 <= i < len(self._cajas):
            raise IndexError(f"caja {i} fuera de caja.csv ({len(self._cajas)} cajas)")
        return self._cajas[i]

    def medir(self, i: int, avisar=None) -> Caja:
        """La caja i: en el CSV las medidas son exactas, no hay nada que promediar."""
        caja = self.leer(i)
        if avisar is not None:
            avisar(3, 1, caja)
        return caja

    def total(self) -> int:
        """Cajas de la tanda: las que RAPID ha escrito en caja.csv, una por linea. Asi el PC y RAPID no
        pueden discrepar en la cuenta (con n_cajas = 1 en el PC y nCajas = 5 en RAPID, RAPID hacia las
        cajas 2 a 5 sin que el PC las agarrara)."""
        if self._cajas is None:
            self._cajas = self._cargar()
        return None if self.por_caja else len(self._cajas)     # caja a caja no se sabe: lo dice RAPID (caja:fin)


class FuenteFija:
    """La caja de siempre, sin camara (solo real): las medidas y el giro vienen de percepcion.caja_fija del JSON y la posicion, de recogidaX y
    recogidaY de la app (posicion de la caja = Fija). Es la primera toma de contacto con posiciones conocidas, antes de calibrar la camara en el
    laboratorio: no hay nada que medir, asi que tampoco puede equivocarse."""

    es_fija = True

    def __init__(self, caja: Caja):
        self._caja = caja

    def leer(self, i: int) -> Caja:
        return self._caja

    def medir(self, i: int, avisar=None) -> Caja:
        """La caja i: siempre la misma, sin centro (la posicion la pone recogidaX/recogidaY)."""
        if avisar is not None:
            avisar(3, 1, self._caja)
        return self._caja

    def total(self):
        return None  # sin fin conocido: manda nCajas de RAPID (la app)


@dataclass(frozen=True)
class Vista:
    """Lo que ve la camara ahora y lo que el programa considera la caja (para el visor). fotograma None = no hay imagen (carpeta agotada)."""
    fotograma: object | None
    detecciones: list
    elegida: object | None
    origen: str                # «carpeta celda», «camara»...
    indice: int | None = None  # imagen actual de una carpeta (1..total), None si es una camara
    total: int | None = None
    estado: int | None = None  # midiendo la caja que ha llegado: estado de celda.medida (None = vista previa)
    muestras: int = 0          # medidas guardadas para la mediana
    medida: Caja | None = None # lo que sale de ellas


def _comprobar_resolucion(bgr, modelo) -> None:
    """La calibracion vale para la resolucion con la que se hizo: con otra, las medidas y las posiciones saldrian mal sin avisar."""
    alto, ancho = bgr.shape[:2]
    if (ancho, alto) != tuple(modelo.tam):
        raise RuntimeError(f"la imagen mide {ancho}x{alto} y la calibracion de la camara es de {modelo.tam[0]}x{modelo.tam[1]}: la camara tiene que dar la "
                           "misma resolucion con la que se calibro (o calibra otra vez con esta)")


class FuenteCamara:
    """La caja que ve la camara, medida en la base del robot (vision.deteccion): largo, ancho, alto, giro y centro.

    Cada leer() pide fotogramas al proveedor hasta ver una caja entera (no recortada por el borde de la imagen) o agotar tiempo_max_s
    (PERS tMaxCamara de RAPID): entonces para con un error, nunca inventa una posicion. El PC la configura al empezar la tanda con
    los ajustes de RAPID (configurar): altura de la cinta, punto de recogida (para elegir la caja mas cercana si hay varias) y espera."""

    def __init__(self, proveedor=None, modelo=None, z_cinta: float = 220.0, alto_mm: float | None = None, params=None, fondo=None,
                 centro_nominal=None, tiempo_max_s: float = 5.0, pausa_s: float = 0.1, motivo_sin_configurar: str | None = None):
        self.proveedor = proveedor
        self.modelo = modelo
        self.z_cinta = z_cinta
        self.alto_mm = alto_mm
        self.params = params
        self.fondo = fondo
        self.centro_nominal = centro_nominal
        self.tiempo_max_s = tiempo_max_s
        self.pausa_s = pausa_s
        self._motivo = motivo_sin_configurar
        # El ciclo y el visor piden imagenes desde hilos distintos: solo uno a la vez habla con el proveedor.
        self._cerrojo = threading.RLock()
        self._proveedor_base = proveedor
        self._modelo_base = modelo
        self._cache_vista = None
        # Aviso opcional tras medir cada caja: al_medir(fotograma, detecciones, elegida, i). Nunca para el ciclo.
        self.al_medir = None
        # Cuantas cajas identifica la vista previa en cada imagen (las mejores segun el criterio de elegir): normalmente 1; None = todas.
        self.max_cajas: int | None = None
        self.medida = None                  # celda.medida.Parametros (camara.medida); None = los de por defecto
        self._midiendo: tuple | None = None  # (Vista, hasta cuando se ensena) mientras se mide la caja que ha llegado
        self._midiendo_activo = False        # medir() en marcha: el visor no pide imagenes (se las quedaria la medida)
        self._ultima_vista = None
        self.tam_entregado: tuple[int, int] | None = None   # (ancho, alto) de la ultima imagen que dio la camara; None = aun ninguna

    @classmethod
    def desde_config(cls, cfg, proveedor=None) -> "FuenteCamara":
        """A partir de la seccion 'camara' de la configuracion de la celda (ver docs/vision.md). proveedor: uno ya creado (por ejemplo, el de
        ROS 2, que necesita un nodo); si no, se abre el de la seccion 'origen'."""
        import cv2

        from vision.camara import ModeloCamara
        from vision.proveedores import abrir_proveedor
        c = cfg.camara
        if not c:
            return cls(motivo_sin_configurar="falta la seccion 'camara' en config_celda.json (calibracion, origen de las imagenes y alto "
                                              "de la caja): ver docs/vision.md")
        if not c.get("calibracion"):
            raise ValueError("camara.calibracion: falta la ruta del camara.json de calibracion.camara")
        params = dict(c.get("params") or {})
        for clave in ("modo", "color", "hsv_bajo", "hsv_alto", "umbral_fondo"):
            if clave in c:
                params[clave] = c[clave]
        fondo = None
        if c.get("fondo"):
            fondo = cv2.imread(c["fondo"], cv2.IMREAD_COLOR)
            if fondo is None:
                raise ValueError(f"camara.fondo: no puedo leer {c['fondo']}")
        modelo = ModeloCamara.cargar(c["calibracion"])   # antes que abrir la camara: si falta la calibracion, que lo diga primero
        dudas = modelo.dudas()
        if dudas and not c.get("permitir_calibracion_rara"):
            raise ValueError(f"la calibracion de la camara ({c['calibracion']}) no es creible: " + "; ".join(dudas) + ". Calibra otra vez con el tablero "
                             "(python -m calibracion.app_camara: unas 15 fotos del tablero inclinado y tocar las esquinas con el robot). Se puede mirar con "
                             "python -m celda.comprobar_camara <config>.json; si estas seguro de que es correcta, camara.permitir_calibracion_rara = true")
        fuente = cls(proveedor if proveedor is not None else abrir_proveedor(c.get("origen") or {}), modelo, cfg.z_cinta,
                     None if c.get("alto_mm") is None else float(c["alto_mm"]), params, fondo, cfg.centro_recogida, cfg.t_max_camara)
        fuente.max_cajas = int(c.get("cajas", 1)) if c.get("cajas") != "todas" else None   # la vista previa identifica 1 caja salvo que se pida otra cosa
        if c.get("medida"):
            from .medida import Parametros
            fuente.medida = Parametros(**c["medida"])
        return fuente

    def _ver_tam(self, bgr, modelo) -> None:
        """Anota el tamano de la imagen que entrega la camara (el arranque del PC lo cuenta) y comprueba que es el de la calibracion."""
        alto, ancho = bgr.shape[:2]
        self.tam_entregado = (ancho, alto)
        _comprobar_resolucion(bgr, modelo)

    def configurar(self, cfg) -> None:
        """Pone lo que RAPID dice (la app del FlexPendant): altura de la cinta, punto de recogida y espera maxima a la camara."""
        self.z_cinta = cfg.z_cinta
        self.centro_nominal = cfg.centro_recogida
        self.tiempo_max_s = cfg.t_max_camara

    def leer(self, i: int) -> Caja:
        if self.proveedor is None:
            raise RuntimeError("percepcion por camara sin configurar: " + (self._motivo or "falta el proveedor de imagenes"))
        from vision.deteccion import detectar_cajas, elegir
        limite = time.monotonic() + self.tiempo_max_s
        recortada = False
        while True:
            with self._cerrojo:
                proveedor, modelo = self.proveedor, self.modelo
                fot = proveedor.siguiente()
            if fot is None:
                motivo = getattr(proveedor, "motivo", None)   # una camara por red dice por que no hay imagen, y puede ser pasajero
                if motivo is None:
                    raise RuntimeError("la camara no tiene mas imagenes (carpeta agotada o camara cerrada)")
                if time.monotonic() >= limite:
                    raise RuntimeError(f"la camara no da imagen: {motivo}")
                time.sleep(self.pausa_s)
                continue
            self._ver_tam(fot.bgr, modelo)
            dets = detectar_cajas(fot.bgr, modelo, self.z_cinta, self.alto_mm, self.params, self.fondo, fot.profundidad)
            enteras = [d for d in dets if not d.recortada]
            recortada = recortada or (bool(dets) and not enteras)
            d = elegir(enteras, self.centro_nominal)
            if d is not None:
                self._avisar_medida(fot, dets, d, i)
                return d.a_caja()
            if time.monotonic() >= limite:
                raise RuntimeError(f"la camara no ve ninguna caja entera en {self.tiempo_max_s:g} s (tMaxCamara)"
                                   + ("; la que ve esta cortada por el borde de la imagen" if recortada else ""))
            time.sleep(self.pausa_s)

    def medir(self, i: int, avisar=None) -> Caja:
        """La caja que ha llegado al final de la cinta, medida con imagenes tomadas desde ahora: espera a que este quieta y da la
        mediana de varias (celda.medida). avisar(estado, muestras, caja o None) en cada imagen. Con una carpeta de fotos, una foto
        es una caja. RuntimeError si en tiempo_max_s no se estabiliza o no se ve."""
        from .medida import FIJADA, Medidor, Parametros
        if self.proveedor is None or hasattr(self.proveedor, "ver"):
            caja = self.leer(i)
            if avisar is not None:
                avisar(FIJADA, 1, caja)
            return caja
        from vision.deteccion import detectar_cajas, elegir
        parametros = self.medida or Parametros()
        # la ventana tiene que caber en la espera maxima (tMaxCamara) con margen para que la caja se pare
        medidor = Medidor(replace(parametros, ventana_s=min(parametros.ventana_s, 0.5 * self.tiempo_max_s)))
        camara = self.proveedor
        intervalo = getattr(camara, "intervalo_s", None)
        if intervalo is not None:
            camara.intervalo_s = 0.0          # la camara por red: mientras se mide, fotos todo lo seguidas que lleguen
        nuevas = getattr(camara, "nuevas", None)
        vaciar = getattr(camara, "vaciar", None)
        if vaciar is not None:
            vaciar()                          # fuera las imagenes de antes de que llegara la caja
        self._midiendo_activo = True
        with self._cerrojo:
            pass                              # espera a que acabe la imagen que el visor estuviera pidiendo: el tiempo cuenta desde aqui
        limite = time.monotonic() + self.tiempo_max_s
        vista_alguna, motivo = False, None
        try:
            while True:
                with self._cerrojo:
                    proveedor, modelo = self.proveedor, self.modelo
                    fot = proveedor.siguiente()
                ahora = time.monotonic()
                if fot is None:
                    motivo = getattr(proveedor, "motivo", None)
                    if motivo is None:
                        raise RuntimeError("la camara no tiene mas imagenes (carpeta agotada o camara cerrada)")
                else:
                    self._ver_tam(fot.bgr, modelo)
                    dets = detectar_cajas(fot.bgr, modelo, self.z_cinta, self.alto_mm, self.params, self.fondo, fot.profundidad)
                    d = elegir([d for d in dets if not d.recortada], self.centro_nominal)
                    vista_alguna = vista_alguna or d is not None
                    if nuevas is not None:
                        camara.nuevas = 1         # la primera ya es posterior al aviso: ahora basta con la siguiente que llegue
                    estado = medidor.anadir(None if d is None else d.a_caja(), ahora)
                    caja = medidor.caja()
                    vista = Vista(fot, [d] if d is not None else dets[:1], d, self.origen(), None, None, estado, medidor.n, caja)
                    self._midiendo = (vista, ahora + 3.0)
                    if avisar is not None:
                        avisar(estado, medidor.n, caja)
                    if estado == FIJADA:
                        self._avisar_medida(fot, dets, d, i)
                        return caja
                if ahora >= limite:
                    if not vista_alguna:
                        raise RuntimeError(f"la camara no ve ninguna caja entera en {self.tiempo_max_s:g} s (tMaxCamara)"
                                           + (f": {motivo}" if motivo else ""))
                    razon = (f"en {self.tiempo_max_s:g} s (tMaxCamara) llegaron {medidor.imagenes} imagenes y no se juntaron "
                             f"{medidor.p.muestras} seguidas con la caja quieta; "
                             + (f"lo ultimo que cambio: {medidor.ultimo_motivo}" if medidor.ultimo_motivo else
                                "no es que se mueva: llegan muy despacio (¿conexion del movil?)"))
                    if parametros.estricta or medidor.caja() is None:
                        raise RuntimeError("medida inestable: " + razon)
                    caja = medidor.caja()          # sin parar: se usa la mediana de lo que hay y se avisa
                    print(f"Celda: medida sin estabilizar ({razon}). Uso la mediana de {medidor.n} medidas.")
                    self._midiendo = (replace(self._midiendo[0], estado=3), time.monotonic() + 3.0)
                    if avisar is not None:
                        avisar(3, medidor.n, caja)
                    return caja
                time.sleep(self.pausa_s)
        finally:
            self._midiendo_activo = False
            if intervalo is not None:
                camara.intervalo_s = intervalo
            if nuevas is not None:
                camara.nuevas = nuevas

    def _avisar_medida(self, fot, dets, elegida, i: int) -> None:
        if self.al_medir is not None:
            try:
                self.al_medir(fot, dets, elegida, i)
            except Exception:   # noqa: BLE001 - el visor nunca debe parar el ciclo
                pass

    # ---------------------------------------------------------------- visor y carpeta de ensayo
    def origen(self) -> str:
        """De donde vienen las imagenes, en una palabra o dos (para el visor y la app)."""
        p = self.proveedor
        if p is None:
            return "sin camara"
        if hasattr(p, "nombre") and hasattr(p, "n"):
            return f"carpeta {p.nombre}"
        nombre = {"CamaraOpenCV": "camara USB", "RealSense": "RealSense", "ProveedorRos": "camara por ROS"}.get(type(p).__name__, type(p).__name__.lower())
        if getattr(p, "url", None):
            return "camara del movil (URL)"
        indice = getattr(p, "indice", None)
        return nombre if indice is None else f"{nombre} {indice}"

    def n_imagenes(self) -> int | None:
        """Imagenes de la carpeta (None si la camara no es una carpeta). No es total(): total() sigue sin fin conocido."""
        return getattr(self.proveedor, "n", None)

    def vista_previa(self) -> "Vista | None":
        """Lo que ve la camara ahora, con lo que el programa considera la caja, SIN gastar la imagen (en una carpeta, la actual; en una
        camara, el ultimo fotograma). None si no hay proveedor. Se llama desde el hilo del visor."""
        if self.proveedor is None:
            return None
        midiendo = self._midiendo
        if self._midiendo_activo:             # midiendo: se ensena lo ultimo, sin pedir imagenes aparte (con el movil llegan una por segundo)
            return midiendo[0] if midiendo is not None else self._ultima_vista
        if midiendo is not None and time.monotonic() < midiendo[1]:
            return midiendo[0]
        vista = self._vista_previa_nueva()
        self._ultima_vista = vista
        return vista

    def _vista_previa_nueva(self) -> "Vista | None":
        from vision.deteccion import detectar_cajas, elegir, ordenar
        with self._cerrojo:
            p, modelo = self.proveedor, self.modelo
            ver = getattr(p, "ver", None)
            carpeta = ver is not None
            fot = ver() if carpeta else p.siguiente()
            n, indice = (getattr(p, "n", None), getattr(p, "indice", None))
            origen = self.origen()
            clave = (id(p), id(modelo), fot.nombre if fot is not None else None, self.z_cinta, self.alto_mm, self.centro_nominal, self.max_cajas)
            if carpeta and self._cache_vista is not None and self._cache_vista[0] == clave:
                return self._cache_vista[1]
        if fot is None:
            return Vista(None, [], None, origen, None if n is None else n, n)
        self._ver_tam(fot.bgr, modelo)
        dets = detectar_cajas(fot.bgr, modelo, self.z_cinta, self.alto_mm, self.params, self.fondo, fot.profundidad)
        elegida = elegir([d for d in dets if not d.recortada], self.centro_nominal)
        if self.max_cajas is not None:   # solo las N mejores (normalmente 1): lo demas en la imagen es ruido o cajas que no se cogen ahora
            dets = ordenar(dets, self.centro_nominal)[:max(1, int(self.max_cajas))]
        vista = Vista(fot, dets, elegida, origen, None if indice is None else indice + 1, n)
        if carpeta:
            self._cache_vista = (clave, vista)
        return vista

    def usar_carpeta(self, ruta, exigir_calibracion: bool = True) -> int:
        """Pasa a leer las fotos de una carpeta (la que se elige en la app) y devuelve cuantas tiene. Si la carpeta trae su camara.json, esa es
        la calibracion (cada juego de fotos se hizo con una camara distinta); si no la trae y exigir_calibracion, ValueError."""
        from vision.camara import ModeloCamara
        from vision.proveedores import Carpeta
        r = Path(ruta)
        carpeta = Carpeta(r)                                  # ValueError si no existe o no hay imagenes
        calibracion = r / "camara.json"
        if calibracion.is_file():
            modelo = ModeloCamara.cargar(calibracion)
        elif exigir_calibracion:
            raise ValueError(f"{r.name} no tiene camara.json (la calibracion de esa camara)")
        else:
            modelo = self._modelo_base
        with self._cerrojo:
            self.proveedor, self.modelo, self._cache_vista = carpeta, modelo, None
        return carpeta.n

    def restaurar_origen(self) -> None:
        """Vuelve a la camara (o carpeta) de la configuracion del PC."""
        with self._cerrojo:
            self.proveedor, self.modelo, self._cache_vista = self._proveedor_base, self._modelo_base, None

    def total(self):
        return None  # sin fin conocido: manda nCajas de RAPID (la app)


def crear_fuente(cfg):
    if not cfg.modo_simulacion:
        if cfg.caja_fija is not None:       # percepcion.caja_fija: sin camara, la caja es la del JSON
            return FuenteFija(Caja(*cfg.caja_fija))
        return FuenteCamara.desde_config(cfg)
    return FuenteCsv(cfg.csv_caja, cfg.centro_recogida[0], cfg.sensor_cinta_y)
