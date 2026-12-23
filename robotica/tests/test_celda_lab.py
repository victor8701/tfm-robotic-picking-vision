"""Lo que se anadio para la primera visita al laboratorio (15-dic-2026): soltar por encima de la mesa, agarre por cuerda mandado por RAPID,
mensajes con causa y avisos de arranque. Con valores del laboratorio: mesa pequena, baja, cerca de la base y pegada al limite de alcance."""
import pytest

from celda import avisos
from celda.ciclo import Celda
from celda.config import Config, HOLGURA_SUELTA_MAX_MM
from celda.percepcion import Caja, FuenteCsv
from celda.planificacion import Mesa, Reparto, SinSitio, planificar, suelo_tcp, validar_puntos

from test_celda_ciclo import AJUSTES_PRUEBA, MESA_PRUEBA, PuenteFalso, _cfg, _ejecutar

CAJA = Caja(150.0, 100.0, 120.0, 0.0, (700.0, 0.0))


def cfg_lab(**cambios) -> Config:
    """La celda del laboratorio: la recogida a 700 mm, z_cinta 220, cuerda de 40 mm, soltar a 10 mm de la mesa y los limites de RAPID por defecto."""
    base = dict(
        modo_simulacion=False, n_cajas=1, csv_caja="no-se-usa", puente_host="127.0.0.1", puente_puerto=7001, rapid_ip="127.0.0.1",
        rapid_puerto=5010, rapid_espera_s=5.0, z_cinta=220.0, z_mesa=100.0, z_seguro=485.0, margen_aproximacion=65.0,
        centro_recogida=(700.0, 0.0), mesa=(450.0, -200.0), eje_pinzado="y", periodo_s=0.04, tolerancia_pos=2.0, tolerancia_rot=0.02,
        max_iteraciones=5000, ventana_inicio=(600.0, -6.5, 543.0), ventana_semiancho=1400.0, desviacion_egm_max=1500.0, alcance_max=790.0,
        cuerda_altura=40.0, holgura_suelta=10.0, largo_herramienta_mm=147.0, radio_base=300.0)
    base.update(cambios)
    return Config(**base)


def colocar(mesa: Mesa, caja=CAJA, **cambios):
    cfg = cfg_lab(z_mesa=mesa.z, **cambios)             # RAPID manda mesaZ: z_mesa de la configuracion es siempre la de la mesa
    destino = Reparto(mesa).colocar(caja, cfg)
    validar_puntos(planificar(caja, cfg, destino), cfg)  # lo que el PC comprueba antes de decir «adelante»
    return destino, cfg


def causa(mesa: Mesa, caja=CAJA, **cambios) -> SinSitio:
    with pytest.raises(SinSitio) as e:
        colocar(mesa, caja, **cambios)
    return e.value


# ---------------------------------------------------------------- soltar por encima de la mesa
def test_por_defecto_la_caja_se_suelta_apoyada_en_la_mesa():
    assert Config.__dataclass_fields__["holgura_suelta"].default == 0.0


@pytest.mark.parametrize("holgura", [0.0, 10.0, 25.0])
def test_la_caja_se_suelta_holgura_mm_por_encima_de_la_mesa(holgura):
    mesa = Mesa(450.0, -200.0, 500.0, 400.0, 100.0, 20.0)
    destino, cfg = colocar(mesa, holgura_suelta=holgura)
    deposito = planificar(CAJA, cfg, destino)[1].puntos[-1]
    h = CAJA.alto + 40.0                                    # alto + cuerda
    assert deposito.t[2] == pytest.approx(mesa.z + h + holgura)


def test_sin_destino_el_deposito_tambien_lleva_la_holgura():
    cfg = cfg_lab(z_mesa=100.0, holgura_suelta=10.0)
    assert planificar(CAJA, cfg)[1].puntos[-1].t[2] == pytest.approx(100.0 + 160.0 + 10.0)


def test_la_holgura_cuenta_para_la_altura_que_admite_el_robot():
    # con la mesa en su limite alto, 10 mm mas de holgura la dejan fuera (y el mensaje lo dice)
    # (tan arriba ya no llega el brazo estirado, pero eso es otra causa: «camino»)
    mesa = Mesa(450.0, -200.0, 500.0, 400.0, 568.0, 20.0)
    assert causa(mesa, holgura_suelta=10.0).causa == "camino"
    assert causa(mesa, holgura_suelta=11.0).causa == "altura"


# ---------------------------------------------------------------- mensajes con causa
def test_una_caja_mayor_que_la_zona_de_la_mesa_dice_que_no_cabe():
    e = causa(Mesa(450.0, -200.0, 150.0, 120.0, 100.0, 20.0))
    assert e.causa == "tamano" and e.resumen.startswith("La caja no cabe en la zona de la mesa (150 x 120 mm)")
    assert "necesita 180 x 140 mm" in e.detalle              # 150 + 2 x 15 de junta, y 100 + 2 x 20 de hueco


def test_una_mesa_demasiado_baja_o_alta_dice_el_rango_de_mesaz_que_vale():
    # cuerda de 40 sobre una caja de 120 (h = 160) y 10 de holgura: el TCP no baja del plano de la base ni sube mas de lo que admite el puente
    for z in (-171.0, -250.0, 569.0, 700.0):
        e = causa(Mesa(450.0, -200.0, 500.0, 400.0, z, 20.0))
        assert e.causa == "altura", z
        assert "entre -170 y 568 mm" in e.detalle and f"ahora es {z:g} mm" in e.detalle and e.resumen.startswith("Altura de la mesa")
    for z in (-170.0, -100.0, 0.0, 100.0, 418.0):               # y dentro si vale (mas arriba manda el alcance del brazo)
        colocar(Mesa(450.0, -200.0, 500.0, 400.0, z, 20.0))


def test_el_suelo_del_tcp_no_baja_del_plano_de_la_base_con_mesas_bajas():
    assert suelo_tcp(cfg_lab(z_mesa=-100.0)) == 0.0
    assert suelo_tcp(cfg_lab(z_mesa=100.0)) == 100.0        # la menor de las dos superficies
    assert suelo_tcp(cfg_lab(z_mesa=100.0, z_minima=150.0)) == 150.0


def test_una_mesa_fuera_de_alcance_dice_a_cuanto_esta_de_la_base():
    e = causa(Mesa(800.0, -100.0, 200.0, 200.0, 100.0, 20.0))
    assert e.causa == "alcance" and "fuera de alcance" in e.resumen and "870 mm de la base (max 790)" in e.resumen
    assert "alcanceMax" in e.detalle


def test_una_mesa_fuera_del_limite_del_egm_dice_que_es_el_egm():
    # punto de espera a la altura del deposito (270) para que mande la distancia en planta, y la mesa a 376 mm de el
    e = causa(Mesa(450.0, 300.0, 500.0, 400.0, 100.0, 20.0), ventana_inicio=(600.0, -6.5, 270.0), desviacion_egm_max=300.0,
              ventana_semiancho=200.0)
    assert e.causa == "alcance" and e.resumen.startswith("Mesa fuera del limite del EGM: a ") and "egmMaxPos" in e.detalle
    e = causa(Mesa(450.0, 300.0, 500.0, 400.0, 100.0, 20.0), ventana_inicio=(600.0, -6.5, 270.0), ventana_semiancho=100.0)
    assert e.causa == "alcance" and "ventana del EGM" in e.resumen


def test_una_ventana_vertical_del_egm_pequena_se_diagnostica_como_altura():
    e = causa(Mesa(450.0, -200.0, 500.0, 400.0, 100.0, 20.0), ventana_semiancho=200.0)
    assert e.causa == "altura" and "entre 173 y 508 mm" in e.detalle and "ventana vertical del EGM (+-200 mm sobre seguroZ = 543)" in e.detalle


def test_la_mesa_llena_dice_cuantas_caben():
    cfg = cfg_lab(z_mesa=100.0)
    mesa = Mesa(450.0, -200.0, 200.0, 140.0, 100.0, 20.0)
    reparto = Reparto(mesa)
    reparto.colocar(Caja(150.0, 90.0, 100.0, 0.0, (700.0, 0.0)), cfg)
    with pytest.raises(SinSitio) as e:
        reparto.colocar(Caja(150.0, 90.0, 100.0, 0.0, (700.0, 0.0)), cfg)
    assert e.value.causa == "llena" and e.value.resumen == "Mesa llena" and "Caben 1 caja " in e.value.detalle


def test_el_resumen_va_el_primero_y_cabe_en_los_70_caracteres_que_ensena_la_app():
    for mesa in (Mesa(450.0, -200.0, 150.0, 120.0, 100.0, 20.0), Mesa(450.0, -200.0, 500.0, 400.0, -200.0, 20.0),
                 Mesa(800.0, -100.0, 200.0, 200.0, 100.0, 20.0)):
        e = causa(mesa)
        assert len(e.resumen) <= 70 and str(e).split(": ", 1)[1].startswith(e.resumen), e.resumen


# ---------------------------------------------------------------- con valores de laboratorio
@pytest.mark.parametrize("nombre, mesa", [
    ("pequena (50 x 40 cm) delante del robot", Mesa(450.0, -200.0, 500.0, 400.0, 100.0, 20.0)),
    ("baja, por debajo del plano de la base", Mesa(450.0, -200.0, 500.0, 400.0, -100.0, 20.0)),
    ("pegada al limite de 790 mm", Mesa(690.0, -100.0, 200.0, 200.0, 100.0, 20.0)),
    ("cerca de la base", Mesa(320.0, -150.0, 300.0, 300.0, 100.0, 20.0)),
])
def test_la_primera_caja_cae_dentro_de_la_mesa_y_del_alcance(nombre, mesa):
    destino, cfg = colocar(mesa)
    u, v = mesa.de_base(destino.x, destino.y)
    assert 0.0 <= u <= mesa.largo and 0.0 <= v <= mesa.ancho, nombre
    assert (destino.x ** 2 + destino.y ** 2) ** 0.5 <= cfg.alcance_max + 1e-6, nombre


# ---------------------------------------------------------------- el PC lee de RAPID la cuerda y la holgura (con el RAPID falso)
def _depositos(tmp_path, ajustes=None, **cfg_extra):
    csv = tmp_path / "caja.csv"
    csv.write_text("150.0;100.0;120.0;0.0\n", encoding="utf-8")
    puente = PuenteFalso()
    cfg = _cfg(tmp_path, puente, **cfg_extra)
    depositos: list = []
    kw = {"depositos": depositos}
    if ajustes is not None:
        kw["ajustes"] = {**AJUSTES_PRUEBA, **ajustes}
    _, errores, excepcion = _ejecutar(cfg, puente, FuenteCsv(csv), 1, **kw)
    return depositos, errores, excepcion


def _z_mesa_de_prueba() -> float:
    return float(MESA_PRUEBA.split(":")[4])


def test_un_rapid_antiguo_sin_holgura_deja_la_caja_apoyada(tmp_path):
    depositos, errores, excepcion = _depositos(tmp_path)           # celda: de 8 campos, como el modulo de antes
    assert excepcion is None and errores == []
    z_brida = depositos[0][0][2]
    assert z_brida == pytest.approx(_z_mesa_de_prueba() + 60.0 + 147.0)          # agarre al 50 % de 120 mm; sin holgura


def test_la_holgura_de_rapid_levanta_el_deposito(tmp_path):
    sin, _, _ = _depositos(tmp_path)
    con, errores, excepcion = _depositos(tmp_path, {"celda": "celda:300.0:150.0:147.0:600.0:-6.5:740.0:100.0:0.0:10.0"})
    assert excepcion is None and errores == []
    assert con[0][0][2] - sin[0][0][2] == pytest.approx(10.0)


def test_agarre_modo_2_de_rapid_es_la_cuerda_y_la_altura_es_agarreHundimiento(tmp_path):
    # agarre:<modo>:<porcentaje>:<hundimiento>:...: en modo 2, el hundimiento es la altura de la cuerda sobre la tapa
    cuerda, errores, excepcion = _depositos(tmp_path, {"agarre": "agarre:2:50.0:40.0:10.0:10.0:0.0:0.0:0.0"})
    assert excepcion is None and errores == []
    assert cuerda[0][0][2] == pytest.approx(_z_mesa_de_prueba() + (120.0 + 40.0) + 147.0)


def test_sin_modo_cuerda_en_rapid_vale_la_cuerda_del_json_del_pc(tmp_path):
    # comportamiento de siempre: celda.cuerda_altura_mm del JSON, que la app del FlexPendant no ve
    del_json, errores, excepcion = _depositos(tmp_path, cuerda_altura=40.0)
    assert excepcion is None and errores == []
    assert del_json[0][0][2] == pytest.approx(_z_mesa_de_prueba() + 160.0 + 147.0)


def test_el_modo_cuerda_de_rapid_manda_sobre_el_json(tmp_path):
    de_rapid, _, excepcion = _depositos(tmp_path, {"agarre": "agarre:2:50.0:25.0:10.0:10.0:0.0:0.0:0.0"}, cuerda_altura=40.0)
    assert excepcion is None
    assert de_rapid[0][0][2] == pytest.approx(_z_mesa_de_prueba() + (120.0 + 25.0) + 147.0)


@pytest.mark.parametrize("ajustes, texto", [
    ({"celda": "celda:300.0:150.0:147.0:600.0:-6.5:740.0:100.0:0.0:-5.0"}, "holguraSuelta"),
    ({"celda": f"celda:300.0:150.0:147.0:600.0:-6.5:740.0:100.0:0.0:{HOLGURA_SUELTA_MAX_MM + 1:g}"}, "holguraSuelta"),
    ({"celda": "celda:300.0:150.0:147.0:600.0:-6.5:740.0:100.0:0.0:5.0:7.0"}, "se esperaba celda"),
    ({"agarre": "agarre:3:50.0:30.0:10.0:10.0:0.0:0.0:0.0"}, "Ajustes de agarre no validos"),
    ({"agarre": "agarre:2:50.0:-5.0:10.0:10.0:0.0:0.0:0.0"}, "Ajustes de agarre no validos"),
])
def test_los_ajustes_incoherentes_de_rapid_se_rechazan_antes_de_mover(tmp_path, ajustes, texto):
    _, _, excepcion = _depositos(tmp_path, ajustes)
    assert isinstance(excepcion, RuntimeError) and texto in str(excepcion)


def test_si_no_hay_sitio_el_pc_para_con_la_causa_primero(tmp_path):
    csv = tmp_path / "caja.csv"
    csv.write_text("150.0;100.0;120.0;0.0\n", encoding="utf-8")
    puente = PuenteFalso()
    cfg = _cfg(tmp_path, puente)
    mensajes, errores, excepcion = _ejecutar(cfg, puente, FuenteCsv(csv), 1, mesa="-100.0:100.0:500.0:500.0:-600.0:20.0:1000:790")
    assert errores == [] and isinstance(excepcion, RuntimeError)
    assert str(excepcion).startswith("Altura de la mesa fuera de rango")
    # y se lo cuenta a RAPID (la app lo ensena: solo caben 70 caracteres) antes de mover nada
    assert any(m.startswith("parar:Altura de la mesa fuera de rango") for m in mensajes) and "adelante" not in mensajes
    assert max(len(m) for m in mensajes) <= 80


# ---------------------------------------------------------------- avisos de arranque
class _Modelo:
    def __init__(self, tam=(1280, 720), **info):
        self.tam, self.info = tam, info


class _FuenteConCamara:
    def __init__(self, modelo, tam_entregado=None):
        self.modelo, self.tam_entregado = modelo, tam_entregado


def test_el_agarre_por_cuerda_dice_la_altura_y_de_donde_sale():
    de_rapid = avisos.linea_agarre(cfg_lab(cuerda_altura=40.0), cuerda_de_rapid=True)
    assert de_rapid == ["AGARRE: CUERDA +40 mm sobre la tapa (la manda RAPID: agarreModo = cuerda)"]
    del_json = avisos.linea_agarre(cfg_lab(cuerda_altura=40.0), cuerda_de_rapid=False)
    assert del_json[0].startswith("AGARRE: CUERDA +40 mm sobre la tapa (viene de celda.cuerda_altura_mm del JSON del PC)")
    assert len(del_json) == 2 and "AVISO" in del_json[1] and "agarreModo = cuerda" in del_json[1]    # la app dibujaria otro agarre


def test_el_agarre_por_paredes_dice_el_modo():
    assert avisos.linea_agarre(cfg_lab(cuerda_altura=None, agarre_modo="porcentaje", agarre_porcentaje=50.0, agarre_minimo=10.0)) == [
        "AGARRE: PAREDES (modo porcentaje: 50 % del alto de la caja; minimo 10 mm sobre la base)"]
    assert avisos.linea_agarre(cfg_lab(cuerda_altura=None, agarre_modo="tapa", agarre_hundimiento=30.0, agarre_minimo=10.0)) == [
        "AGARRE: PAREDES (modo tapa: los dedos cierran 30 mm por debajo de la tapa; minimo 10 mm sobre la base)"]


def test_la_calibracion_medida_se_dice_con_su_error():
    modelo = _Modelo(origen="calibracion.camara", rms_px=0.31, rms_validacion_mm=4.26, fecha="2026-12-14T10:15:00")
    (linea,) = avisos.lineas_calibracion(_FuenteConCamara(modelo))
    assert linea == "CALIBRACION DE LA CAMARA: MEDIDA (con el tablero: reproyeccion 0.31 px, validacion 4.3 mm, del 2026-12-14)"


def test_la_calibracion_con_el_tablero_en_casa_o_sin_fotos_se_dice_aproximada_y_la_de_esquinas_tocadas_sigue_siendo_medida():
    base = dict(origen="calibracion.camara", rms_px=0.31, rms_validacion_mm=1.2, fecha="2026-12-14T10:15:00")
    en_casa = avisos.lineas_calibracion(_FuenteConCamara(_Modelo(**base, intrinsecos_de_fotos=True, posicion="casa")))
    assert en_casa[0] == ("!!! CALIBRACION DE LA CAMARA: APROXIMADA (con el tablero, pero el tablero se puso en casa, sin tocar esquinas con el robot; "
                          "reproyeccion 0.31 px, validacion 1.2 mm, del 2026-12-14) !!!")
    sin_fotos = avisos.lineas_calibracion(_FuenteConCamara(_Modelo(**base, intrinsecos_de_fotos=False, intrinsecos="campo de visión de 62°", posicion="robot")))
    assert "los intrinsecos no salen de fotos del tablero (campo de vision de 62)" in sin_fotos[0] and "en casa" not in sin_fotos[0]
    for lineas in (en_casa, sin_fotos):                                  # destacadas y en ASCII, como las demas
        assert len(lineas) == 2 and all(linea.startswith("!!!") and linea.endswith("!!!") for linea in lineas) and "flexometro" in lineas[1]
        assert all(ord(c) < 128 for linea in lineas for c in linea)
    medida = avisos.lineas_calibracion(_FuenteConCamara(_Modelo(**base, intrinsecos_de_fotos=True, posicion="robot")))
    assert medida == ["CALIBRACION DE LA CAMARA: MEDIDA (con el tablero: reproyeccion 0.31 px, validacion 1.2 mm, del 2026-12-14)"]


def test_la_calibracion_aproximada_sale_como_aviso_destacado():
    modelo = _Modelo(origen="cenital aproximada (vision.ver_camara)")
    lineas = avisos.lineas_calibracion(_FuenteConCamara(modelo))
    assert lineas[0] == "!!! CALIBRACION DE LA CAMARA: APROXIMADA (cenital aproximada (vision.ver_camara)) !!!"
    assert all(linea.startswith("!!!") and linea.endswith("!!!") for linea in lineas) and "tablero" in lineas[1]
    # un modelo sin origen, o de otro origen, tampoco es una medida
    assert "APROXIMADA" in avisos.lineas_calibracion(_FuenteConCamara(_Modelo()))[0]


def test_sin_camara_la_calibracion_y_la_resolucion_dicen_que_no_aplican():
    fuente = FuenteCsv.__new__(FuenteCsv)
    assert avisos.lineas_calibracion(fuente) == ["CALIBRACION DE LA CAMARA: no aplica (la caja no sale de una camara calibrada)"]
    assert avisos.linea_resolucion(cfg_lab(), fuente) == "RESOLUCION: no aplica (no hay camara)"


def test_la_resolucion_dice_las_tres_y_destaca_si_no_coinciden():
    cfg = cfg_lab(camara={"origen": {"tipo": "opencv", "indice": 1, "tam": [1280, 720]}})
    bien = avisos.linea_resolucion(cfg, _FuenteConCamara(_Modelo((1280, 720)), (1280, 720)))
    assert bien == "RESOLUCION: configurada 1280x720, calibrada 1280x720, entregada por la camara 1280x720"
    aun = avisos.linea_resolucion(cfg, _FuenteConCamara(_Modelo((1280, 720)), None))
    assert aun.endswith("entregada por la camara aun sin imagen") and not aun.startswith("!!!")
    mal = avisos.linea_resolucion(cfg, _FuenteConCamara(_Modelo((1280, 720)), (640, 480)))
    assert mal.startswith("!!! RESOLUCION: configurada 1280x720, calibrada 1280x720, entregada por la camara 640x480: NO COINCIDEN")
    sin_indicar = avisos.linea_resolucion(cfg_lab(), _FuenteConCamara(_Modelo((1280, 720)), (1280, 720)))
    assert sin_indicar.startswith("RESOLUCION: configurada sin indicar, calibrada 1280x720")


def test_las_alturas_con_cuerda_y_con_paredes():
    caja = Caja(150.0, 100.0, 120.0, 0.0)
    assert avisos.linea_alturas(cfg_lab(z_mesa=100.0), caja) == (
        "ALTURAS: z_cinta 220 mm, z_mesa 100 mm, alto de la caja 120 mm, h = 160 mm (alto 120 + cuerda 40), holguraSuelta 10 mm. "
        "El TCP agarra a z = 380 mm y suelta a z = 270 mm")
    paredes = avisos.linea_alturas(cfg_lab(cuerda_altura=None, agarre_modo="porcentaje", z_mesa=100.0, holgura_suelta=0.0), caja)
    assert paredes == ("ALTURAS: z_cinta 220 mm, z_mesa 100 mm, alto de la caja 120 mm, h = 60 mm (altura del agarre sobre la base de la "
                       "caja), holguraSuelta 0 mm. El TCP agarra a z = 280 mm y suelta a z = 160 mm")


def test_las_alturas_dicen_si_la_pinza_no_puede_agarrar_la_caja():
    linea = avisos.linea_alturas(cfg_lab(cuerda_altura=None, solape_minimo=50.0), Caja(150.0, 100.0, 30.0, 0.0))
    assert linea.startswith("ALTURAS: z_cinta 220 mm") and "La pinza no puede agarrar esta caja" in linea and "solapeMinimo" in linea


def test_celda_ciclo_imprime_las_cuatro_lineas_antes_de_mover_nada(tmp_path, capsys):
    csv = tmp_path / "caja.csv"
    csv.write_text("150.0;100.0;120.0;0.0\n", encoding="utf-8")
    puente = PuenteFalso()
    cfg = _cfg(tmp_path, puente)
    _, errores, excepcion = _ejecutar(cfg, puente, FuenteCsv(csv), 1, ajustes={
        **AJUSTES_PRUEBA, "agarre": "agarre:2:50.0:40.0:10.0:10.0:0.0:0.0:0.0",
        "celda": "celda:300.0:150.0:147.0:600.0:-6.5:740.0:100.0:0.0:10.0"})
    assert excepcion is None and errores == []
    salida = capsys.readouterr().out
    esperadas = ["Celda: AGARRE: CUERDA +40 mm sobre la tapa (la manda RAPID", "Celda: CALIBRACION DE LA CAMARA: no aplica",
                 "Celda: RESOLUCION: no aplica", "Celda: ALTURAS: z_cinta 300 mm, z_mesa 150 mm, alto de la caja 120 mm, h = 160 mm "
                 "(alto 120 + cuerda 40), holguraSuelta 10 mm. El TCP agarra a z = 460 mm y suelta a z = 320 mm"]
    posiciones = [salida.index(linea) for linea in esperadas]
    assert posiciones == sorted(posiciones)
    assert posiciones[-1] < salida.index("'adelante' dado a los")       # antes de que se de la orden de mover
    assert salida.count("AGARRE:") == salida.count("ALTURAS:") == 1       # una vez por tanda, no por caja


def test_con_la_cuerda_del_json_el_arranque_avisa_de_que_la_app_no_la_ve(tmp_path, capsys):
    csv = tmp_path / "caja.csv"
    csv.write_text("150.0;100.0;120.0;0.0\n", encoding="utf-8")
    puente = PuenteFalso()
    cfg = _cfg(tmp_path, puente, cuerda_altura=40.0)
    _, _, excepcion = _ejecutar(cfg, puente, FuenteCsv(csv), 1)
    assert excepcion is None
    salida = capsys.readouterr().out
    assert "AGARRE: CUERDA +40 mm sobre la tapa (viene de celda.cuerda_altura_mm del JSON del PC)" in salida
    assert "AVISO: en RAPID agarreModo no es cuerda (2)" in salida
