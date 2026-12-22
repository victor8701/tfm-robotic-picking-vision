"""Primera toma de contacto sin camara (22-dic-2026): la caja es la de percepcion.caja_fija del JSON, la posicion es recogidaX/recogidaY de la app
(modo Fija) y el alcance lo pone RAPID. La camara calibrada «en casa» llevo al robot a un punto totalmente distinto del de la caja."""
import json
from pathlib import Path

import pytest

from celda import avisos
from celda.config import cargar
from celda.percepcion import Caja, FuenteCamara, FuenteFija, crear_fuente

from test_celda_ciclo import AJUSTES_PRUEBA, PuenteFalso, _cfg, _ejecutar

RAIZ = Path(__file__).resolve().parents[1]
CAJA = {"largo": 375, "ancho": 240, "alto": 130, "giro_deg": 0}
# la caja a 858, 242 mm de la base (centro de la zona de recogida del trabajo de Robotica Industrial) y los limites de un robot que llega a 1100 mm
RECOGIDA_FIJA = "recogida:0:858.0:242.0:50.0:50.0:0.0:0.0:0.0:5.0"
MESA_LARGA = "-100.0:100.0:500.0:500.0:150.0:20.0:1500:1100"


def _json(tmp_path, percepcion_extra=None, **raiz):
    d = json.loads((RAIZ / "celda" / "config_celda_real_casa.json").read_text(encoding="utf-8"))
    d["percepcion"].update(percepcion_extra or {})
    d.update(raiz)
    ruta = tmp_path / "config.json"
    ruta.write_text(json.dumps(d), encoding="utf-8")
    return ruta


# ---------------------------------------------------------------- configuracion
def test_la_caja_fija_del_json_se_lee_con_el_giro_a_cero_por_defecto(tmp_path):
    cfg = cargar(_json(tmp_path, {"caja_fija": {"largo": 375, "ancho": 240, "alto": 130}}))
    assert cfg.caja_fija == (375.0, 240.0, 130.0, 0.0)
    assert cargar(_json(tmp_path, {"caja_fija": {**CAJA, "giro_deg": -45}})).caja_fija == (375.0, 240.0, 130.0, -45.0)


def test_sin_caja_fija_la_caja_la_mide_la_camara(tmp_path):
    assert cargar(_json(tmp_path)).caja_fija is None


@pytest.mark.parametrize("caja, texto", [
    ({"largo": 375, "ancho": 240}, "necesita largo, ancho y alto"),
    ({"largo": "mucho", "ancho": 240, "alto": 130}, "necesita largo, ancho y alto"),
    ({"largo": 375, "ancho": 0, "alto": 130}, "deben ser positivos"),
    ({**CAJA, "alto": -1}, "deben ser positivos"),
    ({**CAJA, "giro_deg": 90}, r"\[-90, 90\)"),
    ({**CAJA, "giro_deg": -91}, r"\[-90, 90\)"),
])
def test_una_caja_fija_incoherente_se_rechaza_al_cargar(tmp_path, caja, texto):
    with pytest.raises(ValueError, match=texto):
        cargar(_json(tmp_path, {"caja_fija": caja}))


def test_la_caja_fija_no_vale_en_simulacion(tmp_path):
    with pytest.raises(ValueError, match="solo vale en modo Real"):
        cargar(_json(tmp_path, {"caja_fija": CAJA}, modo_simulacion=True))


# ---------------------------------------------------------------- la fuente
def test_la_fuente_fija_da_siempre_la_misma_caja_sin_centro_y_sin_fin_conocido():
    f = FuenteFija(Caja(375.0, 240.0, 130.0, 0.0))
    avisadas = []
    for i in (0, 1, 7):
        assert f.leer(i) == f.medir(i, lambda *a: avisadas.append(a)) == Caja(375.0, 240.0, 130.0, 0.0, None)
    assert len(avisadas) == 3 and f.total() is None


def test_crear_fuente_en_real_da_la_fija_si_el_json_la_trae_y_no_abre_la_camara(tmp_path):
    cfg = cargar(_json(tmp_path, {"caja_fija": CAJA}))
    fuente = crear_fuente(cfg)                        # con la camara de ejemplo habria que abrir su carpeta de fotos
    assert isinstance(fuente, FuenteFija) and not isinstance(fuente, FuenteCamara)
    assert fuente.leer(0) == Caja(375.0, 240.0, 130.0, 0.0)


def test_sin_camara_el_arranque_lo_dice_con_el_aviso_destacado():
    lineas = avisos.lineas_calibracion(FuenteFija(Caja(375.0, 240.0, 130.0, 0.0)))
    assert lineas[0].startswith("!!! SIN CAMARA: la caja es la fija del JSON (375 x 240 x 130 mm, giro 0 grados)")
    assert "Recogida X, Y de la app" in lineas[1]
    assert all(linea.isascii() for linea in lineas)


# ---------------------------------------------------------------- un ciclo entero
def _ciclo(tmp_path, recogida=RECOGIDA_FIJA, mesa=MESA_LARGA, **rapid_kw):
    puente = PuenteFalso()
    cfg = _cfg(tmp_path, puente, modo_simulacion=False, n_cajas=1)
    recogidas: list = []
    mensajes, errores, excepcion = _ejecutar(cfg, puente, FuenteFija(Caja(375.0, 240.0, 130.0, 0.0)), 1, modo="real", n_lote=1,
                                             mesa=mesa, ajustes={**AJUSTES_PRUEBA, "recogida": recogida}, recogidas=recogidas, **rapid_kw)
    return mensajes, errores, excepcion, recogidas


def test_un_ciclo_sin_camara_agarra_donde_dice_la_app_aunque_este_lejos_de_800(tmp_path, capsys):
    mensajes, errores, excepcion, recogidas = _ciclo(tmp_path)
    assert excepcion is None and errores == []
    assert mensajes[-3:] == ["abrir", "fin_caja", "fin_programa"] and "cerrar" in mensajes
    x, y, _ = recogidas[0][0]                           # la brida, justo encima del TCP (la pinza mira hacia abajo)
    assert (x, y) == pytest.approx((858.0, 242.0), abs=3.0)
    salida = capsys.readouterr().out
    assert "SIN CAMARA: la caja es la fija del JSON (375 x 240 x 130 mm" in salida


def test_con_el_alcance_de_rapid_por_defecto_el_pc_se_niega_antes_de_mover(tmp_path):
    # 790 mm es el alcance del GoFa de 0,95 m: la recogida a 891 mm del eje se rechaza con el motivo (y sin mover nada)
    mensajes, errores, excepcion, _ = _ciclo(tmp_path, mesa="-100.0:100.0:500.0:500.0:150.0:20.0:1500:790")
    assert isinstance(excepcion, ValueError) and "alcance maximo 790" in str(excepcion)
    assert "adelante" not in mensajes


def test_si_rapid_tiene_la_posicion_en_camara_y_el_pc_no_tiene_camara_lo_dice(tmp_path):
    mensajes, errores, excepcion, _ = _ciclo(tmp_path, recogida="recogida:1:858.0:242.0:50.0:50.0:0.0:0.0:0.0:5.0")
    assert isinstance(excepcion, RuntimeError) and "caja_fija" in str(excepcion) and "Fija" in str(excepcion)
    assert "adelante" not in mensajes

