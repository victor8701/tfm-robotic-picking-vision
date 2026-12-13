"""Campo de visión a partir de la altura de la cámara (para una cámara de la que no se sabe: un móvil con gran angular tiene 100-120°)."""
import numpy as np
import pytest

from calibracion.asistente import Asistente
from nucleo.geometria import Pose
from vision.deteccion import detectar_cajas
from vision.escena import CajaSintetica, camara_cenital, escena
from vision.tablero import Tablero

TAM = (1280, 720)
TABLERO = Tablero(9, 6, 25.0)
PARAMS = {"hsv_bajo": (10, 65, 60), "hsv_alto": (30, 255, 255)}


def escena_con(fov, altura=760.0, centro_caja=(820.0, 130.0)):
    cam = camara_cenital(tam=TAM, altura_mm=altura, centro_xy=(700.0, 0.0), fov_horizontal_deg=fov, inclinacion_deg=1.0, z_plano=220.0)
    T = Pose.crear(t=[560.0, -80.0, 220.0])
    return escena(cam, [CajaSintetica(320.0, 248.0, 70.0, 0.0, centro_caja)], tablero=TABLERO, T_base_tablero=T, z_plano=220.0, ruido=1.0)


@pytest.mark.parametrize("fov", [62.0, 90.0, 116.0])
def test_el_campo_de_vision_sale_de_la_altura_de_la_camara_y_el_tablero(fov):
    img = escena_con(fov)
    est = Asistente(9, 6, 25.0).campo_de_vision_desde_altura(img, 760.0)
    assert est == pytest.approx(fov, abs=3.0)


def test_con_el_campo_de_vision_equivocado_la_caja_sale_grande_y_con_el_de_la_altura_bien():
    """Lo que pasaba con el móvil gran angular a 76 cm: con 62° (el supuesto) la caja de 320 x 248 salía de unos 345 x 268; con el campo de visión
    calculado con la altura, de 321 x 249."""
    img = escena_con(116.0)

    def mide(fov):
        a = Asistente(9, 6, 25.0)
        a.usar_campo_de_vision(TAM, fov)
        toques, valida = a.toques_en_casa(700.0, 0.0, 0.0)
        modelo, _ = a.calcular_posicion(img, 220.0, toques, valida, en_casa=True)
        enteras = [d for d in detectar_cajas(img, modelo, 220.0, 70.0, PARAMS) if not d.recortada]
        d = max(enteras, key=lambda c: c.area_px)
        return d.largo, d.ancho
    largo, ancho = mide(62.0)
    assert largo - 320.0 > 15.0 and ancho - 248.0 > 15.0
    a = Asistente(9, 6, 25.0)
    largo, ancho = mide(a.campo_de_vision_desde_altura(img, 760.0))
    assert abs(largo - 320.0) < 5.0 and abs(ancho - 248.0) < 5.0


def test_errores_claros_si_no_hay_tablero_o_la_altura_no_vale():
    a = Asistente(9, 6, 25.0)
    with pytest.raises(ValueError, match="no veo el tablero"):
        a.campo_de_vision_desde_altura(np.full((720, 1280, 3), 120, np.uint8), 760.0)
    img = escena_con(116.0)
    with pytest.raises(ValueError, match="mayor que 0"):
        a.campo_de_vision_desde_altura(img, 0.0)
    with pytest.raises(ValueError, match="no es posible"):
        a.campo_de_vision_desde_altura(img, 50.0)                       # 50 mm daría 175°
