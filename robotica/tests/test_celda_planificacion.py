"""Planificacion de la caja: orientacion de la pinza, alturas, tramos y limites."""
import math

import numpy as np
import pytest

from celda.config import Config
from celda.percepcion import Caja
from celda.planificacion import a_brida, envolver_giro, orientacion_pinza, planificar, validar_puntos
from nucleo.geometria import Pose, a_matriz, quat_desde_rotvec


def cfg_prueba(**cambios) -> Config:
    base = dict(
        modo_simulacion=True, n_cajas=5, csv_caja="no-se-usa", puente_host="127.0.0.1", puente_puerto=7001,
        rapid_ip="127.0.0.1", rapid_puerto=5010, rapid_espera_s=5.0,
        z_cinta=300.0, z_mesa=150.0, z_seguro=600.0, margen_aproximacion=150.0,
        centro_recogida=(400.0, 0.0), mesa=(200.0, 400.0), eje_pinzado="y",
        periodo_s=0.04, tolerancia_pos=2.0, tolerancia_rot=0.02, max_iteraciones=5000,
        ventana_inicio=(600.0, -6.5, 740.0), ventana_semiancho=600.0,
        agarre_modo="porcentaje",       # las alturas de estas pruebas son las del agarre al 50 % (el de por defecto es desde la tapa)
    )
    base.update(cambios)
    return Config(**base)


def test_la_pinza_mira_hacia_abajo_para_cualquier_giro():
    for giro in (-90.0, -45.0, 0.0, 30.0, 89.0):
        R = a_matriz(orientacion_pinza(giro, "y"))
        assert np.allclose(R[:, 2], [0.0, 0.0, -1.0], atol=1e-9)


def test_el_giro_se_envuelve_modulo_180():
    assert envolver_giro(120.0) == pytest.approx(-60.0)
    assert envolver_giro(-90.0) == pytest.approx(-90.0)
    assert envolver_giro(89.9) == pytest.approx(89.9)
    assert np.allclose(a_matriz(orientacion_pinza(120.0, "y")), a_matriz(orientacion_pinza(-60.0, "y")), atol=1e-9)


@pytest.mark.parametrize("eje", ["x", "y"])
@pytest.mark.parametrize("giro", [-80.0, -20.0, 0.0, 35.0, 80.0])
def test_las_mordazas_cierran_sobre_el_lado_corto(eje, giro):
    R = a_matriz(orientacion_pinza(giro, eje))
    local = {"x": np.array([1.0, 0.0, 0.0]), "y": np.array([0.0, 1.0, 0.0])}[eje]
    mordaza = (R @ local)[:2]
    mordaza = mordaza / np.linalg.norm(mordaza)
    lado_largo = np.array([math.cos(math.radians(giro)), math.sin(math.radians(giro))])
    assert abs(float(np.dot(mordaza, lado_largo))) < 1e-9


def test_tres_tramos_con_sus_acciones():
    tramos = planificar(Caja(300.0, 200.0, 120.0, 30.0), cfg_prueba())
    assert [t.nombre for t in tramos] == ["aproximacion", "transporte", "salida"]
    assert [t.accion_final for t in tramos] == ["cerrar", "abrir", "fin_caja"]


def test_alturas_segun_el_alto_de_la_caja():
    cfg = cfg_prueba()
    caja = Caja(300.0, 200.0, 120.0, 0.0)
    aprox = planificar(caja, cfg)[0].puntos
    transp = planificar(caja, cfg)[1].puntos
    assert aprox[-1].t[2] == pytest.approx(300.0 + 60.0)            # agarre a media altura de la caja
    assert aprox[-2].t[2] == pytest.approx(300.0 + 120.0 + 150.0)   # aproximacion por encima de la caja
    assert transp[-1].t[2] == pytest.approx(150.0 + 60.0)           # deposito con la caja sobre la mesa


def test_la_salida_deja_la_pinza_por_encima_de_la_caja_depositada():
    # El TCP agarra a media altura: tras soltar, la pinza tiene que subir por encima del techo de la caja
    # (mesa + alto) mas el margen, no solo hasta z_seguro. En la celda (mesa a 320, z_seguro 485) la salida
    # quedaba 35 mm por debajo del techo de la caja (15-nov).
    caja = Caja(200.0, 200.0, 200.0, 0.0)
    cfg = cfg_prueba(z_cinta=220.0, z_mesa=320.0, z_seguro=485.0, margen_aproximacion=65.0)
    assert planificar(caja, cfg)[2].puntos[-1].t[2] == pytest.approx(320.0 + 200.0 + 65.0)
    # si z_seguro ya es mas alto, se respeta
    cfg_alto = cfg_prueba(z_cinta=220.0, z_mesa=320.0, z_seguro=700.0, margen_aproximacion=65.0)
    assert planificar(caja, cfg_alto)[2].puntos[-1].t[2] == pytest.approx(700.0)


def test_la_pinza_mantiene_la_misma_orientacion_en_todo_el_ciclo():
    tramos = planificar(Caja(300.0, 200.0, 120.0, -40.0), cfg_prueba())
    qs = [p.q for t in tramos for p in t.puntos]
    for q in qs:
        assert np.allclose(q, qs[0], atol=1e-9)


def test_puntos_validos_dentro_de_limites():
    cfg = cfg_prueba()
    for giro in (-90.0, 0.0, 89.0):
        for alto in (80.0, 150.0):
            validar_puntos(planificar(Caja(350.0, 250.0, alto, giro), cfg), cfg)


def test_un_punto_fuera_de_la_ventana_se_rechaza():
    cfg = cfg_prueba(mesa=(-100.0, 400.0))  # x = -100 queda a 700 mm de la posicion inicial
    with pytest.raises(ValueError):
        validar_puntos(planificar(Caja(300.0, 200.0, 120.0, 0.0), cfg), cfg)


def test_a_brida_pone_la_brida_147_mm_por_encima_del_tcp():
    for giro in (-90.0, -30.0, 0.0, 60.0):
        tcp = Pose.crear(t=(700.0, 0.0, 320.0), q=orientacion_pinza(giro, "y"))
        brida = a_brida(tcp, 147.0)
        assert np.allclose(brida.t, [700.0, 0.0, 467.0], atol=1e-9)
        assert np.allclose(brida.q, tcp.q)


def test_a_brida_sigue_al_eje_de_la_herramienta_si_se_inclina():
    # el TCP es la brida mas 147 mm a lo largo del eje z de la herramienta, sea cual sea la orientacion
    tcp = Pose.crear(t=(500.0, -100.0, 400.0), q=quat_desde_rotvec([0.4, -0.3, 0.2]))
    brida = a_brida(tcp, 147.0)
    assert np.allclose(brida.t + a_matriz(brida.q) @ np.array([0.0, 0.0, 147.0]), tcp.t, atol=1e-9)


def test_la_brida_fuera_del_espacio_del_puente_se_rechaza():
    # con z_seguro 700 el TCP cabe, pero la brida (847 mm) supera el limite de 800 del puente
    cfg = cfg_prueba(z_seguro=700.0)
    with pytest.raises(ValueError, match="brida"):
        validar_puntos(planificar(Caja(300.0, 200.0, 120.0, 0.0), cfg), cfg)


# ---------------------------------------------------------------- deposito ordenado en la mesa
from dataclasses import replace  # noqa: E402

from celda.planificacion import Mesa, Reparto, SinSitio  # noqa: E402

MESA = Mesa(x0=-100.0, y0=100.0, largo=500.0, ancho=500.0, z=150.0, hueco=20.0)
MIXTAS = [Caja(150.0, 100.0, 120.0, 30.0), Caja(120.0, 80.0, 90.0, -60.0), Caja(100.0, 100.0, 150.0, 0.0),
          Caja(140.0, 60.0, 100.0, 75.0), Caja(130.0, 90.0, 110.0, -20.0), Caja(110.0, 70.0, 80.0, 45.0),
          Caja(150.0, 100.0, 120.0, 10.0), Caja(90.0, 90.0, 140.0, -80.0)]


def repartir(cajas, mesa=MESA, cfg=None):
    r = Reparto(mesa)
    cfg = cfg or cfg_prueba()
    return [r.colocar(c, cfg) for c in cajas]


@pytest.mark.parametrize("giro", [-75.0, -30.0, 0.0, 30.0, 60.0, 89.0])
def test_la_caja_se_deja_alineada_con_la_mesa_sea_cual_sea_el_giro_con_el_que_llego(giro):
    cfg = cfg_prueba()
    caja = Caja(150.0, 100.0, 120.0, giro)
    destino = Reparto(MESA).colocar(caja, cfg)
    agarre, transporte, salida = planificar(caja, cfg, destino)
    assert np.allclose(a_matriz(agarre.puntos[-1].q), a_matriz(orientacion_pinza(giro, "y")), atol=1e-9)
    assert destino.giro in (0.0, -90.0)                                          # como la mesa, o girada 90 grados
    alineada = a_matriz(orientacion_pinza(destino.giro, "y"))
    assert np.allclose(a_matriz(transporte.puntos[-1].q), alineada, atol=1e-9)
    assert np.allclose(a_matriz(salida.puntos[-1].q), alineada, atol=1e-9)
    # el giro se hace en el aire, al salir de la recogida
    assert all(np.allclose(a_matriz(p.q), alineada, atol=1e-9) for p in transporte.puntos[2:])


def test_la_primera_caja_se_baja_en_vertical_desde_la_altura_de_viaje():
    cfg = cfg_prueba()
    caja = Caja(150.0, 100.0, 120.0, 0.0)
    destino = Reparto(MESA).colocar(caja, cfg)
    sobre, deposito = planificar(caja, cfg, destino)[1].puntos[-2:]
    assert destino.por_arriba and destino.entrada == (destino.x, destino.y)
    assert np.allclose(deposito.t[:2], sobre.t[:2]) and sobre.t[2] == pytest.approx(destino.z_viaje)
    assert deposito.t[2] == pytest.approx(MESA.z + caja.alto / 2)


def test_la_salida_sube_por_encima_de_la_caja_mas_alta_ya_dejada():
    cfg = replace(cfg_prueba(), z_seguro=100.0)    # sin z_seguro de por medio, manda la altura de las cajas
    alta, baja = Caja(150.0, 100.0, 200.0, 0.0), Caja(150.0, 100.0, 80.0, 0.0)
    r = Reparto(MESA)
    r.colocar(alta, cfg)
    d = r.colocar(baja, cfg)
    salida = planificar(baja, cfg, d)[2].puntos[0]
    assert salida.t[2] >= MESA.z + alta.alto + cfg.margen_aproximacion - 1e-9      # por encima de la alta, no solo de la propia
    assert salida.t[2] > MESA.z + baja.alto + cfg.margen_aproximacion


def test_solo_se_usan_sitios_a_los_que_el_robot_llega():
    corto = replace(cfg_prueba(), alcance_max=480.0)
    destinos = repartir([Caja(100.0, 100.0, 100.0, 0.0)] * 3, cfg=corto)
    assert all(np.hypot(d.x, d.y) <= 480.0 for d in destinos)
    for d in destinos:
        validar_puntos(planificar(Caja(100.0, 100.0, 100.0, 0.0), corto, d), corto)


def test_si_la_caja_no_cabe_se_dice_y_el_reparto_no_cambia():
    cfg = cfg_prueba()
    r = Reparto(MESA)
    r.colocar(Caja(150.0, 100.0, 120.0, 0.0), cfg)
    antes = list(r.puestas)
    with pytest.raises(SinSitio, match="no hay sitio"):
        r.colocar(Caja(600.0, 100.0, 120.0, 0.0), cfg)           # mas larga que la zona
    assert r.puestas == antes
    llena = Reparto(Mesa(x0=-100.0, y0=100.0, largo=200.0, ancho=140.0, z=150.0, hueco=20.0))
    llena.colocar(Caja(150.0, 90.0, 100.0, 0.0), cfg)
    with pytest.raises(SinSitio):
        llena.colocar(Caja(150.0, 90.0, 100.0, 0.0), cfg)


def test_validar_puntos_rechaza_lo_que_el_egm_o_el_brazo_no_alcanzan():
    cfg = cfg_prueba()
    caja = Caja(150.0, 100.0, 120.0, 0.0)
    tramos = planificar(caja, cfg, Reparto(MESA).colocar(caja, cfg))
    validar_puntos(tramos, cfg)
    with pytest.raises(ValueError, match="alcance"):
        validar_puntos(tramos, replace(cfg, alcance_max=100.0))
    with pytest.raises(ValueError, match="inicio del EGM"):
        validar_puntos(tramos, replace(cfg, desviacion_egm_max=300.0))


# ---------------------------------------------------------------- puesta en marcha: altura de agarre, giro de la pinza, suelo
from celda.planificacion import NoAgarrable, Tramo, altura_agarre  # noqa: E402


def test_la_altura_de_agarre_por_porcentaje_es_el_centro_por_defecto():
    cfg = cfg_prueba()
    assert altura_agarre(Caja(200.0, 100.0, 120.0, 0.0), cfg) == pytest.approx(60.0)
    assert altura_agarre(Caja(200.0, 100.0, 80.0, 0.0), cfg) == pytest.approx(40.0)
    assert altura_agarre(Caja(200.0, 100.0, 120.0, 0.0), cfg_prueba(agarre_porcentaje=75.0)) == pytest.approx(90.0)


def test_la_altura_de_agarre_desde_la_tapa_deja_los_dedos_a_la_misma_distancia_de_la_tapa():
    cfg = cfg_prueba(agarre_modo="tapa", agarre_hundimiento=30.0)
    for alto in (80.0, 120.0, 200.0):
        h = altura_agarre(Caja(150.0, 100.0, alto, 0.0), cfg)
        assert alto - h == pytest.approx(30.0)


def test_la_altura_de_agarre_no_baja_del_minimo_ni_sube_de_la_tapa():
    cfg = cfg_prueba(agarre_porcentaje=10.0, agarre_minimo=25.0)
    assert altura_agarre(Caja(150.0, 100.0, 100.0, 0.0), cfg) == pytest.approx(25.0)   # el 10 % serian 10 mm
    # el minimo deja el punto por encima de la tapa: no se coge
    with pytest.raises(NoAgarrable, match="agarreMinimo"):
        altura_agarre(Caja(150.0, 100.0, 20.0, 0.0), cfg_prueba(agarre_minimo=30.0, solape_minimo=5.0))


def test_una_caja_baja_o_demasiado_ancha_no_se_agarra():
    with pytest.raises(NoAgarrable, match="solapeMinimo"):
        altura_agarre(Caja(150.0, 100.0, 15.0, 0.0), cfg_prueba(solape_minimo=20.0))
    with pytest.raises(NoAgarrable, match="aperturaPinza"):
        altura_agarre(Caja(150.0, 100.0, 120.0, 0.0), cfg_prueba(apertura_pinza=90.0))
    # el lado que cierra la pinza es el ancho: una caja larga y estrecha cabe aunque su largo pase de la apertura
    assert altura_agarre(Caja(300.0, 80.0, 120.0, 0.0), cfg_prueba(apertura_pinza=90.0)) == pytest.approx(60.0)
    # apertura 0 = sin comprobar
    assert altura_agarre(Caja(150.0, 400.0, 120.0, 0.0), cfg_prueba(apertura_pinza=0.0)) == pytest.approx(60.0)


def test_el_plan_agarra_y_deposita_a_la_altura_de_agarre_de_cada_caja():
    cfg = cfg_prueba(agarre_modo="tapa", agarre_hundimiento=30.0, z_cinta=300.0, z_mesa=150.0)
    for alto in (100.0, 160.0):
        caja = Caja(150.0, 100.0, alto, 0.0, (400.0, 0.0))
        h = alto - 30.0
        tramos = {t.nombre: t for t in planificar(caja, cfg)}
        assert tramos["aproximacion"].puntos[-1].t[2] == pytest.approx(300.0 + h)   # agarre
        assert tramos["transporte"].puntos[-1].t[2] == pytest.approx(150.0 + h)     # deposito


def test_con_cuerda_la_altura_de_agarre_es_la_de_la_cuerda_y_no_cuentan_las_paredes():
    cfg = cfg_prueba(cuerda_altura=40.0, apertura_pinza=90.0, solape_minimo=50.0)
    # la caja es mas ancha que la apertura y mas baja que el solape: con paredes no se cogeria, con cuerda si
    caja = Caja(300.0, 200.0, 30.0, 0.0)
    assert altura_agarre(caja, cfg) == pytest.approx(70.0)           # tapa (30) + cuerda (40)
    with pytest.raises(NoAgarrable):
        altura_agarre(caja, replace(cfg, cuerda_altura=None))
    # una cuerda a ras o por debajo de la tapa tambien vale, mientras los dedos no toquen la cinta
    assert altura_agarre(Caja(150.0, 100.0, 120.0, 0.0), replace(cfg, cuerda_altura=-20.0)) == pytest.approx(100.0)
    with pytest.raises(NoAgarrable, match="agarreMinimo"):
        altura_agarre(Caja(150.0, 100.0, 30.0, 0.0), replace(cfg, cuerda_altura=-30.0, agarre_minimo=10.0))


def test_el_plan_con_cuerda_agarra_sobre_la_tapa_y_se_aproxima_por_encima_de_la_cuerda():
    cfg = cfg_prueba(cuerda_altura=60.0, z_cinta=300.0, z_mesa=150.0, margen_aproximacion=100.0)
    caja = Caja(150.0, 100.0, 120.0, 0.0, (400.0, 0.0))
    tramos = {t.nombre: t for t in planificar(caja, cfg)}
    z_agarre = tramos["aproximacion"].puntos[-1].t[2]
    assert z_agarre == pytest.approx(300.0 + 120.0 + 60.0)                       # sobre la tapa, a la altura de la cuerda
    assert tramos["aproximacion"].puntos[1].t[2] == pytest.approx(z_agarre + 100.0)   # la aproximacion pasa por encima de ella
    assert tramos["transporte"].puntos[-1].t[2] == pytest.approx(150.0 + 120.0 + 60.0)   # la caja cuelga: base a z_mesa
    # centro de la caja: la cuerda esta en el centro de la tapa
    assert tuple(tramos["aproximacion"].puntos[-1].t[:2]) == pytest.approx((400.0, 0.0))
    # y el plan hacia un sitio de la mesa tambien cabe en la ventana del EGM
    tramos = planificar(caja, cfg, Reparto(MESA).colocar(caja, cfg))
    validar_puntos(tramos, cfg)
    assert tramos[0].puntos[-1].t[2] == pytest.approx(300.0 + 180.0)


def test_el_json_de_la_celda_lee_la_altura_de_la_cuerda(tmp_path):
    import json
    from pathlib import Path
    from celda.config import cargar
    RAIZ = Path(__file__).resolve().parents[1]
    d = json.loads((RAIZ / "celda" / "config_celda.json").read_text(encoding="utf-8"))
    assert cargar(RAIZ / "celda" / "config_celda.json").cuerda_altura is None         # por defecto, agarre por paredes
    d["celda"]["cuerda_altura_mm"] = 35.0
    (tmp_path / "cfg.json").write_text(json.dumps(d), encoding="utf-8")
    assert cargar(tmp_path / "cfg.json").cuerda_altura == 35.0


def test_el_giro_de_la_pinza_se_suma_al_de_las_mordazas():
    base = a_matriz(orientacion_pinza(20.0, "y"))
    girada = a_matriz(orientacion_pinza(20.0, "y", 90.0))
    esperado = a_matriz(orientacion_pinza(20.0, "x"))   # eje x = eje y mas 90 grados
    assert np.allclose(girada, esperado, atol=1e-9)
    assert not np.allclose(base, girada)
    caja = Caja(150.0, 100.0, 120.0, 20.0, (400.0, 0.0))
    q = planificar(caja, cfg_prueba(giro_pinza=90.0))[0].puntos[0].q
    assert np.allclose(a_matriz(q), esperado, atol=1e-9)


def test_el_suelo_del_tcp_rechaza_puntos_por_debajo_de_la_cinta_y_la_mesa():
    cfg = cfg_prueba(ventana_semiancho=900.0)
    caja = Caja(150.0, 100.0, 120.0, 0.0, (400.0, 0.0))
    tramos = planificar(caja, cfg)
    validar_puntos(tramos, cfg)   # el plan normal pasa
    with pytest.raises(ValueError, match="suelo del TCP"):
        validar_puntos(tramos, replace(cfg, z_minima=320.0))   # la salida/agarre quedan por debajo de 320
    bajo = [Tramo("x", (Pose.crear(t=(400.0, 0.0, 100.0), q=orientacion_pinza(0.0, "y")),), None)]
    with pytest.raises(ValueError, match="suelo del TCP"):
        validar_puntos(bajo, cfg)   # z 100 < min(z_cinta 300, z_mesa 150)
