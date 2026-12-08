"""Medida estable de la caja que ha llegado (celda.medida y FuenteCamara.medir)."""
import numpy as np
import pytest

from celda.medida import FIJADA, MIDIENDO, NADA, VIENDO, Medidor, Parametros, mediana
from celda.percepcion import Caja, FuenteCamara
from vision.escena import CajaSintetica, camara_cenital, escena
from vision.proveedores import Fotograma
from vision.visor import CIAN, NARANJA, Visor


def _c(x=700.0, y=0.0, largo=300.0, ancho=200.0, giro=20.0):
    return Caja(largo, ancho, 120.0, giro, (x, y))


def test_ve_guarda_y_fija_cuando_la_caja_esta_quieta():
    m = Medidor(Parametros(ventana_s=1.0, muestras=5))
    assert m.anadir(None, 0.0) == NADA
    assert m.anadir(_c(), 0.1) == VIENDO
    estados = [m.anadir(_c(x=700.0 + d), 0.1 + 0.25 * k) for k, d in enumerate((1.0, -2.0, 2.0, 0.5, -1.0), start=1)]
    assert estados == [MIDIENDO, MIDIENDO, MIDIENDO, FIJADA, FIJADA][:len(estados)] or estados[-1] == FIJADA
    assert m.caja().centro == pytest.approx((700.25, 0.0), abs=1.0)


def test_si_se_mueve_empieza_otra_vez():
    m = Medidor()
    for k in range(4):
        m.anadir(_c(), 0.1 * k)
    assert m.estado == MIDIENDO and m.n == 4
    assert m.anadir(_c(x=760.0), 0.5) == VIENDO and m.n == 1


def test_una_imagen_mala_suelta_no_borra_lo_guardado_y_tres_si():
    m = Medidor()
    m.anadir(_c(), 0.0)
    m.anadir(_c(), 0.1)
    assert m.anadir(None, 0.2) == MIDIENDO and m.n == 2
    m.anadir(None, 0.3)
    assert m.anadir(None, 0.4) == NADA and m.n == 0


@pytest.mark.parametrize("giros, esperado", [((88.0, -89.0, 89.0), 89.0), ((-1.0, 1.0, 0.0), 0.0)])
def test_el_giro_se_promedia_sabiendo_que_cada_180_grados_es_el_mismo(giros, esperado):
    assert mediana([_c(giro=g) for g in giros]).giro_deg == pytest.approx(esperado)


def test_una_caja_casi_cuadrada_se_ve_igual_cada_90_grados():
    giros = (44.0, -45.0, 45.0 - 90.0 + 1.0)
    c = mediana([_c(largo=200.0, ancho=196.0, giro=g) for g in giros])
    assert c.giro_deg == pytest.approx(45.0, abs=1.5) or c.giro_deg == pytest.approx(-45.0, abs=1.5)


class _Video:
    """Una camara que da imagenes de una caja: primero moviendose y luego quieta."""

    def __init__(self, modelo, centros):
        self.modelo, self.centros, self.n, self.intervalo_s = modelo, list(centros), 0, 1.0
        self.intervalos = []

    def siguiente(self):
        centro = self.centros[min(self.n, len(self.centros) - 1)]
        self.n += 1
        self.intervalos.append(self.intervalo_s)
        return Fotograma(escena(self.modelo, [CajaSintetica(200.0, 140.0, 100.0, 25.0, centro)], z_plano=220.0), None, "x")


def test_la_camara_mide_la_caja_cuando_se_para_y_avisa_de_cada_paso():
    modelo = camara_cenital(tam=(960, 720), altura_mm=650.0, centro_xy=(700.0, 0.0), z_plano=220.0)
    video = _Video(modelo, [(560.0, 0.0), (620.0, 0.0), (680.0, 0.0), (700.0, 20.0)])
    fuente = FuenteCamara(video, modelo, 220.0, alto_mm=100.0, params={"modo": "color"}, pausa_s=0.05)
    fuente.medida = Parametros(ventana_s=0.3, muestras=4)
    pasos, vistas = [], []

    def avisar(estado, n, caja):
        pasos.append(estado)
        vistas.append(Visor(fuente, mostrar=False)._componer_previa(fuente.vista_previa()))

    caja = fuente.medir(0, avisar)
    assert caja.centro == pytest.approx((700.0, 20.0), abs=5) and caja.largo == pytest.approx(200.0, abs=6)
    assert pasos[0] == VIENDO and MIDIENDO in pasos and pasos[-1] == FIJADA
    assert set(video.intervalos) == {0.0} and video.intervalo_s == 1.0       # midiendo, fotos seguidas; luego como antes
    colores = {tuple(int(v) for v in p) for img in vistas for p in np.unique(img[40:].reshape(-1, 3), axis=0)}
    assert NARANJA in colores and CIAN in colores                            # viendo en un color y guardando en otro


def test_con_medida_estricta_si_la_caja_no_se_para_se_para():
    modelo = camara_cenital(tam=(960, 720), altura_mm=650.0, centro_xy=(700.0, 0.0), z_plano=220.0)
    video = _Video(modelo, [(560.0 + 25.0 * k, 0.0) for k in range(12)] * 1)
    video.centros = [(560.0 + 25.0 * (k % 10), 0.0) for k in range(500)]
    fuente = FuenteCamara(video, modelo, 220.0, alto_mm=100.0, params={"modo": "color"}, tiempo_max_s=0.8, pausa_s=0.02)
    fuente.medida = Parametros(estricta=True)
    with pytest.raises(RuntimeError, match="medida inestable"):
        fuente.medir(0)


def test_dice_en_que_se_movio_la_caja_cuando_tira_lo_guardado():
    m = Medidor(Parametros(quieto_mm=15.0, quieto_grados=6.0))
    for k in range(3):
        m.anadir(_c(), 0.1 * k)
    m.anadir(_c(x=730.0), 0.4)
    assert "centro se movio 30 mm (limite 15)" in m.ultimo_motivo and m.n == 1
    m.anadir(_c(x=730.0, largo=360.0), 0.5)
    assert "tamano cambio 60 mm" in m.ultimo_motivo
    m.anadir(_c(x=730.0, largo=360.0, giro=40.0), 0.6)
    assert "giro cambio 20 grados (limite 6)" in m.ultimo_motivo
    assert m.imagenes == 6


def test_con_el_movil_solo_la_primera_imagen_espera_dos_fotos_nuevas_y_luego_se_restaura():
    modelo = camara_cenital(tam=(960, 720), altura_mm=650.0, centro_xy=(700.0, 0.0), z_plano=220.0)
    video = _Video(modelo, [(700.0, 0.0)])
    video.nuevas = 2
    pedidas = []
    siguiente = video.siguiente
    video.siguiente = lambda: (pedidas.append(video.nuevas), siguiente())[1]
    fuente = FuenteCamara(video, modelo, 220.0, alto_mm=100.0, params={"modo": "color"}, pausa_s=0.01)
    fuente.medida = Parametros(ventana_s=0.0, muestras=4)
    fuente.medir(0)
    assert pedidas == [2, 1, 1, 1] and video.nuevas == 2        # la primera, completa; las demas, la siguiente que llegue


def test_si_no_se_estabiliza_el_error_dice_cuantas_imagenes_llegaron_y_que_cambio():
    modelo = camara_cenital(tam=(960, 720), altura_mm=650.0, centro_xy=(700.0, 0.0), z_plano=220.0)
    video = _Video(modelo, [])
    video.centros = [(560.0 + 40.0 * (k % 4), 0.0) for k in range(500)]
    fuente = FuenteCamara(video, modelo, 220.0, alto_mm=100.0, params={"modo": "color"}, tiempo_max_s=0.6, pausa_s=0.01)
    fuente.medida = Parametros(estricta=True)          # sin estricta no para: usa lo que hay (ver mas abajo)
    with pytest.raises(RuntimeError, match=r"medida inestable.*llegaron \d+ imagenes.*centro se movio"):
        fuente.medir(0)


def test_ver_camara_medir_cuenta_cada_imagen_y_da_la_medida(capsys):
    from vision.ver_camara import main
    from vision.proveedores import Fotograma

    class Quieta:
        def siguiente(self):
            return Fotograma(escena(camara_cenital(tam=(960, 720), altura_mm=600.0), [CajaSintetica(200.0, 140.0, 100.0, 10.0, (0.0, 0.0))]),
                             None, "x")

    assert main(["--medir", "--alto", "100", "--sin-ventana", "--segundos", "0"], proveedor=Quieta()) == 0
    salida = capsys.readouterr().out
    import re
    assert "medidas guardadas: 1" in salida
    assert re.search(r"MEDIDA FIJADA en [\d.]+ s: 20[0-2] x 14[0-2] x 100 mm", salida), salida


def test_por_defecto_si_no_se_para_usa_la_mediana_de_lo_que_hay_y_avisa(capsys):
    modelo = camara_cenital(tam=(960, 720), altura_mm=650.0, centro_xy=(700.0, 0.0), z_plano=220.0)
    video = _Video(modelo, [])
    video.centros = [(640.0 + 60.0 * (k % 2), 0.0) for k in range(500)]       # salta entre dos sitios: nunca esta quieta
    fuente = FuenteCamara(video, modelo, 220.0, alto_mm=100.0, params={"modo": "color"}, tiempo_max_s=0.6, pausa_s=0.01)
    pasos = []
    caja = fuente.medir(0, lambda estado, n, c: pasos.append(estado))
    assert caja is not None and caja.largo == pytest.approx(200.0, abs=8)
    assert pasos[-1] == 3 and "medida sin estabilizar" in capsys.readouterr().out
    assert fuente.vista_previa().estado == 3            # y el visor lo ensena como fijada


def test_si_nunca_ve_la_caja_sigue_parando_aunque_no_sea_estricta():
    modelo = camara_cenital(tam=(960, 720), altura_mm=650.0, centro_xy=(700.0, 0.0), z_plano=220.0)
    video = _Video(modelo, [])
    video.siguiente = lambda: Fotograma(escena(modelo, [], z_plano=220.0), None, "x")
    fuente = FuenteCamara(video, modelo, 220.0, alto_mm=100.0, params={"modo": "color"}, tiempo_max_s=0.4, pausa_s=0.01)
    with pytest.raises(RuntimeError, match="no ve ninguna caja entera"):
        fuente.medir(0)


def test_mientras_se_mide_el_visor_no_pide_imagenes_y_las_gasta_la_medida():
    import threading
    import time
    modelo = camara_cenital(tam=(960, 720), altura_mm=650.0, centro_xy=(700.0, 0.0), z_plano=220.0)
    video = _Video(modelo, [(700.0, 0.0)])
    pedidas = []
    siguiente = video.siguiente

    def lenta():
        pedidas.append(threading.current_thread().name)
        time.sleep(0.05)
        return siguiente()

    video.siguiente = lenta
    fuente = FuenteCamara(video, modelo, 220.0, alto_mm=100.0, params={"modo": "color"}, pausa_s=0.01)
    fuente.medida = Parametros(ventana_s=0.0, muestras=6)
    parar = threading.Event()
    visor = threading.Thread(target=lambda: [fuente.vista_previa() or time.sleep(0.005) for _ in iter(parar.is_set, True)], name="visor")
    visor.start()
    time.sleep(0.2)
    pedidas.clear()
    try:
        fuente.medir(0)
    finally:
        parar.set()
        visor.join(3.0)
    assert pedidas.count("visor") <= 1, pedidas           # como mucho la que ya estaba en marcha al empezar
