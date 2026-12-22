"""Modelo de una cámara calibrada: intrínsecos, distorsión y pose en la base del robot (mm).

Con él se pasa de un píxel a un punto de un plano horizontal de la celda (la cinta, la tapa de una caja) y al revés.
Se guarda en un JSON que escribe el programa de calibración (`python -m calibracion.camara`) y que lee la detección
de cajas (`vision.deteccion`, `celda.percepcion.FuenteCamara`).

Marcos: base = el del robot (x, y en el plano de la cinta, z hacia arriba). La cámara se describe con
`T_base_cam`: pose del marco óptico (x a la derecha de la imagen, y hacia abajo, z hacia delante) en la base.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from nucleo.geometria import Pose

FORMATO = "camara-celda-1"


def intrinsecos_por_campo_de_vision(tam: tuple[int, int], fov_horizontal_deg: float) -> np.ndarray:
    """K aproximada de una cámara de la que solo se sabe el campo de visión horizontal (píxeles cuadrados, centro de la
    imagen). Vale para pruebas en casa con fotos de móvil; en la celda hay que calibrar (`calibracion.camara intrinsecos`)."""
    ancho, alto = tam
    f = (ancho / 2.0) / np.tan(np.radians(fov_horizontal_deg) / 2.0)
    return np.array([[f, 0.0, ancho / 2.0], [0.0, f, alto / 2.0], [0.0, 0.0, 1.0]])


def modelo_cenital_aproximado(tam: tuple[int, int], altura_mm: float, fov_horizontal_deg: float, K=None, dist=None) -> "ModeloCamara":
    """Cámara que se supone mirando justo hacia abajo, a `altura_mm` sobre el plano z = 0, con el centro de la imagen sobre el origen.
    Sirve para una primera prueba con fotos sin tablero ni calibración (las medidas en mm son aproximadas: dependen de que la altura y el
    campo de visión sean los reales y de que la foto sea cenital). x a la derecha de la imagen e y hacia arriba."""
    from nucleo.geometria import desde_matriz
    R = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]])
    return ModeloCamara(intrinsecos_por_campo_de_vision(tam, fov_horizontal_deg) if K is None else np.asarray(K, dtype=np.float64),
                        np.zeros(5) if dist is None else np.asarray(dist, dtype=np.float64),
                        Pose.crear(t=[0.0, 0.0, float(altura_mm)], q=desde_matriz(R)), tam, {"origen": "cenital aproximada", "altura_mm": altura_mm})


@dataclass(frozen=True)
class ModeloCamara:
    K: np.ndarray
    dist: np.ndarray
    T_base_cam: Pose
    tam: tuple[int, int]                      # (ancho, alto) de la imagen en píxeles
    info: dict = field(default_factory=dict)  # lo que dejó la calibración: rms, criterio, fecha...

    @property
    def posicion(self) -> np.ndarray:
        """Centro óptico de la cámara en la base (mm)."""
        return self.T_base_cam.t

    def altura_sobre_el_plano(self) -> float | None:
        """Distancia (mm) del centro óptico al plano de la cinta con el que se calibró (info['z_plano_mm']); None si no se sabe."""
        z = self.info.get("z_plano_mm")
        return abs(float(self.posicion[2]) - float(z)) if isinstance(z, (int, float)) else None

    def dudas(self) -> list[str]:
        """Lo que no es creíble de esta calibración (lista vacía = nada raro), en ASCII para la consola de Windows. Un error de reproyección bajo no
        basta: el 21-dic-2026 salió focal 9102 px, k2 = -765 y la cámara a 5,7 m con 0,24 px de error, y la cámara puso la caja a 640 mm de donde
        estaba. Los límites son anchos a propósito: lo que se rechaza no se parece a ninguna webcam."""
        dudas = []
        ancho, alto = self.tam
        K = np.asarray(self.K, dtype=float)
        d = np.asarray(self.dist, dtype=float).reshape(-1)
        fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
        if not 0.2 * ancho <= fx <= 4.0 * ancho:   # 0,2 = gran angular de unos 135 grados
            dudas.append(f"la focal ({fx:.0f} px) no es creible para una imagen de {ancho} px de ancho (lo normal esta entre {0.3 * ancho:.0f} y "
                         f"{1.5 * ancho:.0f} px)")
        if fy <= 0 or not 0.8 <= fx / fy <= 1.25:
            dudas.append(f"fx ({fx:.0f} px) y fy ({fy:.0f} px) deberian ser casi iguales")
        if abs(cx - ancho / 2.0) > 0.3 * ancho or abs(cy - alto / 2.0) > 0.3 * alto:
            dudas.append(f"el centro optico ({cx:.0f}, {cy:.0f}) esta muy lejos del centro de la imagen ({ancho / 2.0:.0f}, {alto / 2.0:.0f})")
        if len(d) >= 2 and (abs(d[0]) > 2.0 or abs(d[1]) > 5.0):
            dudas.append(f"la distorsion (k1 = {d[0]:.2f}, k2 = {d[1]:.2f}) es absurda: lo normal esta entre -1 y 1")
        if len(d) >= 4 and (abs(d[2]) > 0.2 or abs(d[3]) > 0.2):
            dudas.append(f"la distorsion tangencial (p1 = {d[2]:.3f}, p2 = {d[3]:.3f}) es absurda: lo normal esta por debajo de 0,02")
        altura = self.altura_sobre_el_plano()
        if altura is not None and not 150.0 <= altura <= 4000.0:
            dudas.append(f"la camara queda a {altura:.0f} mm del plano de la cinta: una camara sobre la mesa esta entre 150 y 4000 mm")
        return dudas

    def rayos_base(self, px) -> np.ndarray:
        """Direcciones unitarias, en la base, de los rayos que pasan por los píxeles (N, 2). Corrige la distorsión."""
        pts = np.asarray(px, dtype=np.float64).reshape(-1, 1, 2)
        n = cv2.undistortPoints(pts, self.K, self.dist).reshape(-1, 2)
        d_cam = np.hstack([n, np.ones((len(n), 1))])
        d = d_cam @ self.T_base_cam.matriz()[:3, :3].T
        return d / np.linalg.norm(d, axis=1, keepdims=True)

    def pixel_a_plano(self, px, z: float) -> np.ndarray:
        """(x, y) en la base de los puntos del plano horizontal de altura z (mm) que se ven en los píxeles (N, 2)."""
        d = self.rayos_base(px)
        o = self.posicion
        if np.any(np.abs(d[:, 2]) < 1e-9):
            raise ValueError("un rayo es paralelo al plano: la cámara no puede medir ahí")
        s = (z - o[2]) / d[:, 2]
        if np.any(s <= 0):
            raise ValueError(f"el plano z = {z:g} mm queda detrás de la cámara (cámara a z = {o[2]:g} mm) o no se ve desde ella")
        return (o + s[:, None] * d)[:, :2]

    def base_a_pixel(self, puntos) -> np.ndarray:
        """Píxeles (N, 2) donde se ven puntos 3D de la base (N, 3), con la distorsión del objetivo."""
        pts = np.asarray(puntos, dtype=np.float64).reshape(-1, 3)
        T = self.T_base_cam.inversa().matriz()
        rvec, _ = cv2.Rodrigues(T[:3, :3])
        px, _ = cv2.projectPoints(pts, rvec, T[:3, 3].reshape(3, 1), self.K, self.dist)
        return px.reshape(-1, 2)

    # ---------------------------------------------------------------- JSON
    def a_dict(self) -> dict:
        return {
            "formato": FORMATO,
            "tam": [int(self.tam[0]), int(self.tam[1])],
            "K": np.asarray(self.K, dtype=float).tolist(),
            "dist": np.asarray(self.dist, dtype=float).reshape(-1).tolist(),
            "T_base_cam": {"t": self.T_base_cam.t.tolist(), "q": self.T_base_cam.q.tolist()},
            "info": self.info,
        }

    @classmethod
    def desde_dict(cls, d: dict) -> "ModeloCamara":
        try:
            if d.get("formato") != FORMATO:
                raise ValueError(f"se esperaba formato {FORMATO!r} y es {d.get('formato')!r}")
            K = np.asarray(d["K"], dtype=np.float64)
            dist = np.asarray(d["dist"], dtype=np.float64).reshape(-1)
            if K.shape != (3, 3):
                raise ValueError("K debe ser 3x3")
            if len(d["tam"]) != 2:
                raise ValueError("tam debe ser [ancho, alto]")
            pose = Pose.crear(t=d["T_base_cam"]["t"], q=d["T_base_cam"]["q"])
        except (KeyError, TypeError) as e:
            raise ValueError(f"calibración de cámara incompleta: falta o sobra {e}") from None
        return cls(K, dist, pose, (int(d["tam"][0]), int(d["tam"][1])), dict(d.get("info", {})))

    def guardar(self, ruta) -> None:
        Path(ruta).write_text(json.dumps(self.a_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def cargar(cls, ruta) -> "ModeloCamara":
        try:
            datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        except OSError as e:
            raise ValueError(f"no puedo leer la calibración de la cámara {ruta}: {e}") from None
        except json.JSONDecodeError as e:
            raise ValueError(f"{ruta} no es un JSON válido: {e}") from None
        return cls.desde_dict(datos)
