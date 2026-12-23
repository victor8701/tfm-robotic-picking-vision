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
    # y dice a donde va a ir ANTES de mover nada (el 21-dic la camara la mando a (367, 40) y solo lo decia un aviso suelto)
    assert "caja 1 de 1 (375 x 240 x 130 mm, giro 0 grados, recoge en (858, 242), a 891 mm de la base, la coge a 65 mm de su base) -> mesa (" in salida


def test_con_el_alcance_de_rapid_por_defecto_el_pc_se_niega_antes_de_mover(tmp_path):
    # 790 mm es el alcance del GoFa de 0,95 m: la recogida a 891 mm del eje se rechaza con el motivo (y sin mover nada)
    mensajes, errores, excepcion, _ = _ciclo(tmp_path, mesa="-100.0:100.0:500.0:500.0:150.0:20.0:1500:790")
    assert isinstance(excepcion, ValueError) and "alcance maximo 790" in str(excepcion)
    assert "adelante" not in mensajes


def test_si_rapid_tiene_la_posicion_en_camara_y_el_pc_no_tiene_camara_lo_dice(tmp_path):
    mensajes, errores, excepcion, _ = _ciclo(tmp_path, recogida="recogida:1:858.0:242.0:50.0:50.0:0.0:0.0:0.0:5.0")
    assert isinstance(excepcion, RuntimeError) and "caja_fija" in str(excepcion) and "Fija" in str(excepcion)
    assert "adelante" not in mensajes


# ---------------------------------------------------------------- los ficheros del primer contacto
def _csv_primer_contacto() -> dict:
    filas = (RAIZ / "flexpendant" / "CajaPinza" / "datos" / "parametros" / "primer_contacto_posiciones_fijas.csv").read_text(encoding="utf-8").splitlines()
    return {f.split(";")[0]: float(f.split(";")[1]) for f in filas if f and not f.startswith("#") and not f.startswith("parametro;")}


def test_el_json_sin_camara_y_el_csv_de_parametros_dicen_lo_mismo():
    cfg = cargar(RAIZ / "celda" / "config_celda_lab_fija.json")
    csv = _csv_primer_contacto()
    assert cfg.modo_simulacion is False and cfg.camara is None
    assert cfg.caja_fija == (375.0, 240.0, 130.0, 0.0)               # la caja de referencia que la app dejo el 21-dic: 375 x 240 x 130
    assert cfg.centro_recogida == (csv["recogidaX"], csv["recogidaY"])
    assert cfg.mesa == (csv["mesaX0"], csv["mesaY0"])
    assert csv["recogidaModo"] == 0 and csv["confirmarPinza"] == 0     # Fija y sin esperar a un sensor que no existe
    assert isinstance(crear_fuente(cfg), FuenteFija)


def test_con_los_valores_del_primer_contacto_el_pc_deja_la_caja_en_el_pale_antiguo_y_llega_a_las_dos_posiciones():
    # Es lo que dice la guia: recoge en (858, 242), a 891 mm de la base, y deja la caja con su centro en (105; 527,5). Con el alcance de 790 del GoFa
    # de 0,95 m el PC se negaria (lo prueba otro test); con el de este robot, que llego a 1004 mm en el trabajo antiguo, vale. El resto de los
    # valores son los que la app dejo en el laboratorio el 21-dic (hueco 40, junta 15, cuerda 20, punto de espera 750, 200, 300) y las alturas, a 0.
    from celda.planificacion import Mesa, Reparto, planificar, validar_puntos
    from test_celda_lab import cfg_lab
    csv = _csv_primer_contacto()
    caja = Caja(375.0, 240.0, 130.0, 0.0, (csv["recogidaX"], csv["recogidaY"]))
    mesa = Mesa(csv["mesaX0"], csv["mesaY0"], csv["mesaLargo"], csv["mesaAncho"], 0.0, 40.0, 0.0, 15.0)
    cfg = cfg_lab(z_cinta=0.0, z_mesa=mesa.z, cuerda_altura=20.0, holgura_suelta=csv["holguraSuelta"], alcance_max=csv["alcanceMax"],
                  centro_recogida=(csv["recogidaX"], csv["recogidaY"]), desviacion_egm_max=1500.0, ventana_inicio=(750.0, 200.0, 300.0))
    destino = Reparto(mesa).colocar(caja, cfg)
    assert (destino.x, destino.y) == pytest.approx((105.0, 527.5))
    puntos = planificar(caja, cfg, destino)
    validar_puntos(puntos, cfg)                                    # ni el alcance, ni la ventana del EGM, ni el puente se oponen
    assert puntos[0].puntos[-1].t[2] == pytest.approx(0.0 + 130.0 + 20.0)       # agarra a z = zCinta + alto + cuerda
    assert puntos[1].puntos[-1].t[2] == pytest.approx(0.0 + 130.0 + 20.0 + 10.0)  # y suelta a z = mesaZ + alto + cuerda + holgura
    assert (csv["recogidaX"] ** 2 + csv["recogidaY"] ** 2) ** 0.5 > 790.0


# ---------------------------------------------------------------- lo que el PC dice que hay que vigilar
def test_el_pc_dice_los_parametros_a_vigilar_con_lo_que_dio_rapid():
    from test_celda_lab import cfg_lab
    cfg = cfg_lab(centro_recogida=(858.0, 242.0), z_cinta=0.0, z_mesa=0.0, cuerda_altura=20.0, holgura_suelta=10.0, velocidad=30.0, alcance_max=1300.0)
    linea = avisos.linea_parametros(cfg)
    assert linea == ("PARAMETROS A VIGILAR: caja FIJA en (858, 242) | z_cinta 0 mm | z_mesa 0 mm | largo de la pinza 147 mm | cuerda +20 mm "
                     "| holgura al soltar 10 mm | velocidad 30 mm/s | alcance maximo 1300 mm")
    assert linea.isascii()
    assert avisos.linea_parametros(cfg_lab(cuerda_altura=None)).count("agarre por paredes") == 1


def test_con_camara_la_linea_de_parametros_dice_si_el_pc_se_mueve_cuando_la_caja_queda_fuera_de_la_zona():
    from test_celda_lab import cfg_lab
    ve_igualmente = avisos.linea_parametros(cfg_lab(recogida_modo="camara", centro_recogida=(950.0, 300.0), recogida_tol=(50.0, 50.0),
                                                    recogida_estricta=False))
    assert "caja por CAMARA, esperada en (950, 300) +-(50, 50) mm, !!! si queda fuera VOY IGUALMENTE !!!" in ve_igualmente
    estricta = avisos.linea_parametros(cfg_lab(recogida_modo="camara", centro_recogida=(950.0, 300.0)))      # por defecto
    assert "si queda fuera NO me muevo" in estricta


def test_un_ciclo_sin_camara_escribe_los_parametros_a_vigilar_antes_de_mover(tmp_path, capsys):
    mensajes, errores, excepcion, _ = _ciclo(tmp_path)
    assert excepcion is None and errores == []
    salida = capsys.readouterr().out
    assert "Celda: PARAMETROS A VIGILAR: caja FIJA en (858, 242) | z_cinta 300 mm" in salida      # z_cinta de la prueba (la da el RAPID falso)
    assert salida.index("PARAMETROS A VIGILAR") < salida.index("'adelante' dado a los")


def test_el_json_sin_recogida_estricta_es_estricto_y_se_puede_desactivar(tmp_path):
    # Sin la clave, el PC hace lo que dice la app: si la camara pone la caja fuera de la zona permitida, no se mueve. Quien quiera lo de antes lo pide.
    assert cargar(_json(tmp_path)).recogida_estricta is True
    d = json.loads(_json(tmp_path).read_text(encoding="utf-8"))
    d["celda"]["recogida_estricta"] = False
    ruta = tmp_path / "permisivo.json"
    ruta.write_text(json.dumps(d), encoding="utf-8")
    assert cargar(ruta).recogida_estricta is False
