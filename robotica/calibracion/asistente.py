"""Lógica del asistente de calibración de la cámara (sin ventana: la ventana es `calibracion.app_camara`).

Lleva la cuenta de lo que hace falta para dejar un `camara.json` (el que usa la detección de cajas):

  1. Intrínsecos: unas 15 fotos del tablero de ajedrez, en distintas posiciones e inclinaciones (`guardar_foto`, `calcular_intrinsecos`). Si de
     momento solo se sabe el campo de visión, `usar_campo_de_vision`.
  2. Posición de la cámara en la base del robot: una foto con la cámara FIJA y el tablero tendido sobre la superficie donde apoyan las cajas
     (`calcular_posicion`). Con el robot se tocan esquinas y se dan sus x, y; EN CASA (sin robot) se decide dónde está el tablero en la base
     (`toques_en_casa`): «el centro del tablero es el punto (700, 0) del robot y el tablero está derecho», y de ahí sale dónde está la cámara.
  3. `guardar` deja el JSON.

Marco del tablero: esquina (0, 0) junto al cuadrado negro de la esquina de la hoja (arriba a la izquierda con la hoja derecha; si se gira, se va con
ella); las columnas crecen a lo largo del lado largo (+u) y las filas a lo largo del corto (−v).
Con giro 0 el tablero está «derecho»: +u es +x de la base y +v es +y (hacia arriba en la imagen).
"""
from __future__ import annotations

import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calibracion.camara import (InformeExtrinsecos, InformeIntrinsecos, Toque, calibrar_extrinsecos,  # noqa: E402
                                calibrar_intrinsecos_con_esquinas, MIN_IMAGENES_INTRINSECOS)
from vision.camara import ModeloCamara, intrinsecos_por_campo_de_vision  # noqa: E402
from vision.tablero import Tablero, _orientar, detectar_esquinas, pose_tablero  # noqa: E402

FOTOS_RECOMENDADAS = 15
SEPARACION_MIN_PX = 25.0          # una foto nueva tiene que mover el tablero al menos esto (media de las esquinas) respecto a las ya guardadas
INCLINACION_MIN = 0.05            # diferencia relativa entre lados opuestos del tablero a partir de la cual se considera inclinado
RMS_BUENO_PX = 0.5
RMS_ACEPTABLE_PX = 1.0
ANCHO_RAPIDO_PX = 640             # la detección en vivo se hace con la imagen reducida a este ancho


def _de_fotos(info: dict) -> bool:
    """¿Los intrínsecos de un camara.json salen de fotos del tablero? (los ficheros antiguos solo lo dicen en «intrinsecos»)"""
    if "intrinsecos_de_fotos" in info:
        return bool(info["intrinsecos_de_fotos"])
    return info.get("intrinsecos") == "fotos"


COLOR_COLUMNAS = (0, 140, 255)     # BGR: naranja
COLOR_FILAS = (255, 0, 200)        # magenta
COLOR_ESQUINA = (0, 255, 255)      # amarillo
ROLES_ESQUINAS = ("1", "2", "3", "v")                  # el orden de las líneas del cuadro de esquinas; la v es la que solo comprueba


def ascii_cv(texto: str) -> str:
    """El texto sin tildes ni «ñ»: la letra de OpenCV (Hershey) no sabe dibujarlas y saldrían «??»."""
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


def _texto_con_borde(img: np.ndarray, texto: str, origen: tuple[int, int], color, escala: float) -> None:
    cv2.putText(img, texto, origen, cv2.FONT_HERSHEY_SIMPLEX, escala, (0, 0, 0), 5, cv2.LINE_AA)
    cv2.putText(img, texto, origen, cv2.FONT_HERSHEY_SIMPLEX, escala, color, 2, cv2.LINE_AA)


def etiquetas_esquinas(tablero: Tablero, numerar: bool = False) -> list[tuple[tuple[int, int], str]]:
    """Las cuatro esquinas de las puntas, ((columna, fila), texto): (0,0) es el ORIGEN y `numerar` añade en qué orden tocarlas con el robot."""
    uc, uf = tablero.columnas - 1, tablero.filas - 1
    etiquetas = []
    for (c, f), rol in zip(((0, 0), (uc, 0), (0, uf), (uc, uf)), ROLES_ESQUINAS):
        texto = f"{c},{f}" + (" ORIGEN" if (c, f) == (0, 0) else "") + (f" [{rol}]" if numerar else "")
        etiquetas.append(((c, f), texto))
    return etiquetas


def dibujar_leyenda(vista: np.ndarray, esquinas, tablero: Tablero, numerar: bool = False) -> None:
    """Dibuja sobre `vista` (BGR, se modifica) la leyenda del tablero detectado: las flechas de las COLUMNAS y de las FILAS desde el origen
    (0,0), y las cuatro esquinas de las puntas con su «columna,fila». Con `numerar`, además, el número [1] [2] [3] de las que se tocan con el robot y la [v] que solo valida."""
    alto, ancho = vista.shape[:2]
    escala = max(0.5, min(1.0, ancho / 1280.0 * 0.8))
    e = np.asarray(esquinas, dtype=np.float64).reshape(tablero.filas, tablero.columnas, 2)
    uc, uf = tablero.columnas - 1, tablero.filas - 1

    def punto(c: int, f: int) -> tuple[int, int]:
        return int(round(e[f, c, 0])), int(round(e[f, c, 1]))

    centro = e.reshape(-1, 2).mean(axis=0)
    origen, fin_c, fin_f = punto(0, 0), punto(uc, 0), punto(0, uf)
    cv2.arrowedLine(vista, origen, fin_c, COLOR_COLUMNAS, 3, cv2.LINE_AA, tipLength=0.05)
    cv2.arrowedLine(vista, origen, fin_f, COLOR_FILAS, 3, cv2.LINE_AA, tipLength=0.05)

    def hacia(p: tuple[float, float], destino: np.ndarray) -> np.ndarray:
        """Vector unitario desde p hacia `destino` (o hacia fuera del tablero si se da el centro con signo contrario)."""
        d = np.asarray(destino, dtype=np.float64) - np.asarray(p, dtype=np.float64)
        n = float(np.linalg.norm(d))
        return d / n if n > 1e-6 else np.zeros(2)

    def poner(texto: str, p, color, u: np.ndarray, separacion: float) -> None:
        """Escribe `texto` junto a `p`, hacia donde apunta `u`: el borde del texto que mira a p queda a `separacion` de él (nunca encima)."""
        (tw, th), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, escala, 2)
        q = np.asarray(p, dtype=np.float64) + u * separacion
        x = q[0] if u[0] > 0.45 else q[0] - tw if u[0] < -0.45 else q[0] - tw / 2
        arriba = q[1] if u[1] > 0.45 else q[1] - th if u[1] < -0.45 else q[1] - th / 2
        x = int(min(max(x, 4), ancho - tw - 4))
        y = int(min(max(arriba + th, th + 4), alto - 6))
        _texto_con_borde(vista, texto, (x, y), color, escala)

    medio_c = ((origen[0] + fin_c[0]) / 2, (origen[1] + fin_c[1]) / 2)
    medio_f = ((origen[0] + fin_f[0]) / 2, (origen[1] + fin_f[1]) / 2)
    # los nombres de los ejes, por dentro del tablero (a partir de su flecha); las esquinas de las puntas, por fuera
    poner(f"COLUMNAS 0 > {uc}", medio_c, COLOR_COLUMNAS, hacia(medio_c, centro), 14 * escala)
    poner(f"FILAS 0 > {uf}", medio_f, COLOR_FILAS, hacia(medio_f, centro), 14 * escala)
    for (c, f), texto in etiquetas_esquinas(tablero, numerar):
        pc = punto(c, f)
        cv2.circle(vista, pc, 8, COLOR_ESQUINA, 2, cv2.LINE_AA)
        poner(texto, pc, COLOR_ESQUINA, -hacia(pc, centro), 14 * escala)


def diagrama_tablero(tablero: Tablero, ancho: int = 600, alto: int = 330) -> np.ndarray:
    """Dibujo (BGR) de un tablero con sus cuadros y sus esquinas interiores: cuáles son las filas y las columnas, cuál es la (0,0) y cuáles las
    últimas. Es el de la ayuda de la ventana."""
    img = np.full((alto, ancho, 3), 255, np.uint8)
    nc, nf = tablero.columnas + 1, tablero.filas + 1                 # cuadros
    lado = int(min((ancho - 190) / nc, (alto - 120) / nf))
    ox, oy = 100, 70
    for fi in range(nf):
        for ci in range(nc):
            x, y = ox + ci * lado, oy + fi * lado
            cv2.rectangle(img, (x, y), (x + lado, y + lado), (0, 0, 0) if (fi + ci) % 2 == 0 else (255, 255, 255), -1)
            cv2.rectangle(img, (x, y), (x + lado, y + lado), (160, 160, 160), 1)

    def esquina(c: int, f: int) -> tuple[int, int]:
        return ox + (c + 1) * lado, oy + (f + 1) * lado

    for f in range(tablero.filas):
        for c in range(tablero.columnas):
            cv2.circle(img, esquina(c, f), 3, (60, 60, 230), -1, cv2.LINE_AA)           # rojo: esquina interior
    uc, uf = tablero.columnas - 1, tablero.filas - 1
    cv2.arrowedLine(img, (ox, oy - 26), (ox + nc * lado, oy - 26), COLOR_COLUMNAS, 3, cv2.LINE_AA, tipLength=0.03)
    cv2.putText(img, f"COLUMNAS 0 > {uc}", (ox, oy - 36), cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLOR_COLUMNAS, 2, cv2.LINE_AA)
    cv2.arrowedLine(img, (ox - 26, oy), (ox - 26, oy + nf * lado), COLOR_FILAS, 3, cv2.LINE_AA, tipLength=0.03)
    cv2.putText(img, f"FILAS", (6, oy + nf * lado // 2 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLOR_FILAS, 2, cv2.LINE_AA)
    cv2.putText(img, f"0 > {uf}", (6, oy + nf * lado // 2 + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLOR_FILAS, 2, cv2.LINE_AA)
    puestos = (((0, 0), (12, 24)), ((uc, 0), (-12, 24)), ((0, uf), (12, -12)), ((uc, uf), (-12, -12)))
    for ((c, f), (dx, dy)), (_, texto) in zip(puestos, etiquetas_esquinas(tablero)):
        p = esquina(c, f)
        cv2.circle(img, p, 9, (0, 170, 255), 2, cv2.LINE_AA)
        (tw, th), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
        x = p[0] + dx - (tw if dx < 0 else 0)
        y = p[1] + dy
        cv2.rectangle(img, (x - 3, y - th - 3), (x + tw + 3, y + 5), (255, 255, 255), -1)
        cv2.putText(img, texto, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 120, 220), 2, cv2.LINE_AA)
    pie = oy + nf * lado + 26
    cv2.putText(img, "Esquina interior = punto rojo = donde se tocan 4 cuadros", (ox, pie), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (60, 60, 230), 1, cv2.LINE_AA)
    cv2.putText(img, f"{nc} x {nf} cuadros -> {tablero.columnas} x {tablero.filas} esquinas interiores", (ox, pie + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (40, 40, 40), 1, cv2.LINE_AA)
    return img


@dataclass(frozen=True)
class Resumen:
    n: int
    recomendadas: int
    celdas_cubiertas: int       # de 9 (cuadrícula 3 x 3 de la imagen)
    inclinadas: int
    consejo: str


class Asistente:
    def __init__(self, columnas: int = 9, filas: int = 6, cuadro_mm: float = 25.0):
        self.tablero = Tablero(columnas, filas, cuadro_mm)
        self._fotos: list[tuple[np.ndarray, np.ndarray]] = []     # (imagen BGR, esquinas precisas)
        self.tam: tuple[int, int] | None = None
        self.K: np.ndarray | None = None
        self.dist: np.ndarray | None = None
        self.informe_intrinsecos: InformeIntrinsecos | None = None
        self.origen_intrinsecos = ""                              # «fotos» o «campo de visión»
        self.intrinsecos_de_fotos = False                         # True: salen de fotos del tablero (los de un camara.json, si el suyo lo dice); False: solo el campo de visión
        self.posicion_en_casa = False                             # True: el tablero se puso «en casa» (sin tocar esquinas con el robot): la posición es aproximada
        self.modelo: ModeloCamara | None = None
        self.informe_posicion: InformeExtrinsecos | None = None

    # ---------------------------------------------------------------- tablero
    def configurar_tablero(self, columnas: int, filas: int, cuadro_mm: float) -> None:
        """Cambia el tablero. Si cambia, las fotos guardadas ya no valen y se pierden."""
        nuevo = Tablero(int(columnas), int(filas), float(cuadro_mm))
        if nuevo != self.tablero:
            self.tablero = nuevo
            self.borrar_fotos()
            self.K = self.dist = self.informe_intrinsecos = self.modelo = self.informe_posicion = None

    @property
    def aviso_tablero(self) -> str:
        if not self.tablero.origen_inequivoco:
            return (f"Un tablero de {self.tablero.columnas}x{self.tablero.filas} esquinas puede salir girado 180° y el origen sería ambiguo: usa una cuenta "
                    "par y otra impar (9x6, 7x4...).")
        return ""

    # ---------------------------------------------------------------- detección en vivo
    def esquinas_rapidas(self, bgr: np.ndarray) -> np.ndarray | None:
        """Esquinas del tablero (en píxeles de `bgr`) con una detección rápida, para dibujarlas en vivo; None si no lo ve entero.

        Primero la clásica con la imagen reducida (3 ms, vale si el tablero ocupa más de un cuarto del ancho). Si falla, el detector de
        sectores sin modo exhaustivo con la imagen entera (~0,1 s, aguanta tableros pequeños o lejanos: cuadros de 9 px) que además
        sale pronto cuando no hay tablero. El preciso (`detectar_esquinas`, hasta varios segundos sin tablero) solo se usa al guardar fotos."""
        alto, ancho = bgr.shape[:2]
        k = min(1.0, ANCHO_RAPIDO_PX / ancho)
        patron = (self.tablero.columnas, self.tablero.filas)
        chica = cv2.resize(bgr, (round(ancho * k), round(alto * k)), interpolation=cv2.INTER_AREA) if k < 1.0 else bgr
        gris = cv2.cvtColor(chica, cv2.COLOR_BGR2GRAY)
        ok, esq = cv2.findChessboardCorners(gris, patron, flags=cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE | cv2.CALIB_CB_FAST_CHECK)
        if ok:
            return _orientar(esq.reshape(-1, 2).astype(np.float64) / k, self.tablero, gris if k >= 1.0 else cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY))
        if hasattr(cv2, "findChessboardCornersSB"):
            entera = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
            ok, esq = cv2.findChessboardCornersSB(entera, patron, flags=0)
            if ok:
                return _orientar(esq.reshape(-1, 2).astype(np.float64), self.tablero, entera)
        return None

    # ---------------------------------------------------------------- intrínsecos
    @property
    def n_fotos(self) -> int:
        return len(self._fotos)

    def borrar_fotos(self) -> None:
        self._fotos.clear()
        self.tam = None if self.K is None else self.tam

    def quitar_ultima(self) -> bool:
        if not self._fotos:
            return False
        self._fotos.pop()
        return True

    def guardar_foto(self, bgr: np.ndarray) -> tuple[bool, str]:
        """Guarda la foto para los intrínsecos si se ve el tablero entero (detección precisa, ~0,5 s) y no es casi igual a otra ya guardada."""
        tam = (bgr.shape[1], bgr.shape[0])
        if self._fotos and tam != (self._fotos[0][0].shape[1], self._fotos[0][0].shape[0]):
            return False, "la cámara ha cambiado de resolución: borra las fotos y empieza otra vez"
        esq = detectar_esquinas(bgr, self.tablero)
        if esq is None:
            return False, (f"no veo el tablero entero: que salga completo, sin brillos y enfocado (busco {self.tablero.columnas}x{self.tablero.filas} esquinas interiores, o sea los cuadros menos uno)")
        for _, otras in self._fotos:
            if float(np.mean(np.linalg.norm(esq - otras, axis=1))) < SEPARACION_MIN_PX:
                return False, "esta foto es casi igual a una ya guardada: mueve o inclina el tablero"
        self._fotos.append((bgr.copy(), esq))
        self.tam = tam
        return True, f"foto {len(self._fotos)} guardada"

    @staticmethod
    def _inclinado(esq: np.ndarray, tablero: Tablero) -> bool:
        """El tablero se ve en perspectiva (inclinado): sus lados opuestos no miden lo mismo."""
        c, f = tablero.columnas, tablero.filas
        arriba, abajo = np.linalg.norm(esq[c - 1] - esq[0]), np.linalg.norm(esq[c * f - 1] - esq[c * (f - 1)])
        izq, der = np.linalg.norm(esq[c * (f - 1)] - esq[0]), np.linalg.norm(esq[c * f - 1] - esq[c - 1])
        return abs(arriba / abajo - 1.0) > INCLINACION_MIN or abs(izq / der - 1.0) > INCLINACION_MIN

    def resumen(self) -> Resumen:
        """Cuántas fotos hay, cuántas de las 9 zonas de la imagen cubren y cuántas con el tablero inclinado, y qué falta."""
        celdas, inclinadas = set(), 0
        for bgr, esq in self._fotos:
            alto, ancho = bgr.shape[:2]
            cx, cy = esq.mean(axis=0)
            celdas.add((min(2, int(3 * cx / ancho)), min(2, int(3 * cy / alto))))
            inclinadas += self._inclinado(esq, self.tablero)
        n = len(self._fotos)
        if n < MIN_IMAGENES_INTRINSECOS:
            consejo = f"faltan al menos {MIN_IMAGENES_INTRINSECOS - n} fotos"
        elif len(celdas) < 5:
            consejo = "lleva el tablero a los bordes y las esquinas de la imagen: hay zonas sin cubrir"
        elif inclinadas < 3:
            consejo = "inclina el tablero (como una hoja medio levantada) en algunas fotos"
        elif n < FOTOS_RECOMENDADAS:
            consejo = f"bien; con {FOTOS_RECOMENDADAS - n} más será mejor"
        else:
            consejo = "suficientes fotos: calcula los intrínsecos"
        return Resumen(n, FOTOS_RECOMENDADAS, len(celdas), inclinadas, consejo)

    def calcular_intrinsecos(self) -> InformeIntrinsecos:
        """K y distorsión con las fotos guardadas. ValueError si hay pocas."""
        if not self._fotos:
            raise ValueError(f"no hay fotos: guarda al menos {MIN_IMAGENES_INTRINSECOS}")
        esquinas = {f"foto_{i + 1:02d}": esq for i, (_, esq) in enumerate(self._fotos)}
        informe = calibrar_intrinsecos_con_esquinas(esquinas, self.tam, self.tablero)
        self.informe_intrinsecos, self.K, self.dist, self.tam = informe, informe.K, informe.dist, informe.tam
        self.origen_intrinsecos = "fotos"
        self.intrinsecos_de_fotos = True
        self.modelo = self.informe_posicion = None
        return informe

    @staticmethod
    def veredicto_intrinsecos(rms_px: float) -> str:
        return "muy bien" if rms_px < RMS_BUENO_PX else ("aceptable" if rms_px < RMS_ACEPTABLE_PX else "repite con más fotos y más variadas")

    def usar_campo_de_vision(self, tam: tuple[int, int], fov_horizontal_deg: float) -> None:
        """Sin fotos: solo el campo de visión de la cámara (una webcam suele tener 60-70°). Menos preciso (sin distorsión)."""
        self.tam = (int(tam[0]), int(tam[1]))
        self.K, self.dist = intrinsecos_por_campo_de_vision(self.tam, fov_horizontal_deg), np.zeros(5)
        self.informe_intrinsecos = None
        self.origen_intrinsecos = f"campo de visión de {fov_horizontal_deg:g}°"
        self.intrinsecos_de_fotos = False
        self.modelo = self.informe_posicion = None

    def campo_de_vision_desde_altura(self, bgr: np.ndarray, altura_mm: float) -> float:
        """Campo de visión horizontal (°) que hace que el tablero de la foto salga a `altura_mm` de la cámara (la distancia de la lente al tablero,
        medida con una cinta, con la cámara mirando hacia abajo). Sirve cuando no se conoce el de la cámara: un móvil con gran angular tiene 100-120°
        y una webcam, 60-70°; con un valor equivocado, las medidas de lo que no está en el plano del tablero (la tapa de la caja) salen mal."""
        if altura_mm <= 0:
            raise ValueError("la altura de la cámara son milímetros, mayor que 0")
        esq = self.esquinas_rapidas(bgr)
        if esq is None:
            raise ValueError(f"no veo el tablero entero ({self.tablero.columnas}x{self.tablero.filas} esquinas): ponlo entero en la imagen, plano, y repite")
        ancho = bgr.shape[1]
        K0 = intrinsecos_por_campo_de_vision((ancho, bgr.shape[0]), 62.0)
        T, _ = pose_tablero(esq, self.tablero, K0, np.zeros(5))
        t = self.tablero
        centro = T @ np.array([(t.columnas - 1) * t.cuadro_mm / 2.0, -(t.filas - 1) * t.cuadro_mm / 2.0, 0.0, 1.0])
        if centro[2] <= 0:
            raise ValueError("no se pudo estimar la distancia al tablero")
        f = K0[0, 0] * altura_mm / centro[2]                      # la distancia estimada crece con f: basta con reescalar
        fov = float(np.degrees(2.0 * np.arctan(ancho / 2.0 / f)))
        if not 20.0 <= fov <= 140.0:
            raise ValueError(f"con {altura_mm:g} mm de altura sale un campo de visión de {fov:.0f}°, que no es posible (entre 20 y 140): revisa la altura "
                             "(de la lente al tablero, en mm) y que el tablero sea el que tienes puesto (columnas, filas y lado del cuadro)")
        return fov

    def usar_intrinsecos_de(self, ruta) -> None:
        """Reutiliza los intrínsecos de un camara.json anterior (la misma cámara y resolución): si solo has movido la cámara basta repetir la
        posición (paso 3). ValueError si el fichero no vale."""
        m = ModeloCamara.cargar(ruta)
        self.K, self.dist, self.tam = m.K, m.dist, m.tam
        self.informe_intrinsecos = None
        self.origen_intrinsecos = f"los de {Path(ruta).name}"
        self.intrinsecos_de_fotos = _de_fotos(m.info)
        self.modelo = self.informe_posicion = None

    def usar_calibracion_de(self, ruta) -> ModeloCamara:
        """Recupera una calibración ya guardada entera (intrínsecos y posición): la app la usa al abrirse para poder probar la detección sin repetir
        la calibración. ValueError si el fichero no vale."""
        m = ModeloCamara.cargar(ruta)
        self.K, self.dist, self.tam = m.K, m.dist, m.tam
        self.informe_intrinsecos = self.informe_posicion = None
        self.origen_intrinsecos = f"los de {Path(ruta).name}"
        self.intrinsecos_de_fotos = _de_fotos(m.info)
        self.posicion_en_casa = m.info.get("posicion") == "casa"
        self.modelo = m
        return m

    # ---------------------------------------------------------------- posición de la cámara en la base
    def _base_de(self, uv: np.ndarray, origen: np.ndarray, giro_deg: float) -> np.ndarray:
        a = np.radians(giro_deg)
        R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        return origen + R @ uv

    def toques_en_casa(self, centro_x: float, centro_y: float, giro_deg: float = 0.0) -> tuple[list[Toque], list[Toque]]:
        """«Toques» de mentira para trabajar sin robot: el centro del tablero está en el punto (centro_x, centro_y) de la base y el tablero está girado
        giro_deg (antihorario visto desde arriba; 0 = derecho, columnas hacia +x). Devuelve (toques, validación): tres esquinas para el ajuste y otras
        dos, independientes, para comprobar."""
        t = self.tablero
        plano = t.puntos_plano()
        centro_uv = np.array([(t.columnas - 1) * t.cuadro_mm / 2.0, -(t.filas - 1) * t.cuadro_mm / 2.0])
        a = np.radians(giro_deg)
        R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        origen = np.array([centro_x, centro_y]) - R @ centro_uv

        def toque(c: int, f: int) -> Toque:
            p = self._base_de(plano[t.indice(c, f)], origen, giro_deg)
            return Toque(c, f, float(p[0]), float(p[1]))
        c, f = t.columnas, t.filas
        return ([toque(0, 0), toque(c - 1, 0), toque(0, f - 1)], [toque(c - 1, f - 1), toque(c // 2, f // 2)])

    def calcular_posicion(self, bgr: np.ndarray, z_plano: float, toques: list[Toque], validacion: list[Toque] | None = None,
                          en_casa: bool = False) -> tuple[ModeloCamara, InformeExtrinsecos]:
        """Pose de la cámara en la base con una foto de la cámara fija y el tablero tendido sobre el plano z = z_plano. en_casa: los toques son
        los de `toques_en_casa` (el tablero puesto a ojo), no esquinas tocadas con el robot."""
        if self.K is None:
            raise ValueError("primero los intrínsecos: calcúlalos con las fotos o usa el campo de visión")
        if (bgr.shape[1], bgr.shape[0]) != self.tam:
            raise ValueError(f"los intrínsecos son de {self.tam[0]}x{self.tam[1]} y la cámara da {bgr.shape[1]}x{bgr.shape[0]}: usa la misma resolución")
        modelo, informe = calibrar_extrinsecos(bgr, self.K, self.dist, self.tablero, toques, z_plano, validacion)
        self.modelo, self.informe_posicion = modelo, informe
        self.posicion_en_casa = bool(en_casa)
        return modelo, informe

    # ---------------------------------------------------------------- resultado
    def guardar(self, ruta) -> Path:
        """Deja el camara.json (intrínsecos + posición en la base)."""
        if self.modelo is None:
            raise ValueError("todavía no hay calibración: calcula la posición de la cámara (paso 3)")
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        info = dict(self.modelo.info)
        info["intrinsecos"] = self.origen_intrinsecos
        info["intrinsecos_de_fotos"] = self.intrinsecos_de_fotos
        info["posicion"] = "casa" if self.posicion_en_casa else "robot"
        if self.informe_intrinsecos is not None:
            info["rms_intrinsecos_px"] = self.informe_intrinsecos.rms_px
            info["fotos_intrinsecos"] = self.informe_intrinsecos.n_usadas
        ModeloCamara(self.modelo.K, self.modelo.dist, self.modelo.T_base_cam, self.modelo.tam, info).guardar(ruta)
        return ruta
