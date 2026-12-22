"""Una calibracion de la camara con buen error de reproyeccion puede ser absurda: el 21-dic-2026 salio focal 9102 px, k2 = -765 y la camara a 5,7 m
(con 0,24 px) y la camara puso la caja a 640 mm de donde estaba. El PC y un comando lo dicen antes de mover nada."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from celda import avisos, comprobar_camara
from celda.percepcion import FuenteCamara
from nucleo.geometria import Pose
from vision.camara import ModeloCamara
from vision.escena import camara_cenital

RAIZ = Path(__file__).resolve().parents[1]


def normal(**info) -> ModeloCamara:
    """Una webcam de 1280 x 720, a 800 mm sobre la cinta (z = 0), como las que de verdad se calibran."""
    cam = camara_cenital(tam=(1280, 720), altura_mm=800.0, centro_xy=(858.0, 242.0), fov_horizontal_deg=62.0)
    return ModeloCamara(cam.K, np.array([-0.08, 0.02, 0.0, 0.0, 0.0]), cam.T_base_cam, cam.tam, {"z_plano_mm": 0.0, **info})


def del_21_de_diciembre() -> ModeloCamara:
    """Los numeros de camara_lab.json guardado en el laboratorio el 21-dic-2026 a las 17:19."""
    K = np.array([[9102.20573382534, 0.0, 653.8312275035629], [0.0, 9126.228772353954, 357.3564859675334], [0.0, 0.0, 1.0]])
    pose = Pose.crear(t=[990.3190250185226, -19.516037009430278, 6461.476060532123],
                      q=[0.03733305380462547, 0.6857989851747335, -0.7260612438816181, -0.03348231115087754])
    return ModeloCamara(K, np.array([6.753579742638085, -764.7961404426636, 0.0, 0.0, 0.0]), pose, (1280, 720),
                        {"origen": "calibracion.camara", "z_plano_mm": 715.0, "rms_px": 0.2369, "rms_validacion_mm": 0.1267, "posicion": "casa",
                         "intrinsecos": "fotos", "intrinsecos_de_fotos": True, "fecha": "2026-12-21T17:19:36"})


# ---------------------------------------------------------------- el modelo
def test_una_calibracion_normal_no_da_dudas():
    assert normal().dudas() == []
    assert normal().altura_sobre_el_plano() == pytest.approx(800.0)


def test_la_calibracion_del_21_de_diciembre_da_las_dudas_que_nadie_vio():
    dudas = del_21_de_diciembre().dudas()
    assert len(dudas) == 3
    assert "la focal (9102 px) no es creible para una imagen de 1280 px de ancho" in dudas[0] and "640 y 1920 px" in dudas[0]
    assert "la distorsion (k1 = 6.75, k2 = -764.80) es absurda" in dudas[1]
    assert "la camara queda a 5746 mm del plano de la cinta" in dudas[2]
    assert all(d.isascii() for d in dudas)


@pytest.mark.parametrize("cambio, texto", [
    (dict(K=[[900.0, 0, 640], [0, 500.0, 360], [0, 0, 1]]), "fx (900 px) y fy (500 px)"),
    (dict(K=[[900.0, 0, 100], [0, 900.0, 360], [0, 0, 1]]), "el centro optico (100, 360)"),
    (dict(dist=[0.1, 0.0, 0.5, 0.0, 0.0]), "distorsion tangencial"),
    (dict(dist=[0.0, 9.0, 0.0, 0.0, 0.0]), "k2 = 9.00"),
    (dict(K=[[200.0, 0, 640], [0, 200.0, 360], [0, 0, 1]]), "la focal (200 px)"),
])
def test_cada_regla_salta_sola(cambio, texto):
    base = normal()
    m = ModeloCamara(np.array(cambio.get("K", base.K), dtype=float), np.array(cambio.get("dist", base.dist), dtype=float), base.T_base_cam, base.tam, base.info)
    assert any(texto in d for d in m.dudas()), m.dudas()


def test_la_altura_solo_se_juzga_si_se_sabe_el_plano():
    base = normal()
    sin_plano = ModeloCamara(base.K, base.dist, base.T_base_cam, base.tam, {})
    assert sin_plano.altura_sobre_el_plano() is None and sin_plano.dudas() == []
    pegada = ModeloCamara(base.K, base.dist, base.T_base_cam, base.tam, {"z_plano_mm": 790.0})        # a 10 mm del plano
    assert any("10 mm del plano" in d for d in pegada.dudas())


# ---------------------------------------------------------------- el PC
def test_el_pc_se_niega_a_arrancar_con_una_calibracion_absurda_y_dice_que_hacer(tmp_path):
    ruta = tmp_path / "camara.json"
    del_21_de_diciembre().guardar(ruta)
    cfg = SimpleNamespace(camara={"calibracion": str(ruta), "alto_mm": 130.0}, z_cinta=100.0, centro_recogida=(950.0, 300.0), t_max_camara=5.0)
    with pytest.raises(ValueError) as e:
        FuenteCamara.desde_config(cfg, proveedor=object())
    texto = str(e.value)
    assert "no es creible" in texto and "la focal (9102 px)" in texto and "python -m calibracion.app_camara" in texto
    assert "python -m celda.comprobar_camara" in texto and "permitir_calibracion_rara" in texto
    # si alguien lo quiere a proposito, lo dice
    cfg.camara["permitir_calibracion_rara"] = True
    assert FuenteCamara.desde_config(cfg, proveedor=object()).modelo is not None


def test_el_pc_arranca_con_una_calibracion_normal(tmp_path):
    ruta = tmp_path / "camara.json"
    normal().guardar(ruta)
    cfg = SimpleNamespace(camara={"calibracion": str(ruta), "alto_mm": 130.0}, z_cinta=0.0, centro_recogida=(858.0, 242.0), t_max_camara=5.0)
    assert FuenteCamara.desde_config(cfg, proveedor=object()).modelo.dudas() == []


def test_las_lineas_de_arranque_destacan_la_calibracion_sospechosa_antes_que_nada():
    lineas = avisos.lineas_calibracion(SimpleNamespace(modelo=del_21_de_diciembre()))
    assert lineas[0].startswith("!!! CALIBRACION SOSPECHOSA: la focal (9102 px)") and lineas[0].endswith("!!!")
    assert "calibra otra vez con el tablero tocando las esquinas" in lineas[1]
    assert "APROXIMADA" in lineas[2]                                              # y despues, lo de siempre (estaba «en casa»)
    assert all(l.isascii() for l in lineas)
    normales = avisos.lineas_calibracion(SimpleNamespace(modelo=normal(origen="calibracion.camara", posicion="robot")))
    assert not any("SOSPECHOSA" in l for l in normales) and normales[0].startswith("CALIBRACION DE LA CAMARA: MEDIDA")


# ---------------------------------------------------------------- el comando
def _config(tmp_path, modelo: ModeloCamara, tam=(1280, 720)) -> Path:
    d = json.loads((RAIZ / "celda" / "config_celda_real_casa.json").read_text(encoding="utf-8"))
    modelo.guardar(tmp_path / "camara.json")
    d["camara"] = {"calibracion": "camara.json", "origen": {"tipo": "opencv", "indice": 1, "tam": list(tam)}, "alto_mm": 130.0}
    ruta = tmp_path / "config.json"
    ruta.write_text(json.dumps(d), encoding="utf-8")
    return ruta


def test_el_comando_dice_no_creible_con_la_calibracion_del_21_de_diciembre(tmp_path, capsys):
    ruta = _config(tmp_path, del_21_de_diciembre())
    assert comprobar_camara.main(["x", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "Focal fx 9102 px" in salida and "k2 -764.796" in salida and "Camara a 5746 mm del plano de la cinta (z = 715 mm)" in salida
    assert "RESULTADO: NO CREIBLE" in salida and "!!! CALIBRACION SOSPECHOSA" in salida and salida.isascii()


def test_el_comando_distingue_medida_de_aproximada(tmp_path, capsys):
    medida = _config(tmp_path, normal(origen="calibracion.camara", posicion="robot", rms_px=0.3, rms_validacion_mm=1.2, fecha="2026-12-22T18:00:00"))
    assert comprobar_camara.main(["x", str(medida)]) == 0
    assert "RESULTADO: creible y MEDIDA" in capsys.readouterr().out
    (tmp_path / "otra").mkdir()
    en_casa = _config(tmp_path / "otra", normal(origen="calibracion.camara", posicion="casa"))
    assert comprobar_camara.main(["x", str(en_casa)]) == 2
    assert "RESULTADO: creible pero APROXIMADA" in capsys.readouterr().out


def test_el_comando_avisa_si_la_resolucion_no_es_la_del_json_y_si_no_puede_leer(tmp_path, capsys):
    ruta = _config(tmp_path, normal(origen="calibracion.camara", posicion="robot"), tam=(1920, 1080))
    comprobar_camara.main(["x", str(ruta)])
    assert "Imagen calibrada 1280x720 y configurada en el JSON 1920x1080: NO COINCIDEN" in capsys.readouterr().out
    assert comprobar_camara.main(["x", str(tmp_path / "no_existe.json")]) == 1
    assert "No puedo leer la configuracion" in capsys.readouterr().out
    assert comprobar_camara.main(["x"]) == 1
