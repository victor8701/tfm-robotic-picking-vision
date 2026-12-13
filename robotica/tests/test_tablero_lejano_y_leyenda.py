"""Tablero lejos de la camara, leyenda de filas y columnas, ayuda y hojas A4/A3 a escala exacta (sin ventana)."""
import re

import cv2
import numpy as np
import pytest

from calibracion.asistente import (Asistente, diagrama_tablero, dibujar_leyenda, etiquetas_esquinas)
from calibracion.ayuda import TITULOS, texto_ayuda
from calibracion.camara import PAPELES_MM, guardar_hoja, hoja_tablero, imagen_tablero, medidas_hoja, papel_para
from calibracion.laboratorio import TOQUES_EJEMPLO_ANTIGUO, TOQUES_PLANTILLA, Sesion
from vision.tablero import Tablero, _orientar, calidad_tamano, tamano_cuadro_px

TABLERO = Tablero(9, 6, 25.0)


def escena_con_tablero(ancho_px: int, desenfoque: float = 1.0, tam=(1280, 720)) -> np.ndarray:
    """Una imagen de camara con el tablero ocupando `ancho_px` de ancho (cuadros de ancho_px / 10), sobre un fondo con ruido."""
    base = imagen_tablero(TABLERO, 300, 8.0)
    escala = ancho_px / (10 * round(25 * 300 / 25.4))
    chica = cv2.resize(base, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
    rng = np.random.default_rng(1)
    lienzo = np.clip(150 + rng.normal(0, 25, (tam[1], tam[0])), 0, 255).astype(np.uint8)
    h, w = chica.shape
    lienzo[200:200 + h, 500:500 + w] = chica
    lienzo = cv2.GaussianBlur(lienzo, (0, 0), desenfoque)
    lienzo = np.clip(lienzo + rng.normal(0, 6, lienzo.shape), 0, 255).astype(np.uint8)
    return cv2.cvtColor(lienzo, cv2.COLOR_GRAY2BGR)


# ---------------------------------------------------------------- el tablero lejos de la camara
@pytest.mark.parametrize("ancho_px", [360, 270, 200, 130, 100])
def test_la_deteccion_en_vivo_encuentra_el_tablero_aunque_este_lejos(ancho_px):
    """Antes la rapida se rendia por debajo de ~270 px de ancho (la imagen se reducía a la mitad) y decia «no veo el tablero» con la camara alta."""
    esq = Asistente(9, 6, 25.0).esquinas_rapidas(escena_con_tablero(ancho_px))
    assert esq is not None and esq.shape == (54, 2)
    assert abs(tamano_cuadro_px(esq, TABLERO) - ancho_px / 10.0) < 0.6


def test_la_deteccion_en_vivo_no_inventa_un_tablero_donde_no_lo_hay():
    a = Asistente(9, 6, 25.0)
    assert a.esquinas_rapidas(np.full((720, 1280, 3), 120, np.uint8)) is None
    ruido = np.random.default_rng(3).integers(0, 255, (720, 1280, 3), dtype=np.uint8)
    assert a.esquinas_rapidas(ruido) is None


def test_el_tamano_de_los_cuadros_se_clasifica_y_avisa_de_que_esta_lejos():
    assert calidad_tamano(36.0)[0] == "ok"
    assert calidad_tamano(15.0)[0] == "aviso"
    nivel, texto = calidad_tamano(9.0)
    assert nivel == "mal" and "demasiado lejos" in texto and "A3" in texto


# ---------------------------------------------------------------- leyenda: cual es la 0,0, las filas y las columnas
def test_las_cuatro_esquinas_de_las_puntas_llevan_su_columna_y_fila():
    etiquetas = dict(etiquetas_esquinas(TABLERO))
    assert etiquetas == {(0, 0): "0,0 ORIGEN", (8, 0): "8,0", (0, 5): "0,5", (8, 5): "8,5"}
    numeradas = dict(etiquetas_esquinas(TABLERO, numerar=True))
    assert numeradas[(0, 0)].endswith("[1]") and numeradas[(8, 0)].endswith("[2]") and numeradas[(0, 5)].endswith("[3]") and numeradas[(8, 5)].endswith("[v]")


def test_la_leyenda_se_dibuja_sobre_la_imagen_y_el_origen_es_arriba_a_la_izquierda():
    a = Asistente(9, 6, 25.0)
    imagen = escena_con_tablero(360)
    esq = a.esquinas_rapidas(imagen)
    limpia = imagen.copy()
    dibujar_leyenda(imagen, esq, TABLERO, numerar=True)
    assert not np.array_equal(imagen, limpia)
    e = esq.reshape(6, 9, 2)
    assert e[0, 0, 0] < e[0, 8, 0] and e[0, 0, 1] < e[5, 0, 1]          # columnas hacia la derecha, filas hacia abajo, origen arriba a la izquierda
    assert np.any(np.all(imagen == (0, 140, 255), axis=2)) and np.any(np.all(imagen == (255, 0, 200), axis=2))     # flechas de columnas y de filas


def test_el_diagrama_de_la_ayuda_se_dibuja_para_cualquier_tablero():
    for t in (Tablero(9, 6, 25.0), Tablero(7, 4, 35.0), Tablero(13, 8, 20.0)):
        img = diagrama_tablero(t)
        assert img.ndim == 3 and img.shape[2] == 3 and img.shape[0] >= 300 and img.min() == 0 and img.max() == 255


# ---------------------------------------------------------------- la ayuda de cada valor
def test_cada_pestana_tiene_su_ayuda_con_los_numeros_del_tablero_de_la_ventana():
    assert len(TITULOS) == 5
    for pestana in range(5):
        assert len(texto_ayuda(pestana, 9, 6, 25.0)) > 600
    tablero = texto_ayuda(0, 9, 6, 25.0)
    assert "ESQUINAS INTERIORES" in tablero and "10 cuadros de ancho, así que son 9" in tablero and "7 cuadros de alto, así que son 6" in tablero
    posicion = texto_ayuda(2, 9, 6, 25.0)
    for frase in ("(0,0) es el ORIGEN", "de 0 a 8", "de 0 a 5", "«8,0»", "«0,5»", "«8,5»", "0,0:612.5,-103.2", "ALTURA z", "VALIDACIÓN", "[1]", "[v]"):
        assert frase in posicion, frase
    otro = texto_ayuda(2, 7, 4, 35.0)                                    # con otro tablero, los ejemplos cambian
    assert "de 0 a 6" in otro and "de 0 a 3" in otro and "«6,3»" in otro
    with pytest.raises(ValueError):
        texto_ayuda(9)


# ---------------------------------------------------------------- casillas de esquinas sin numeros inventados
def test_las_esquinas_vienen_vacias_y_la_sesion_antigua_con_numeros_de_ejemplo_se_limpia(tmp_path):
    from calibracion.app_camara import parsear_toques
    assert Sesion().toques == TOQUES_PLANTILLA
    with pytest.raises(ValueError, match="línea 3"):                       # dejarlas sin rellenar da un aviso, no un calculo con datos falsos
        parsear_toques(TOQUES_PLANTILLA)
    ruta = tmp_path / "sesion.json"
    ruta.write_text('{"toques": ' + __import__("json").dumps(TOQUES_EJEMPLO_ANTIGUO) + '}', encoding="utf-8")
    assert Sesion.cargar(ruta).toques == TOQUES_PLANTILLA
    ruta.write_text('{"toques": "0,0:612.5,-103.2"}', encoding="utf-8")       # lo que escribio el usuario se respeta
    assert Sesion.cargar(ruta).toques == "0,0:612.5,-103.2"


# ---------------------------------------------------------------- hojas A4 y A3 a escala exacta
def test_el_tablero_de_25_mm_cabe_en_un_a4_y_el_de_35_en_un_a3():
    assert papel_para(Tablero(9, 6, 25.0)) == "A4"
    assert papel_para(Tablero(9, 6, 35.0)) == "A3"
    assert papel_para(Tablero(9, 6, 50.0)) is None
    ancho, alto = medidas_hoja(Tablero(9, 6, 25.0))
    assert (ancho, alto) == (266.0, 203.0)


@pytest.mark.parametrize("cuadro, papel", [(25.0, "A4"), (35.0, "A3")])
def test_la_hoja_tiene_las_medidas_exactas_del_papel_y_cuadros_de_su_tamano(cuadro, papel):
    t = Tablero(9, 6, cuadro)
    hoja = hoja_tablero(t)
    W, H = (round(m * 300 / 25.4) for m in PAPELES_MM[papel])
    assert hoja.shape == (H, W)
    esq = Asistente(9, 6, cuadro).esquinas_rapidas(cv2.cvtColor(cv2.resize(hoja, None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA), cv2.COLOR_GRAY2BGR))
    assert esq is not None
    lado_mm = tamano_cuadro_px(esq, t) / 0.4 / 300 * 25.4
    assert lado_mm == pytest.approx(cuadro, rel=0.01)


def test_el_pdf_trae_la_pagina_a_tamano_real_y_el_png_sus_puntos_por_pulgada(tmp_path):
    t = Tablero(9, 6, 25.0)
    assert guardar_hoja(t, tmp_path / "t.pdf") == "A4"
    pdf = (tmp_path / "t.pdf").read_bytes()
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    caja = [float(v) for v in re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", pdf).groups()]
    assert caja == pytest.approx([297.0 * 72 / 25.4, 210.0 * 72 / 25.4], abs=0.01)
    assert b"/FlateDecode" in pdf and b"/DeviceGray" in pdf
    guardar_hoja(t, tmp_path / "t.png")
    png = cv2.imread(str(tmp_path / "t.png"), cv2.IMREAD_GRAYSCALE)
    assert png.shape == (2480, 3508)
    with pytest.raises(ValueError, match="no cabe"):
        guardar_hoja(Tablero(9, 6, 60.0), tmp_path / "grande.pdf")


# ---------------------------------------------------------------- la esquina (0,0) no salta al girar el tablero
def _giro_de_la_esquina_0(giro_deg: float) -> float:
    """Ángulo (°) de la esquina 0 respecto al centro del tablero, más el giro que se le ha dado a la imagen: si la (0,0) es siempre la misma
    esquina física, esto es constante."""
    imagen = escena_con_tablero(300)
    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
    h, w = gris.shape
    M = cv2.getRotationMatrix2D((650.0, 330.0), giro_deg, 1.0)
    girada = cv2.warpAffine(gris, M, (w, h), borderValue=int(np.median(gris)))
    e = Asistente(9, 6, 25.0).esquinas_rapidas(cv2.cvtColor(girada, cv2.COLOR_GRAY2BGR))
    assert e is not None, f"no detecta el tablero girado {giro_deg}°"
    v = e[0] - e.mean(axis=0)
    return (float(np.degrees(np.arctan2(v[1], v[0]))) + giro_deg + 180.0) % 360.0 - 180.0


def test_la_esquina_0_0_es_siempre_la_misma_esquina_fisica_se_gire_como_se_gire_el_tablero():
    """Antes se decidía por el ángulo en la imagen y saltaba de una esquina a la contraria cerca de 90° y de 180°: las esquinas tocadas con el robot
    dejaban de ser las que se calculaban."""
    angulos = list(range(-180, 181, 30)) + [-92, -88, 88, 90, 92, 178, 182]
    valores = np.array([_giro_de_la_esquina_0(a) for a in angulos])
    desvio = (valores - valores[0] + 180.0) % 360.0 - 180.0
    assert float(np.max(np.abs(desvio))) < 2.0, dict(zip(angulos, valores.round(1)))


def test_sin_dibujo_que_distinga_el_origen_vale_la_regla_antigua_y_no_falla():
    t = Tablero(8, 6, 25.0)                                          # las dos cuentas pares: el dibujo es igual al girarlo 180°
    e = np.array([[100.0 + 20 * c, 100.0 + 20 * f] for f in range(6) for c in range(8)])
    gris = np.full((400, 400), 128, np.uint8)
    assert np.array_equal(_orientar(e, t, gris), e) and np.array_equal(_orientar(e[::-1].copy(), t, gris), e)
    t = Tablero(9, 6, 25.0)                                          # sin contraste (todo gris): tampoco hay dibujo que mirar
    e = np.array([[100.0 + 20 * c, 100.0 + 20 * f] for f in range(6) for c in range(9)])
    assert np.array_equal(_orientar(e, t, gris), e) and np.array_equal(_orientar(e, t, None), e)
