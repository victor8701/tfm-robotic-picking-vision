"""Lo que recuerda y calcula la app de la cámara para el laboratorio (sin ventana: la ventana es `calibracion.app_camara`).

Cuatro cosas, todas con prueba sin pantalla:

 - `Sesion`: lo que se elige y se teclea (cámara, resolución, tablero, medidas reales, color y limpieza de la detección). Se guarda al cerrar
   la ventana y se recupera al abrirla: nadie escribe comandos ni vuelve a teclear lo de la última vez. La dirección del móvil (lleva la clave)
   NO se guarda nunca.
 - La detección en color en vivo: los parámetros para `vision.deteccion.detectar_cajas`, el cuentagotas (el rango HSV que sale de un clic sobre
   la caja) y la imagen con la máscara al lado.
 - `Medidor`: lo que lee el programa (la mediana de las últimas ~10 imágenes) frente a lo medido con una regla, y el error en mm.
 - `estado_calibracion` (APROXIMADA o MEDIDA) y `guardar_todo`: el camara_lab.json y la sección `camara` de config_celda_lab.json, con copia
   de lo anterior.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
from collections import deque
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vision.deteccion import COLORES, PARAMS_POR_DEFECTO, detectar_cajas, elegir, mascara_color, ordenar  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]                 # robotica/
RUTA_SESION = RAIZ / "salida_lab" / "app_camara_sesion.json"   # salida_lab/ no se sube a git
RUTA_CAMARA_LAB = RAIZ / "celda" / "camara_lab.json"
RUTA_CONFIG_LAB = RAIZ / "celda" / "config_celda_lab.json"

RESOLUCIONES = ((640, 480), (800, 600), (1024, 768), (1280, 720), (1280, 960), (1920, 1080))
UMBRAL_ERROR_MM = 10.0            # el error de la caja de prueba tiene que ser menor que esto
N_MEDIANA = 10                    # imágenes de las que sale la lectura
MARGEN_HSV = (10, 70, 70)         # cuánto se abre el rango HSV a cada lado del color pinchado (H en 0..180, S y V en 0..255)
TIPOS_COLOR = ("marron", "negro", "otro")


# ---------------------------------------------------------------- sesión
def _tam(v) -> tuple[int, int]:
    ancho, alto = (int(x) for x in v)
    if not (160 <= ancho <= 8000 and 120 <= alto <= 8000):
        raise ValueError("resolución fuera de margen")
    return ancho, alto


def _triple(v, tope: tuple[int, int, int]) -> tuple[int, int, int]:
    h, s, val = (int(round(float(x))) for x in v)
    return min(max(h, 0), tope[0]), min(max(s, 0), tope[1]), min(max(val, 0), tope[2])


def _opcional(v) -> float | None:
    return None if v in (None, "") else float(v)


def _positivo(v) -> float:
    f = float(v)
    if not math.isfinite(f) or f <= 0:
        raise ValueError("tiene que ser positivo")
    return f


def _finito(v) -> float:
    f = float(v)
    if not math.isfinite(f):
        raise ValueError("no es un número")
    return f


def _opcional_positivo(v) -> float | None:
    f = _opcional(v)
    return f if f is None or (math.isfinite(f) and f > 0) else None


def _uno_de(*validos):
    def leer(v):
        if v not in validos:
            raise ValueError(f"{v!r} no es ninguno de {validos}")
        return v
    return leer


# nombre del campo -> cómo se lee del fichero (lo que no se entiende se queda con su valor por defecto)
_LECTURA = {
    "indice": lambda v: min(max(int(v), 0), 9),
    "tam": _tam,
    "ultima_salida": str,
    "columnas": lambda v: min(max(int(v), 3), 30),
    "filas": lambda v: min(max(int(v), 3), 30),
    "cuadro_mm": _positivo,
    "modo_posicion": _uno_de("casa", "robot"),
    "centro_x": _finito, "centro_y": _finito, "giro_tablero": _finito,
    "toques": str,
    "z_superficie": _finito,
    "alto_caja": _positivo,
    "largo_caja": _opcional_positivo,
    "ancho_caja": _opcional_positivo,
    "caja_x": _opcional, "caja_y": _opcional,
    "color": _uno_de(*TIPOS_COLOR),
    "hsv_bajo": lambda v: _triple(v, (180, 255, 255)),
    "hsv_alto": lambda v: _triple(v, (180, 255, 255)),
    "area_min_px": _positivo,
    "lado_min_mm": _positivo,
    "apertura_px": lambda v: min(max(int(v), 1), 51),
    "cierre_px": lambda v: min(max(int(v), 1), 101),
}


TOQUES_EJEMPLO_ANTIGUO = "0,0:700,-100\n8,0:700,100\n0,5:550,-100\nv 8,5:550,100"     # números inventados que traía la ventana antes
TOQUES_PLANTILLA = ("# Una esquina por línea: columna,fila:x,y   (x e y en mm, en la base del robot). Ejemplo: 0,0:612.5,-103.2\n"
                    "# Lo que empieza por # no cuenta. Con «v » delante, esa esquina solo comprueba el resultado.\n"
                    "0,0:\n8,0:\n0,5:\nv 8,5:")


@dataclass
class Sesion:
    """Lo que la app recuerda de una vez para otra. Los valores por defecto son los de la celda (webcam a 1280x720, cartón marrón)."""
    indice: int = 0
    tam: tuple[int, int] = (1280, 720)
    ultima_salida: str = ""                       # el último camara.json que se guardó
    columnas: int = 9
    filas: int = 6
    cuadro_mm: float = 25.0                       # lado de un cuadro del tablero impreso, medido con una regla
    modo_posicion: str = "casa"                   # «casa» (el tablero está en un punto que decido) o «robot» (esquinas tocadas con el TCP)
    centro_x: float = 700.0                       # en casa: el centro del tablero en la base del robot (la recogida es 700, 0)
    centro_y: float = 0.0
    giro_tablero: float = 0.0
    toques: str = TOQUES_PLANTILLA
    z_superficie: float = 220.0                   # altura de la superficie de recogida en la base (la del tablero y de las cajas)
    alto_caja: float = 120.0                      # alto de la caja (alto_mm de la detección)
    largo_caja: float | None = None               # medidas reales de la caja de prueba (mm), para el error
    ancho_caja: float | None = None
    caja_x: float | None = None                   # y, si se sabe, dónde está de verdad su centro (mm en la base)
    caja_y: float | None = None
    color: str = "marron"                         # «marron», «negro» u «otro» (el rango HSV a mano)
    hsv_bajo: tuple[int, int, int] = tuple(COLORES["marron"]["hsv_bajo"])
    hsv_alto: tuple[int, int, int] = tuple(COLORES["marron"]["hsv_alto"])
    area_min_px: float = float(PARAMS_POR_DEFECTO["area_min_px"])
    lado_min_mm: float = float(PARAMS_POR_DEFECTO["lado_min_mm"])
    apertura_px: int = int(PARAMS_POR_DEFECTO["apertura_px"])
    cierre_px: int = int(PARAMS_POR_DEFECTO["cierre_px"])

    # ---- fichero
    @classmethod
    def cargar(cls, ruta=None) -> "Sesion":
        """La sesión guardada, o la de por defecto si no hay fichero o no se entiende. Un valor suelto que no vale se queda en su valor por defecto."""
        s = cls()
        try:
            datos = json.loads(Path(ruta or RUTA_SESION).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        if not isinstance(datos, dict):
            return s
        for campo in fields(cls):
            if campo.name in datos:
                try:
                    setattr(s, campo.name, _LECTURA[campo.name](datos[campo.name]))
                except (TypeError, ValueError, KeyError, IndexError):
                    pass
        if s.toques.strip() == TOQUES_EJEMPLO_ANTIGUO:      # el ejemplo antiguo parecía unos datos de verdad
            s.toques = TOQUES_PLANTILLA
        return s

    def guardar(self, ruta=None) -> Path:
        ruta = Path(ruta or RUTA_SESION)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        datos = {c.name: getattr(self, c.name) for c in fields(self)}
        datos["tam"], datos["hsv_bajo"], datos["hsv_alto"] = list(self.tam), list(self.hsv_bajo), list(self.hsv_alto)
        temporal = ruta.with_name(ruta.name + ".tmp")
        temporal.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temporal, ruta)           # o está el fichero entero o el anterior: nunca a medias
        return ruta

    # ---- detección
    def params_deteccion(self) -> dict:
        """Los parámetros de `vision.deteccion.detectar_cajas` (siempre con el rango HSV explícito: es el que se ve en pantalla)."""
        return {"modo": "color", "hsv_bajo": tuple(self.hsv_bajo), "hsv_alto": tuple(self.hsv_alto), "area_min_px": float(self.area_min_px),
                "lado_min_mm": float(self.lado_min_mm), "apertura_px": int(self.apertura_px), "cierre_px": int(self.cierre_px)}

    def poner_color(self, color: str) -> None:
        """Marrón o negro: sus rangos ya preparados. «otro» deja el rango como está (se ajusta con los deslizadores o el cuentagotas)."""
        if color not in TIPOS_COLOR:
            raise ValueError(f"color desconocido: {color!r}")
        self.color = color
        if color in COLORES:
            self.hsv_bajo, self.hsv_alto = tuple(COLORES[color]["hsv_bajo"]), tuple(COLORES[color]["hsv_alto"])

    def poner_rango(self, bajo, alto) -> None:
        """Un rango HSV a mano: si coincide con el marrón o el negro, se queda con ese nombre; si no, es «otro»."""
        self.hsv_bajo, self.hsv_alto = _triple(bajo, (180, 255, 255)), _triple(alto, (180, 255, 255))
        self.color = nombre_de_rango(self.hsv_bajo, self.hsv_alto) or "otro"

    def real(self) -> "Real":
        return Real(self.largo_caja, self.ancho_caja, None if self.caja_x is None or self.caja_y is None else (self.caja_x, self.caja_y))


def nombre_de_rango(bajo, alto) -> str | None:
    for nombre, r in COLORES.items():
        if tuple(r["hsv_bajo"]) == tuple(bajo) and tuple(r["hsv_alto"]) == tuple(alto):
            return nombre
    return None


# ---------------------------------------------------------------- detección en vivo
def rango_hsv_desde_clic(bgr: np.ndarray, x: float, y: float, radio: int = 6, margen=MARGEN_HSV) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """El cuentagotas: el rango HSV (H 0..180, S y V 0..255) alrededor del color de la caja en el píxel (x, y): la mediana de un cuadrado de
    (2 radio + 1) píxeles de lado, abierta `margen` a cada lado. ValueError si el clic cae fuera de la imagen."""
    alto, ancho = bgr.shape[:2]
    x, y = int(round(x)), int(round(y))
    if not (0 <= x < ancho and 0 <= y < alto):
        raise ValueError("el clic cae fuera de la imagen")
    x0, x1, y0, y1 = max(0, x - radio), min(ancho, x + radio + 1), max(0, y - radio), min(alto, y + radio + 1)
    trozo = cv2.GaussianBlur(bgr[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2], (5, 5), 0)
    hsv = cv2.cvtColor(trozo, cv2.COLOR_BGR2HSV)
    dy, dx = y0 - max(0, y0 - 2), x0 - max(0, x0 - 2)
    hsv = hsv[dy:dy + (y1 - y0), dx:dx + (x1 - x0)].reshape(-1, 3)
    h, s, v = (int(np.median(hsv[:, i])) for i in range(3))
    mh, ms, mv = margen
    return (max(0, h - mh), max(0, s - ms), max(0, v - mv)), (min(180, h + mh), min(255, s + ms), min(255, v + mv))


def deteccion_en_vivo(bgr: np.ndarray, params: dict, modelo=None, z_plano: float = 220.0, alto_mm: float = 120.0):
    """(máscara, cajas) con los parámetros que hay ahora. Sin calibración (modelo None) solo hay máscara: se puede ajustar el color antes de calibrar."""
    mascara = mascara_color(bgr, params)
    cajas = [] if modelo is None else ordenar(detectar_cajas(bgr, modelo, z_plano, alto_mm, params))
    return mascara, cajas


def caja_elegida(cajas, centro_nominal=None):
    """La única caja que el programa va a coger: la misma regla que la celda (`celda.percepcion`): se descartan las cortadas por el borde de la
    imagen y, de las demás, se elige la más cercana al punto de recogida (o la mayor si no se sabe). None si no hay ninguna entera."""
    return elegir([d for d in cajas if not d.recortada], centro_nominal)


def lado_a_lado(vista: np.ndarray, mascara: np.ndarray, cajas=(), elegida=None) -> np.ndarray:
    """La imagen (con lo que se ve) y la máscara, una junto a la otra, del mismo alto. En la máscara, el contorno de lo que el programa toma por
    cajas: en verde la elegida y, si se da `elegida`, en gris fino las demás manchas (que se ignoran)."""
    derecha = cv2.cvtColor(mascara, cv2.COLOR_GRAY2BGR)
    for d in cajas:
        pts = [np.round(d.esquinas_px).astype(np.int32)]
        if elegida is not None and d is not elegida:
            cv2.polylines(derecha, pts, True, (0, 0, 200), 1, cv2.LINE_AA)               # roja y fina: se ve, pero no se usa
        else:
            cv2.polylines(derecha, pts, True, (0, 220, 0), 2, cv2.LINE_AA)
    cv2.putText(derecha, "mascara", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 200, 255), 2, cv2.LINE_AA)
    if derecha.shape[:2] != vista.shape[:2]:
        derecha = cv2.resize(derecha, (vista.shape[1], vista.shape[0]), interpolation=cv2.INTER_NEAREST)
    return np.hstack([vista, derecha])


# ---------------------------------------------------------------- lo que lee el programa y el error
@dataclass(frozen=True)
class Real:
    """Las medidas reales de la caja de prueba (con regla); lo que no se conoce, None."""
    largo: float | None = None
    ancho: float | None = None
    centro: tuple[float, float] | None = None


@dataclass(frozen=True)
class Lectura:
    """Lo que lee el programa de la caja: la mediana de las últimas imágenes en las que se vio."""
    n: int
    x: float
    y: float
    giro: float
    largo: float
    ancho: float
    alto: float
    confianza: float
    toca_borde: bool
    pared_mm: float


@dataclass(frozen=True)
class Errores:
    largo: float | None
    ancho: float | None
    centro: float | None
    maximo: float
    ok: bool                         # todos los errores conocidos son menores que UMBRAL_ERROR_MM


class Medidor:
    """Las últimas `n` detecciones de la caja elegida y su mediana: una sola imagen puede bailar unos mm, la mediana de ~10 no."""

    def __init__(self, n: int = N_MEDIANA):
        self._lecturas: deque = deque(maxlen=n)

    def reiniciar(self) -> None:
        """Hay que llamarlo cuando cambia algo que cambia la medida (el color, la altura de la caja, la calibración): lo anterior ya no vale."""
        self._lecturas.clear()

    def anadir(self, d) -> None:
        """Una detección (de `vision.deteccion`) de la caja elegida en una imagen, o None si en esa imagen no se vio ninguna."""
        if d is not None:
            self._lecturas.append(d)

    def lectura(self) -> Lectura | None:
        if not self._lecturas:
            return None
        ds = list(self._lecturas)
        # el giro tiene periodo de 180° (un rectángulo): se promedia con el ángulo doble, para que +89° y -89° no den 0°
        a2 = np.radians([2.0 * d.giro_deg for d in ds])
        giro = float(np.degrees(np.arctan2(np.mean(np.sin(a2)), np.mean(np.cos(a2)))) / 2.0)
        mediana = lambda valores: float(np.median(valores))  # noqa: E731
        return Lectura(len(ds), mediana([d.centro[0] for d in ds]), mediana([d.centro[1] for d in ds]), giro, mediana([d.largo for d in ds]),
                       mediana([d.ancho for d in ds]), mediana([d.alto for d in ds]), mediana([d.confianza for d in ds]), bool(ds[-1].recortada),
                       mediana([d.pared_mm for d in ds]))


def errores(lectura: Lectura | None, real: Real) -> Errores | None:
    """El error en mm de lo leído frente a lo real: del largo, del ancho y, si se dio dónde está la caja, del centro. None si no hay lectura o no
    se ha tecleado ninguna medida. El largo es el mayor de los dos lados, escriba el usuario el que escriba primero."""
    if lectura is None:
        return None
    lados = sorted([v for v in (real.largo, real.ancho) if v is not None], reverse=True)
    e_largo = e_ancho = e_centro = None
    if real.largo is not None and real.ancho is not None:
        e_largo, e_ancho = abs(lectura.largo - lados[0]), abs(lectura.ancho - lados[1])
    elif len(lados) == 1:       # solo un lado: se compara con el más parecido
        e_largo = min(abs(lectura.largo - lados[0]), abs(lectura.ancho - lados[0]))
    if real.centro is not None:
        e_centro = math.hypot(lectura.x - real.centro[0], lectura.y - real.centro[1])
    conocidos = [e for e in (e_largo, e_ancho, e_centro) if e is not None]
    if not conocidos:
        return None
    return Errores(e_largo, e_ancho, e_centro, max(conocidos), max(conocidos) < UMBRAL_ERROR_MM)


def texto_lectura(lectura: Lectura | None, err: Errores | None, n_pedidas: int = N_MEDIANA) -> list[str]:
    """Las líneas que enseña la ventana con lo que lee el programa."""
    if lectura is None:
        return ["No veo ninguna caja: ajusta el color (pestaña 4) o pon la caja sobre la superficie."]
    lineas = [f"Centro  x = {lectura.x:.0f} mm,  y = {lectura.y:.0f} mm,  giro {lectura.giro:.0f}°",
              f"Largo {lectura.largo:.0f} mm  ·  ancho {lectura.ancho:.0f} mm  ·  alto {lectura.alto:.0f} mm",
              f"Confianza {lectura.confianza:.2f}  (mediana de {lectura.n} de {n_pedidas} imágenes)"]
    if lectura.toca_borde:
        lineas.append("AVISO: la caja toca el borde de la imagen: puede faltarle parte. Muévela hacia el centro.")
    if lectura.pared_mm >= 5.0:
        lineas.append(f"Nota: la pared que ve la cámara infla la medida unos {lectura.pared_mm:.0f} mm (la caja lejos del centro de la imagen).")
    if err is not None:
        partes = [f"{n} {e:.1f} mm" for n, e in (("largo", err.largo), ("ancho", err.ancho), ("centro", err.centro)) if e is not None]
        lineas.append(("ERROR: " if not err.ok else "Error: ") + ", ".join(partes) + (f"  → {'BIEN' if err.ok else 'MAL'} (objetivo < {UMBRAL_ERROR_MM:g} mm)"))
    else:
        lineas.append("Teclea el largo y el ancho reales de la caja para ver el error.")
    return lineas


# ---------------------------------------------------------------- estado de la calibración
@dataclass(frozen=True)
class EstadoCalibracion:
    etiqueta: str            # «SIN CALIBRAR», «APROXIMADA» o «MEDIDA»
    nivel: str               # «mal», «aviso» u «ok» (el color con que se pinta)
    detalle: str


def estado_calibracion(asistente) -> EstadoCalibracion:
    """«MEDIDA» si los intrínsecos salen de fotos del tablero y la posición de esquinas tocadas con el robot, con su error; «APROXIMADA» en cuanto
    una de las dos cosas es una suposición (solo el campo de visión, o el tablero puesto en casa), con el motivo."""
    if asistente.modelo is None:
        faltan = ("los intrínsecos (pestaña 2) y la posición de la cámara en la base (pestaña 3)" if asistente.K is None
                  else "la posición de la cámara en la base (pestaña 3)")
        return EstadoCalibracion("SIN CALIBRAR", "mal", f"Falta {faltan}. Sin ella la caja no se mide en mm.")
    info = asistente.modelo.info
    validacion = info.get("rms_validacion_mm")
    error = validacion if validacion is not None else info.get("rms_toques_mm")
    texto_error = "" if error is None else f"Error {error:.1f} mm ({'validación' if validacion is not None else 'puntos tocados'}). "
    motivos = []
    if not asistente.intrinsecos_de_fotos:
        motivos.append(f"los intrínsecos no salen de fotos del tablero ({asistente.origen_intrinsecos})")
    if asistente.posicion_en_casa:
        motivos.append("el tablero se puso «en casa», sin tocar esquinas con el robot")
    if info.get("criterio") == "repetir":
        motivos.append("la posición salió mal (error alto): repítela con el tablero bien tendido y entero")
    if motivos:
        return EstadoCalibracion("APROXIMADA", "aviso", texto_error + "; ".join(motivos).capitalize() + ".")
    return EstadoCalibracion("MEDIDA", "ok", texto_error.strip() or "Intrínsecos con fotos y posición con esquinas tocadas.")


def siguiente_paso(asistente, n_fotos: int, hay_imagen: bool, lectura: Lectura | None, guardado: bool) -> str:
    """Lo que toca hacer ahora, en una frase (la ventana la tiene siempre a la vista)."""
    if not hay_imagen:
        return "Abre la cámara (arriba)."
    if asistente.K is None:
        return ("Pestaña 2: guarda fotos del tablero en distintas posiciones (con Espacio) y calcula los intrínsecos." if n_fotos
                else "Pestaña 1: mide un cuadro del tablero impreso. Pestaña 2: guarda unas 15 fotos.")
    if asistente.modelo is None:
        return "Pestaña 3: deja la cámara fija con el tablero en la superficie de recogida y calcula la posición."
    if lectura is None:
        return "Pestaña 4: pon la caja en la superficie y ajusta el color hasta que su máscara sea una mancha blanca limpia."
    if not guardado:
        return "Pestaña 5: teclea las medidas reales de la caja, mira el error y pulsa «Guardar todo»."
    return "Guardado. Para repetir, mueve la caja y mira otra vez el error; si cambia la cámara de sitio, vuelve a la pestaña 3."


# ---------------------------------------------------------------- guardar todo
@dataclass(frozen=True)
class Guardado:
    camara_json: Path
    config: Path
    copias: list[Path]
    avisos: list[str]


def _relativa(ruta: Path, base: Path) -> str:
    """La ruta como se escribe en el JSON de la celda: relativa a su carpeta si cuelga de ella (así se puede mover el repositorio), si no, entera."""
    try:
        return ruta.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(ruta)


def seccion_camara(config: dict, sesion: Sesion, ruta_camara: Path, base: Path, tam: tuple[int, int]) -> dict:
    """La sección `camara` del JSON de la celda con lo de esta sesión; el resto de sus claves (visor, cajas, notas...) se queda como estaba."""
    cam = dict(config.get("camara") or {})
    cam["calibracion"] = _relativa(ruta_camara, base)
    origen = dict(cam.get("origen") or {})
    origen.update({"tipo": "opencv", "indice": int(sesion.indice), "tam": [int(tam[0]), int(tam[1])]})
    origen.pop("url", None)            # la dirección del móvil lleva la clave: no va a un fichero
    cam["origen"] = origen
    cam["modo"] = "color"
    for clave in ("color", "hsv_bajo", "hsv_alto"):
        cam.pop(clave, None)
    nombre = nombre_de_rango(sesion.hsv_bajo, sesion.hsv_alto)
    if nombre is not None:
        cam["color"] = nombre
    else:
        cam["hsv_bajo"], cam["hsv_alto"] = list(sesion.hsv_bajo), list(sesion.hsv_alto)
    cam["alto_mm"] = float(sesion.alto_caja)
    params = dict(cam.get("params") or {})
    params.update({"area_min_px": float(sesion.area_min_px), "lado_min_mm": float(sesion.lado_min_mm),
                   "apertura_px": int(sesion.apertura_px), "cierre_px": int(sesion.cierre_px)})
    cam["params"] = params
    return cam


def avisos_de_valores(config: dict, sesion: Sesion, z_calibracion: float) -> list[str]:
    """Lo que RAPID manda (la superficie y el punto de recogida, que se teclean en la app del FlexPendant) puede no ser lo que se usó aquí: se
    compara con lo que lleva el JSON de la celda, que es el valor con el que arranca."""
    celda = config.get("celda") or {}
    avisos = []
    z_json = celda.get("z_cinta")
    if z_json is not None and abs(float(z_json) - z_calibracion) > 0.5:
        avisos.append(f"La superficie de la calibración está a {z_calibracion:g} mm y celda.z_cinta del JSON es {float(z_json):g} mm. "
                      "El programa usa la altura que RAPID reciba de la app del FlexPendant (Parámetros → Recogida): pon la misma.")
    recogida = celda.get("centro_recogida")
    if sesion.modo_posicion == "casa" and recogida is not None and math.hypot(float(recogida[0]) - sesion.centro_x, float(recogida[1]) - sesion.centro_y) > 1.0:
        avisos.append(f"El centro del tablero que se usó en casa ({sesion.centro_x:g}, {sesion.centro_y:g}) no es el punto de recogida del JSON "
                      f"({float(recogida[0]):g}, {float(recogida[1]):g}). En el laboratorio, la posición buena sale de esquinas tocadas.")
    return avisos


def guardar_todo(asistente, sesion: Sesion, tam_entregado, ruta_camara=None, ruta_config=None, ahora: datetime | None = None,
                 desde_url: bool = False) -> Guardado:
    """Escribe `camara_lab.json` (la calibración) y la sección `camara` de `config_celda_lab.json` (calibracion, origen con el índice y la resolución
    de esta sesión, modo, color o hsv_*, alto_mm y los parámetros de la detección), guardando antes una copia de cada fichero que ya existía
    (`<nombre>.anterior-AAAAMMDD-HHMMSS`). ValueError, sin escribir nada, si falta calibración o la cámara no da la resolución con la que se calibró."""
    if asistente.modelo is None:
        raise ValueError("todavía no hay calibración: calcula la posición de la cámara (pestaña 3)")
    if tam_entregado is None:
        raise ValueError("la cámara aún no da imagen: ábrela antes de guardar")
    tam = (int(tam_entregado[0]), int(tam_entregado[1]))
    if tam != tuple(asistente.modelo.tam):
        raise ValueError(f"la calibración es de {asistente.modelo.tam[0]}x{asistente.modelo.tam[1]} y la cámara da {tam[0]}x{tam[1]}: "
                         "el programa necesita la misma resolución. Elige la de la calibración o calibra de nuevo")
    ruta_camara, ruta_config = Path(ruta_camara or RUTA_CAMARA_LAB), Path(ruta_config or RUTA_CONFIG_LAB)
    try:
        config = json.loads(ruta_config.read_text(encoding="utf-8"))
    except OSError as e:
        raise ValueError(f"no puedo leer {ruta_config}: {e}") from None
    except ValueError as e:
        raise ValueError(f"{ruta_config} no es un JSON válido ({e}): no lo toco") from None
    if not isinstance(config, dict):
        raise ValueError(f"{ruta_config} no es un JSON de celda: no lo toco")
    ahora = ahora or datetime.now()
    sello = ahora.strftime("%Y%m%d-%H%M%S")
    copias = []
    for ruta in (ruta_camara, ruta_config):
        if ruta.is_file():
            copia = ruta.with_name(f"{ruta.name}.anterior-{sello}")
            shutil.copy2(ruta, copia)
            copias.append(copia)
    estado = estado_calibracion(asistente)
    cam = seccion_camara(config, sesion, ruta_camara, ruta_config.parent, tam)
    cam["_calibracion"] = (f"{ruta_camara.name} escrita por calibracion.app_camara el {ahora.strftime('%d-%m-%Y %H:%M')}: calibracion {estado.etiqueta}. "
                           f"{estado.detalle}")
    config["camara"] = cam
    asistente.guardar(ruta_camara)
    ruta_config.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    avisos = avisos_de_valores(config, sesion, float(asistente.modelo.info.get("z_plano_mm", sesion.z_superficie)))
    if desde_url:
        avisos.append(f"Esta sesión usa el móvil por dirección: en el JSON queda la cámara {sesion.indice}, no la dirección (lleva la clave). "
                      "Para usar el móvil en la celda, la dirección se da al abrirla, no en el JSON.")
    if estado.etiqueta != "MEDIDA":
        avisos.append(f"Calibración {estado.etiqueta}: {estado.detalle}")
    return Guardado(ruta_camara, ruta_config, copias, avisos)
