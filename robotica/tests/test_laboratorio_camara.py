"""La logica de la app de la camara para el laboratorio (calibracion.laboratorio), sin ventana: sesion, color en vivo, cuentagotas, error medido,
estado APROXIMADA/MEDIDA y "Guardar todo". La ventana (calibracion.app_camara) se prueba aparte, con pantalla."""
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from calibracion import laboratorio as lab
from calibracion.asistente import Asistente
from celda.config import cargar
from vision.camara import ModeloCamara
from vision.escena import CajaSintetica, escena

from test_asistente_calibracion import camara_de_la_celda, foto_del_tablero_en_la_cinta, fotos_tablero

RAIZ = Path(__file__).resolve().parents[1]
CONFIG_LAB = RAIZ / "celda" / "config_celda_lab.json"
CAJA = CajaSintetica(200.0, 140.0, 120.0, 20.0, (730.0, 30.0))


def escena_con_caja(caja=CAJA, **kw):
    return escena(camara_de_la_celda(), [caja], z_plano=220.0, **kw)


@pytest.fixture(scope="module")
def asistente_en_casa():
    a = Asistente()
    a.usar_campo_de_vision((1280, 960), 62.0)
    toques, valida = a.toques_en_casa(700.0, 0.0, 0.0)
    a.calcular_posicion(foto_del_tablero_en_la_cinta((700.0, 0.0), 0.0), 220.0, toques, valida, en_casa=True)
    return a


@pytest.fixture(scope="module")
def asistente_medido():
    a = Asistente()
    for f in fotos_tablero(12):
        a.guardar_foto(f)
    a.calcular_intrinsecos()
    toques, valida = a.toques_en_casa(700.0, 0.0, 0.0)          # las mismas esquinas, como si se hubieran tocado con el robot
    a.calcular_posicion(foto_del_tablero_en_la_cinta((700.0, 0.0), 0.0), 220.0, toques, valida, en_casa=False)
    return a


@pytest.fixture
def config_lab(tmp_path):
    """Una copia del JSON de la celda del laboratorio (el original no se toca)."""
    destino = tmp_path / "celda" / "config_celda_lab.json"
    destino.parent.mkdir()
    destino.write_text(CONFIG_LAB.read_text(encoding="utf-8"), encoding="utf-8")
    return destino


# ---------------------------------------------------------------- sesion
def test_la_sesion_se_guarda_y_se_recupera_y_no_guarda_nunca_la_direccion_del_movil(tmp_path):
    s = lab.Sesion()
    s.indice, s.tam, s.ultima_salida, s.cuadro_mm, s.z_superficie = 1, (1920, 1080), "celda/camara_lab.json", 24.5, 218.0
    s.largo_caja, s.ancho_caja, s.caja_x, s.caja_y = 200.0, 140.0, 730.0, 30.0
    s.poner_rango((5, 40, 50), (25, 200, 230))
    ruta = s.guardar(tmp_path / "sub" / "sesion.json")
    assert ruta.is_file() and not list(ruta.parent.glob("*.tmp"))
    assert "onrender" not in ruta.read_text(encoding="utf-8") and "url" not in json.loads(ruta.read_text(encoding="utf-8"))
    otra = lab.Sesion.cargar(ruta)
    assert otra == s and otra.tam == (1920, 1080) and otra.hsv_bajo == (5, 40, 50) and otra.color == "otro"


def test_una_sesion_rota_o_a_medias_no_impide_abrir_la_app(tmp_path):
    por_defecto = lab.Sesion()
    assert lab.Sesion.cargar(tmp_path / "no_existe.json") == por_defecto
    (tmp_path / "rota.json").write_text("{esto no es json", encoding="utf-8")
    assert lab.Sesion.cargar(tmp_path / "rota.json") == por_defecto
    (tmp_path / "lista.json").write_text("[1, 2, 3]", encoding="utf-8")
    assert lab.Sesion.cargar(tmp_path / "lista.json") == por_defecto
    # un valor suelto que no vale se queda en el de por defecto y los demas se conservan; lo desconocido se ignora
    (tmp_path / "mixta.json").write_text(json.dumps({"indice": 2, "tam": [10, 10], "cuadro_mm": -5, "color": "rojo", "hsv_bajo": [0, 0], "largo_caja": 0,
                                                      "z_superficie": "alta", "lo_que_sea": 7, "alto_caja": 135, "area_min_px": 800, "apertura_px": 999}),
                                         encoding="utf-8")
    s = lab.Sesion.cargar(tmp_path / "mixta.json")
    assert (s.indice, s.alto_caja, s.area_min_px, s.apertura_px) == (2, 135.0, 800.0, 51)
    assert (s.tam, s.cuadro_mm, s.color, s.hsv_bajo, s.largo_caja, s.z_superficie) == (por_defecto.tam, 25.0, "marron", (10, 65, 60), None, 220.0)


def test_el_color_marron_negro_y_a_mano_dan_los_parametros_de_la_deteccion():
    s = lab.Sesion()
    assert s.params_deteccion()["hsv_bajo"] == (10, 65, 60) and s.params_deteccion()["modo"] == "color"
    s.poner_color("negro")
    assert s.hsv_alto == (180, 255, 45) and s.color == "negro"
    s.poner_rango((0, 0, 0), (180, 255, 100))
    assert s.color == "otro"
    s.poner_rango((10, 65, 60), (30, 255, 255))                    # el rango de siempre vuelve a llamarse marron
    assert s.color == "marron"
    s.poner_color("otro")                                          # «otro» deja el rango como esta
    assert s.hsv_bajo == (10, 65, 60)
    with pytest.raises(ValueError, match="color desconocido"):
        s.poner_color("azul")
    s.area_min_px, s.lado_min_mm, s.apertura_px, s.cierre_px = 900.0, 30.0, 3, 21
    p = s.params_deteccion()
    assert (p["area_min_px"], p["lado_min_mm"], p["apertura_px"], p["cierre_px"]) == (900.0, 30.0, 3, 21)


# ---------------------------------------------------------------- deteccion en vivo y cuentagotas
def test_el_cuentagotas_da_el_rango_del_color_pinchado_y_con_el_la_caja_se_detecta():
    img = escena_con_caja()
    modelo = camara_de_la_celda()
    px = modelo.base_a_pixel(np.array([[730.0, 30.0, 340.0]]))[0]          # el centro de la tapa
    bajo, alto = lab.rango_hsv_desde_clic(img, px[0], px[1])
    tapa = np.uint8([[[70, 110, 150]]])                                    # el color de la tapa de la escena sintetica (BGR)
    import cv2
    h, s, v = cv2.cvtColor(tapa, cv2.COLOR_BGR2HSV)[0, 0]
    assert all(b <= c <= a for b, c, a in zip(bajo, (h, s, v), alto))
    assert bajo[0] >= 0 and alto[0] <= 180 and alto[1] <= 255 and alto[2] <= 255
    s2 = lab.Sesion()
    s2.poner_rango(bajo, alto)
    mascara, cajas = lab.deteccion_en_vivo(img, s2.params_deteccion(), modelo, 220.0, 120.0)
    assert len(cajas) == 1 and cajas[0].centro == pytest.approx((730.0, 30.0), abs=8.0)
    assert mascara.dtype == np.uint8 and int(mascara.sum()) > 0
    # un clic en el fondo gris pide un rango sin saturacion: ahi no hay caja
    fondo = lab.rango_hsv_desde_clic(img, 40, 40)
    assert fondo[1][1] < 100
    with pytest.raises(ValueError, match="fuera de la imagen"):
        lab.rango_hsv_desde_clic(img, -3, 10)
    with pytest.raises(ValueError, match="fuera de la imagen"):
        lab.rango_hsv_desde_clic(img, 10, img.shape[0])
    lab.rango_hsv_desde_clic(img, 0, 0)                                    # en la esquina tambien vale
    lab.rango_hsv_desde_clic(img, img.shape[1] - 1, img.shape[0] - 1)


def test_el_color_se_ve_al_instante_en_la_mascara_con_o_sin_calibracion():
    img = escena_con_caja()
    s = lab.Sesion()
    mascara, cajas = lab.deteccion_en_vivo(img, s.params_deteccion())      # sin calibrar: solo mascara
    assert cajas == [] and mascara.sum() > 0
    s.poner_color("negro")                                                 # una caja de carton no es negra: la mascara se queda casi vacia
    mascara_negra, cajas = lab.deteccion_en_vivo(img, s.params_deteccion(), camara_de_la_celda(), 220.0, 120.0)
    assert mascara_negra.sum() < 0.05 * mascara.sum() and cajas == []
    # el area minima y el lado minimo descartan lo pequeno
    s.poner_color("marron")
    s.area_min_px = 1e9
    assert lab.deteccion_en_vivo(img, s.params_deteccion(), camara_de_la_celda(), 220.0, 120.0)[1] == []
    s.area_min_px, s.lado_min_mm = 1500.0, 500.0
    assert lab.deteccion_en_vivo(img, s.params_deteccion(), camara_de_la_celda(), 220.0, 120.0)[1] == []
    s.lado_min_mm = 20.0
    assert len(lab.deteccion_en_vivo(img, s.params_deteccion(), camara_de_la_celda(), 220.0, 120.0)[1]) == 1


def test_la_limpieza_de_la_mascara_quita_el_ruido_pequeno():
    img = escena_con_caja()
    img[5:8, 5:8] = (70, 110, 150)                                         # una mota del color de la caja
    s = lab.Sesion()
    s.apertura_px = 1
    sucia, _ = lab.deteccion_en_vivo(img, s.params_deteccion())
    s.apertura_px = 9
    limpia, _ = lab.deteccion_en_vivo(img, s.params_deteccion())
    assert sucia[5:8, 5:8].any() and not limpia[5:8, 5:8].any()
    assert limpia.sum() > 0.9 * sucia.sum()                                # la caja se conserva


def test_imagen_y_mascara_lado_a_lado():
    img = escena_con_caja()
    mascara, cajas = lab.deteccion_en_vivo(img, lab.Sesion().params_deteccion(), camara_de_la_celda(), 220.0, 120.0)
    junto = lab.lado_a_lado(img, mascara, cajas)
    assert junto.shape == (img.shape[0], 2 * img.shape[1], 3) and junto.dtype == np.uint8
    assert np.array_equal(junto[:, :img.shape[1]], img)
    # del mismo alto aunque la mascara venga de otra resolucion
    assert lab.lado_a_lado(img, mascara[::2, ::2]).shape == junto.shape


# ---------------------------------------------------------------- lo que lee el programa y el error
def deteccion(centro=(730.0, 30.0), giro=20.0, largo=200.0, ancho=140.0, alto=120.0, recortada=False, pared=0.0, confianza=0.95):
    return SimpleNamespace(centro=centro, giro_deg=giro, largo=largo, ancho=ancho, alto=alto, recortada=recortada, pared_mm=pared, confianza=confianza)


def test_la_lectura_es_la_mediana_de_las_ultimas_diez_imagenes():
    m = lab.Medidor()
    assert m.lectura() is None
    rng = np.random.default_rng(1)
    for _ in range(25):                                                    # solo cuentan las ultimas 10
        m.anadir(deteccion(centro=(730.0 + rng.normal(0, 2), 30.0 + rng.normal(0, 2)), largo=200 + rng.normal(0, 3), ancho=140 + rng.normal(0, 3)))
    m.anadir(None)                                                         # una imagen sin caja no cuenta ni la borra
    lec = m.lectura()
    assert lec.n == 10 and (lec.x, lec.y) == pytest.approx((730.0, 30.0), abs=3.0) and lec.largo == pytest.approx(200.0, abs=4.0)
    m.anadir(deteccion(centro=(900.0, 30.0)))                              # un valor suelto atipico no mueve la mediana
    assert m.lectura().x == pytest.approx(lec.x, abs=3.0)
    m.reiniciar()
    assert m.lectura() is None


def test_el_giro_de_la_lectura_no_se_rompe_cerca_de_los_90_grados():
    m = lab.Medidor()
    for g in (89.0, -89.0, 88.0, -88.5, 89.5, -89.5):                      # el mismo giro visto a un lado y al otro del salto de -90 a 90
        m.anadir(deteccion(giro=g))
    assert abs(abs(m.lectura().giro) - 90.0) < 2.0
    m.reiniciar()
    for g in (19.0, 21.0, 20.0):
        m.anadir(deteccion(giro=g))
    assert m.lectura().giro == pytest.approx(20.0, abs=0.1)


def test_el_error_se_mide_contra_las_medidas_reales_y_es_bueno_por_debajo_de_10_mm():
    m = lab.Medidor()
    for _ in range(10):
        m.anadir(deteccion(centro=(735.0, 28.0), largo=204.0, ancho=137.0))
    lec = m.lectura()
    assert lab.errores(lec, lab.Real()) is None                            # sin medidas tecleadas
    assert lab.errores(None, lab.Real(200, 140)) is None                   # sin lectura
    e = lab.errores(lec, lab.Real(200.0, 140.0))
    assert (e.largo, e.ancho, e.centro) == (pytest.approx(4.0), pytest.approx(3.0), None) and e.ok and e.maximo == pytest.approx(4.0)
    # el orden en que se teclean no importa: el largo es el mayor
    assert lab.errores(lec, lab.Real(140.0, 200.0)).maximo == pytest.approx(4.0)
    # con el centro conocido
    e = lab.errores(lec, lab.Real(200.0, 140.0, (730.0, 30.0)))
    assert e.centro == pytest.approx(np.hypot(5.0, 2.0)) and e.ok
    e = lab.errores(lec, lab.Real(200.0, 140.0, (700.0, 30.0)))
    assert not e.ok and e.centro == pytest.approx(np.hypot(35.0, 2.0))
    # justo en el limite no es bueno (es menor que 10, no menor o igual)
    m2 = lab.Medidor()
    m2.anadir(deteccion(largo=210.0))
    assert not lab.errores(m2.lectura(), lab.Real(200.0, 140.0)).ok
    # con solo un lado
    assert lab.errores(lec, lab.Real(largo=200.0)).largo == pytest.approx(4.0)


def test_el_texto_de_la_lectura_avisa_del_borde_de_la_pared_y_del_error():
    m = lab.Medidor()
    assert "No veo ninguna caja" in lab.texto_lectura(None, None)[0]
    for _ in range(4):
        m.anadir(deteccion(recortada=True, pared=12.0))
    lec = m.lectura()
    texto = "\n".join(lab.texto_lectura(lec, None))
    assert "x = 730 mm" in texto and "Largo 200 mm" in texto and "mediana de 4 de 10" in texto
    assert "toca el borde" in texto and "pared" in texto and "Teclea el largo y el ancho reales" in texto
    bien = "\n".join(lab.texto_lectura(lec, lab.errores(lec, lab.Real(200.0, 140.0))))
    assert "BIEN" in bien and "toca el borde" in bien
    mal = "\n".join(lab.texto_lectura(lec, lab.errores(lec, lab.Real(250.0, 140.0))))
    assert "MAL" in mal and "ERROR:" in mal


# ---------------------------------------------------------------- estado de la calibracion
def test_estado_sin_calibrar_aproximada_y_medida(asistente_en_casa, asistente_medido):
    vacio = Asistente()
    e = lab.estado_calibracion(vacio)
    assert (e.etiqueta, e.nivel) == ("SIN CALIBRAR", "mal") and "intrínsecos" in e.detalle and "posición" in e.detalle
    vacio.usar_campo_de_vision((1280, 960), 62.0)
    assert "intrínsecos" not in lab.estado_calibracion(vacio).detalle and "posición" in lab.estado_calibracion(vacio).detalle
    e = lab.estado_calibracion(asistente_en_casa)                           # solo el campo de visión y el tablero puesto en casa
    assert (e.etiqueta, e.nivel) == ("APROXIMADA", "aviso")
    assert "campo de visión" in e.detalle and "en casa" in e.detalle and "Error " in e.detalle and "mm" in e.detalle
    e = lab.estado_calibracion(asistente_medido)                            # fotos del tablero y esquinas tocadas
    assert (e.etiqueta, e.nivel) == ("MEDIDA", "ok") and e.detalle.startswith("Error ") and "validación" in e.detalle
    # una calibracion medida pero con la posicion mal sale aproximada y dice que se repita
    mala = SimpleNamespace(modelo=SimpleNamespace(info={"criterio": "repetir", "rms_validacion_mm": 12.0}), K=1, intrinsecos_de_fotos=True,
                           posicion_en_casa=False, origen_intrinsecos="fotos")
    assert lab.estado_calibracion(mala).etiqueta == "APROXIMADA" and "repítela" in lab.estado_calibracion(mala).detalle


def test_la_calibracion_guardada_se_recupera_con_su_estado(tmp_path, asistente_en_casa, asistente_medido):
    for a, esperado in ((asistente_en_casa, "APROXIMADA"), (asistente_medido, "MEDIDA")):
        ruta = a.guardar(tmp_path / f"{esperado}.json")
        b = Asistente()
        modelo = b.usar_calibracion_de(ruta)
        assert modelo.tam == (1280, 960) and b.modelo is modelo and lab.estado_calibracion(b).etiqueta == esperado
        assert b.intrinsecos_de_fotos == a.intrinsecos_de_fotos and b.posicion_en_casa == a.posicion_en_casa
    with pytest.raises(ValueError):
        Asistente().usar_calibracion_de(tmp_path / "no_existe.json")


def test_siguiente_paso_guia_de_la_camara_a_guardar(asistente_en_casa):
    vacio = Asistente()
    paso = lambda a, n=0, imagen=True, lectura=None, guardado=False: lab.siguiente_paso(a, n, imagen, lectura, guardado)  # noqa: E731
    assert "Abre la cámara" in paso(vacio, imagen=False)
    assert "Pestaña 1" in paso(vacio)
    assert "Pestaña 2" in paso(vacio, n=3)
    vacio.usar_campo_de_vision((1280, 960), 62.0)
    assert "Pestaña 3" in paso(vacio)
    assert "Pestaña 4" in paso(asistente_en_casa)
    lec = lab.Lectura(10, 700, 0, 0, 200, 140, 120, 1.0, False, 0.0)
    assert "Guardar todo" in paso(asistente_en_casa, lectura=lec)
    assert "Guardado" in paso(asistente_en_casa, lectura=lec, guardado=True)


# ---------------------------------------------------------------- guardar todo
def test_guardar_todo_escribe_camara_lab_y_la_seccion_camara_y_deja_copia_de_lo_anterior(tmp_path, config_lab, asistente_medido):
    antes = json.loads(config_lab.read_text(encoding="utf-8"))
    camara = config_lab.parent / "camara_lab.json"
    camara.write_text('{"anterior": true}', encoding="utf-8")
    s = lab.Sesion()
    s.indice = 2
    s.poner_rango((5, 40, 50), (25, 200, 230))
    s.alto_caja, s.area_min_px, s.lado_min_mm, s.apertura_px, s.cierre_px = 135.0, 900.0, 30.0, 3, 21
    ahora = datetime(2026, 12, 15, 10, 30, 5)
    g = lab.guardar_todo(asistente_medido, s, (1280, 960), camara, config_lab, ahora)
    assert g.camara_json == camara and g.config == config_lab
    # copia de lo anterior, con el mismo contenido
    assert sorted(c.name for c in g.copias) == ["camara_lab.json.anterior-20261215-103005", "config_celda_lab.json.anterior-20261215-103005"]
    assert (config_lab.parent / "camara_lab.json.anterior-20261215-103005").read_text(encoding="utf-8") == '{"anterior": true}'
    assert json.loads((config_lab.parent / "config_celda_lab.json.anterior-20261215-103005").read_text(encoding="utf-8")) == antes
    # la calibracion
    m = ModeloCamara.cargar(camara)
    assert m.tam == (1280, 960) and m.info["posicion"] == "robot" and m.info["intrinsecos_de_fotos"] is True
    # la seccion camara
    despues = json.loads(config_lab.read_text(encoding="utf-8"))
    cam = despues["camara"]
    assert cam["calibracion"] == "camara_lab.json" and cam["modo"] == "color" and cam["alto_mm"] == 135.0
    assert cam["origen"] == {"tipo": "opencv", "indice": 2, "tam": [1280, 960]}
    assert cam["hsv_bajo"] == [5, 40, 50] and cam["hsv_alto"] == [25, 200, 230] and "color" not in cam
    assert cam["params"] == {"area_min_px": 900.0, "lado_min_mm": 30.0, "apertura_px": 3, "cierre_px": 21}
    assert cam["visor"] is True and cam["cajas"] == 1                       # lo que no es de la app se conserva
    assert "camara_lab.json escrita por calibracion.app_camara el 15-12-2026 10:30" in cam["_calibracion"] and "MEDIDA" in cam["_calibracion"]
    antes_sin_camara, despues_sin_camara = dict(antes), dict(despues)
    antes_sin_camara.pop("camara"), despues_sin_camara.pop("camara")
    assert despues_sin_camara == antes_sin_camara                           # nada mas del JSON cambia
    # y el JSON de la celda sigue cargando, con la calibracion resuelta junto a el
    cfg = cargar(config_lab)
    assert Path(cfg.camara["calibracion"]) == camara and ModeloCamara.cargar(cfg.camara["calibracion"]).tam == (1280, 960)
    assert cfg.camara["origen"]["indice"] == 2


def test_guardar_todo_con_color_conocido_escribe_su_nombre_y_sin_copias_si_no_habia_nada(tmp_path, config_lab, asistente_medido):
    s = lab.Sesion()                                                       # marron por defecto
    g = lab.guardar_todo(asistente_medido, s, (1280, 960), config_lab.parent / "camara_lab.json", config_lab)
    assert [c.name for c in g.copias if c.name.startswith("camara_lab")] == []           # camara_lab.json no existia
    assert len(g.copias) == 1 and g.copias[0].name.startswith("config_celda_lab.json.anterior-")
    cam = json.loads(config_lab.read_text(encoding="utf-8"))["camara"]
    assert cam["color"] == "marron" and "hsv_bajo" not in cam and "hsv_alto" not in cam
    s.poner_color("negro")
    lab.guardar_todo(asistente_medido, s, (1280, 960), config_lab.parent / "camara_lab.json", config_lab)
    cam = json.loads(config_lab.read_text(encoding="utf-8"))["camara"]
    assert cam["color"] == "negro" and "hsv_bajo" not in cam


def test_guardar_todo_avisa_si_la_superficie_o_el_punto_de_recogida_no_coinciden_con_el_json(tmp_path, config_lab, asistente_medido):
    camara = config_lab.parent / "camara_lab.json"
    s = lab.Sesion()                                                        # en casa, tablero en (700, 0) y superficie a 220: lo que lleva el JSON
    assert lab.guardar_todo(asistente_medido, s, (1280, 960), camara, config_lab).avisos == []
    # superficie distinta de celda.z_cinta
    cfg = json.loads(config_lab.read_text(encoding="utf-8"))
    cfg["celda"]["z_cinta"] = 250.0
    config_lab.write_text(json.dumps(cfg), encoding="utf-8")
    g = lab.guardar_todo(asistente_medido, s, (1280, 960), camara, config_lab)
    assert len(g.avisos) == 1 and "220 mm" in g.avisos[0] and "250 mm" in g.avisos[0] and "Parámetros → Recogida" in g.avisos[0]
    # el centro del tablero en casa no es el punto de recogida
    s.centro_x, s.centro_y = 650.0, 20.0
    g = lab.guardar_todo(asistente_medido, s, (1280, 960), camara, config_lab)
    assert any("centro del tablero" in a and "650" in a and "(700, 0)" in a for a in g.avisos)
    # con el robot no hay centro que comparar
    s.modo_posicion = "robot"
    assert not any("centro del tablero" in a for a in lab.guardar_todo(asistente_medido, s, (1280, 960), camara, config_lab).avisos)


def test_guardar_todo_avisa_de_la_calibracion_aproximada_y_de_la_sesion_por_url(tmp_path, config_lab, asistente_en_casa):
    g = lab.guardar_todo(asistente_en_casa, lab.Sesion(), (1280, 960), config_lab.parent / "camara_lab.json", config_lab, desde_url=True)
    assert any(a.startswith("Calibración APROXIMADA") for a in g.avisos)
    assert any("móvil" in a and "clave" in a for a in g.avisos)
    texto = config_lab.read_text(encoding="utf-8") + (config_lab.parent / "camara_lab.json").read_text(encoding="utf-8")
    assert "onrender.com/c/" not in texto and "http" not in texto.replace("https://www", "")


def test_guardar_todo_no_escribe_nada_si_algo_falla(tmp_path, config_lab, asistente_medido):
    camara = config_lab.parent / "camara_lab.json"
    original = config_lab.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="todavía no hay calibración"):
        lab.guardar_todo(Asistente(), lab.Sesion(), (1280, 960), camara, config_lab)
    with pytest.raises(ValueError, match="aún no da imagen"):
        lab.guardar_todo(asistente_medido, lab.Sesion(), None, camara, config_lab)
    with pytest.raises(ValueError, match=r"la calibración es de 1280x960 y la cámara da 1280x720"):
        lab.guardar_todo(asistente_medido, lab.Sesion(), (1280, 720), camara, config_lab)
    with pytest.raises(ValueError, match="no puedo leer"):
        lab.guardar_todo(asistente_medido, lab.Sesion(), (1280, 960), camara, tmp_path / "no_existe.json")
    config_lab.write_text("{roto", encoding="utf-8")
    with pytest.raises(ValueError, match="no es un JSON válido"):
        lab.guardar_todo(asistente_medido, lab.Sesion(), (1280, 960), camara, config_lab)
    assert config_lab.read_text(encoding="utf-8") == "{roto" and not camara.exists()
    assert not list(config_lab.parent.glob("*.anterior-*"))               # tampoco copias de nada
    config_lab.write_text(original, encoding="utf-8")


def test_el_json_de_la_celda_del_laboratorio_que_se_sube_a_git_no_lleva_claves_ni_direcciones():
    texto = CONFIG_LAB.read_text(encoding="utf-8")
    assert "onrender.com/c/" not in texto


def test_el_lanzador_app_camara_bat_es_ascii_con_saltos_de_linea_de_windows_y_cada_salto_tiene_su_etiqueta():
    """El doble clic de Windows: cmd lee el .bat con su página de códigos (nada de tildes) y, con saltos de línea Unix, puede no encontrar las etiquetas."""
    import re
    datos = (Path(__file__).resolve().parents[1] / "scripts" / "app_camara.bat").read_bytes()
    assert all(b < 128 for b in datos)
    assert datos.count(b"\r\n") == datos.count(b"\n") > 10
    texto = datos.decode("ascii")
    assert "-m calibracion.app_camara %*" in texto and 'pushd "%~dp0.."' in texto and "popd" in texto
    assert "py -3" in texto and "import cv2, numpy, tkinter" in texto and "python.exe" in texto
    etiquetas = {linea.strip()[1:].lower() for linea in texto.splitlines() if linea.startswith(":")}
    saltos = re.findall(r"(?:goto|call) :(\w+)", texto, re.IGNORECASE)
    assert saltos and all(s.lower() in etiquetas or s.lower() == "eof" for s in saltos)
