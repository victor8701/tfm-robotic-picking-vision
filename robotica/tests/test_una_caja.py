"""Una sola caja: la que usa la celda (la mayor entera, sin las cortadas por el borde) y cómo se dibuja (sin ventana)."""
import cv2
import numpy as np

from calibracion.laboratorio import caja_elegida, lado_a_lado
from test_asistente_calibracion import camara_de_la_celda
from vision.deteccion import dibujar, detectar_cajas, ordenar
from vision.escena import CajaSintetica, escena


def escena_con_tres_manchas():
    """La caja buena (200 x 140), una pequeña y entera, y otra grande cortada por el borde de la imagen."""
    cajas = [CajaSintetica(200.0, 140.0, 120.0, 20.0, (730.0, 30.0)),
             CajaSintetica(80.0, 60.0, 120.0, 0.0, (680.0, -150.0)),
             CajaSintetica(220.0, 150.0, 120.0, 0.0, (730.0, 320.0))]
    cam = camara_de_la_celda()
    return cam, escena(cam, cajas, z_plano=220.0)


def rojo_fino(imagen) -> bool:
    """Hay píxeles rojos (el contorno fino lleva antialiasing: no sale exactamente (0, 0, 200))."""
    b, g, r = (imagen[:, :, k].astype(int) for k in range(3))
    return bool(np.any((r > 120) & (g < 40) & (b < 40)))


def test_se_elige_una_sola_caja_la_mayor_que_no_toca_el_borde():
    cam, img = escena_con_tres_manchas()
    cajas = ordenar(detectar_cajas(img, cam, 220.0, 120.0))
    assert len(cajas) == 3 and sum(d.recortada for d in cajas) == 1
    e = caja_elegida(cajas)
    assert e is not None and not e.recortada
    assert max(c.area_px for c in cajas if not c.recortada) == e.area_px
    assert abs(e.centro[0] - 730.0) < 10 and abs(e.centro[1] - 30.0) < 10
    assert caja_elegida([c for c in cajas if c.recortada]) is None        # solo hay una cortada por el borde: ninguna sirve
    assert caja_elegida([]) is None
    cerca = caja_elegida(cajas, centro_nominal=(680.0, -150.0))           # con punto de recogida, la más cercana a él (como la celda)
    assert cerca is not None and abs(cerca.centro[1] + 150.0) < 20 and cerca.area_px < e.area_px


def test_en_la_imagen_solo_sale_la_elegida_y_en_la_mascara_las_demas_en_rojo_fino():
    cam, img = escena_con_tres_manchas()
    cajas = ordenar(detectar_cajas(img, cam, 220.0, 120.0))
    e = caja_elegida(cajas)
    dibujada = dibujar(img, [e], e)
    assert np.any(np.all(dibujada == (0, 255, 255), axis=2))              # amarillo: la elegida
    assert not np.any(np.all(dibujada == (0, 0, 255), axis=2))            # ni rojo (cortada) ni verde de otras cajas
    mascara = np.zeros(img.shape[:2], np.uint8)
    junto = lado_a_lado(img, mascara, cajas, e)
    derecha = junto[:, img.shape[1]:]
    assert np.any(np.all(derecha == (0, 220, 0), axis=2)) and rojo_fino(derecha)
    sin_elegida = lado_a_lado(img, mascara, cajas)[:, img.shape[1]:]      # sin elegida: todas en verde, como antes
    assert not rojo_fino(sin_elegida)


def test_el_texto_de_la_elegida_se_puede_poner_a_medida_para_enseñar_la_mediana():
    cam, img = escena_con_tres_manchas()
    e = caja_elegida(ordenar(detectar_cajas(img, cam, 220.0, 120.0)))
    igual = dibujar(img, [e], e)
    a_medida = dibujar(img, [e], e, textos_elegida=("999x999x999 giro 0", "1,1 mm"))
    assert not np.array_equal(igual, a_medida)
    assert np.array_equal(dibujar(img, [e], e, textos_elegida=None), igual)
