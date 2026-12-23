"""El reparto tipo tetris (celda.planificacion.Reparto) en disposiciones al azar, y lo que se guarda de la mesa (celda.memoria)."""
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from celda import memoria
from celda.config import cargar
from celda.percepcion import Caja
from celda.planificacion import Mesa, Puesta, Reparto, SinSitio, altura_agarre, planificar, validar_puntos
from celda.recorrido import distancia_al_eje

RAIZ = Path(__file__).resolve().parents[1]
CFG = cargar(RAIZ / "celda" / "config_celda_windows.json")


def _rect(u, v, du, dv):
    return (u - du / 2, u + du / 2, v - dv / 2, v + dv / 2)


def _pisan(a, b, margen=0.5):
    return a[0] < b[1] - margen and b[0] < a[1] - margen and a[2] < b[3] - margen and b[2] < a[3] - margen


def _disposicion(semilla):
    """Una celda al azar: la recogida en cualquier sitio alrededor del robot y la mesa en otro, con cualquier giro y medidas."""
    g = np.random.default_rng(semilla)
    while True:
        a = g.uniform(0.0, 2.0 * math.pi)
        recogida = (float(600.0 * math.cos(a)), float(600.0 * math.sin(a)))
        if -560.0 < recogida[0] < 760.0 and -560.0 < recogida[1] < 760.0:
            break
    b = a + g.uniform(math.radians(100.0), math.radians(260.0))
    centro = (g.uniform(380.0, 480.0) * math.cos(b), g.uniform(380.0, 480.0) * math.sin(b))
    giro, largo, ancho = g.uniform(-180.0, 180.0), g.uniform(500.0, 850.0), g.uniform(380.0, 560.0)
    c, s = math.cos(math.radians(giro)), math.sin(math.radians(giro))
    mesa = Mesa(centro[0] - (largo * c - ancho * s) / 2, centro[1] - (largo * s + ancho * c) / 2, largo, ancho,
                float(g.uniform(200.0, 320.0)), float(g.choice([15.0, 25.0, 40.0])), float(giro), float(g.choice([5.0, 15.0, 30.0])),
                float(g.choice([0.0, 40.0])))
    cfg = replace(CFG, centro_recogida=recogida, ventana_inicio=(0.85 * recogida[0], 0.85 * recogida[1], 543.0), z_mesa=mesa.z,
                  radio_base=float(g.choice([0.0, 250.0, 300.0])))
    cajas = []
    for _ in range(30):
        l = float(g.uniform(120.0, 320.0))
        cajas.append(Caja(l, float(g.uniform(80.0, min(l, 230.0))), float(g.uniform(60.0, 170.0)), float(g.uniform(-90.0, 89.0)),
                          recogida))
    return cfg, mesa, cajas


def _comprobar(cfg, mesa, caja, destino, antes):
    tramos = planificar(caja, cfg, destino)
    validar_puntos(tramos, cfg)                                          # todo dentro de lo que alcanza el robot
    p = destino.puesta
    nueva = _rect(p.u, p.v, p.du, p.dv)
    assert nueva[0] >= mesa.junta - 0.1 and nueva[1] <= mesa.largo - mesa.junta + 0.1      # dentro de la mesa
    assert nueva[2] >= mesa.junta - 0.1 and nueva[3] <= mesa.ancho - mesa.junta + 0.1
    girada = p.dv > p.du
    dedo = (min(mesa.ancho_dedo, p.dv if girada else p.du) if mesa.ancho_dedo else (p.dv if girada else p.du))
    for signo in (-1.0, 1.0):                                            # las dos mordazas, por fuera de las caras largas
        lado = (p.du if girada else p.dv) / 2 + mesa.hueco / 2
        mordaza = (_rect(p.u + signo * lado, p.v, mesa.hueco, dedo) if girada else _rect(p.u, p.v + signo * lado, dedo, mesa.hueco))
        for o in antes:
            assert not _pisan(mordaza, _rect(o.u, o.v, o.du, o.dv)), ("mordaza", mordaza, o)
    for o in antes:
        r = _rect(o.u, o.v, o.du, o.dv)
        assert max(r[0] - nueva[1], nueva[0] - r[1], r[2] - nueva[3], nueva[2] - r[3]) >= mesa.junta - 0.1   # la junta
    puntos = [(float(q.t[0]), float(q.t[1])) for q in tramos[1].puntos[:-1]]     # hasta quedar sobre el hueco
    radio = min(cfg.radio_base, *(math.hypot(*q) for q in (puntos[0], puntos[-1], destino.entrada)))
    for a, b in zip(puntos, puntos[1:]):
        assert distancia_al_eje(a, b) >= radio - 1.0                       # rodea la zona de la base
    base_caja = destino.z_viaje - altura_agarre(caja, cfg)
    if destino.por_arriba:
        if antes:
            assert base_caja >= mesa.z + max(o.alto for o in antes) + 29.9   # pasa por encima de todas
    else:
        for a, b in zip(puntos, puntos[1:]):
            for k in np.linspace(0.0, 1.0, max(2, int(math.dist(a, b) / 5.0))):
                u, v = mesa.de_base(a[0] + k * (b[0] - a[0]), a[1] + k * (b[1] - a[1]))
                for o in antes:
                    if base_caja < mesa.z + o.alto:
                        assert not _pisan(_rect(u, v, p.du, p.dv), _rect(o.u, o.v, o.du, o.dv), 1.0), ("de lado", a, b, o)


def test_en_cualquier_disposicion_nada_se_toca_y_todo_se_alcanza():
    total, disposiciones = 0, 0
    for semilla in range(30):
        cfg, mesa, cajas = _disposicion(semilla)
        reparto = Reparto(mesa)
        for caja in cajas:
            antes = list(reparto.puestas)
            try:
                destino = reparto.colocar(caja, cfg)
            except SinSitio:
                break
            _comprobar(cfg, mesa, caja, destino, antes)
            total += 1
        disposiciones += reparto.colocadas >= 3
    assert disposiciones >= 20 and total >= 120, (disposiciones, total)     # y se llenan de verdad


def test_si_a_la_altura_de_las_cajas_altas_no_llega_entra_de_lado():
    cfg = replace(CFG, radio_base=300.0)
    mesa = Mesa(-720.0, 150.0, 1020.0, 700.0, 320.0, 20.0)
    reparto = Reparto(mesa)
    reparto.colocar(Caja(200.0, 150.0, 250.0, 0.0, (700.0, 0.0)), cfg)       # alta: por encima no hay sitio para pasar
    caja = Caja(200.0, 150.0, 120.0, 0.0, (700.0, 0.0))
    antes = list(reparto.puestas)
    destino = reparto.colocar(caja, cfg)
    assert not destino.por_arriba and destino.entrada != (destino.x, destino.y)
    _comprobar(cfg, mesa, caja, destino, antes)


def test_la_mesa_girada_gira_las_cajas_con_ella():
    mesa = Mesa(-300.0, 200.0, 600.0, 400.0, 320.0, 20.0, giro=30.0)
    r = Reparto(mesa)
    d = r.colocar(Caja(200.0, 120.0, 100.0, 0.0, (700.0, 0.0)), CFG)
    assert d.giro % 90.0 == pytest.approx(30.0)
    x, y, largo, ancho, alto, giro = r.descripcion(0)
    assert (x, y) == pytest.approx((d.x, d.y)) and (largo, ancho, alto) == (200.0, 120.0, 100.0) and giro == pytest.approx(d.giro)
    assert r.ocupacion() == pytest.approx(100.0 * 200.0 * 120.0 / (600.0 * 400.0))


def test_al_cambiar_el_tamano_de_la_mesa_las_cajas_puestas_no_se_mueven():
    reparto = Reparto(Mesa.desde_esquina(-900, 150, 1200, 1000, 320, 20))
    reparto.puestas = [Puesta(100.0, 200.0, 200.0, 200.0, 150.0)]
    antes = reparto.mesa.a_base(100.0, 200.0)
    reparto.cambiar_mesa(Mesa.desde_esquina(-900, 150, -600, 800, 320, 20))   # crece hacia el otro lado de la esquina
    assert reparto.mesa.largo == 600.0
    assert reparto.mesa.a_base(reparto.puestas[0].u, reparto.puestas[0].v) == pytest.approx(antes)


def test_lo_guardado_de_la_mesa_vuelve_y_no_vale_para_otra_mesa(tmp_path):
    mesa = Mesa(-720.0, 150.0, 1020.0, 700.0, 320.0, 20.0)
    puestas = [Puesta(100.0, 90.0, 200.0, 150.0, 120.0)]
    f = tmp_path / "estado_mesa.json"
    assert memoria.cargar(f, mesa) == []                                  # sin fichero, la mesa vacia
    memoria.guardar(f, mesa, puestas)
    assert memoria.cargar(f, replace(mesa, hueco=40.0, junta=30.0)) == puestas   # cambiar holguras no mueve las cajas
    for otra in (replace(mesa, x0=-700.0), replace(mesa, giro=5.0), replace(mesa, ancho=600.0), replace(mesa, z=300.0)):
        with pytest.raises(ValueError, match="ha cambiado"):
            memoria.cargar(f, otra)
    memoria.guardar(f, mesa, [])
    assert memoria.cargar(f, replace(mesa, x0=0.0)) == []                  # vacia, la mesa puede cambiar
    f.write_text("{roto", encoding="utf-8")
    with pytest.raises(ValueError, match="no entiendo"):
        memoria.cargar(f, mesa)


def test_el_signo_del_largo_y_del_ancho_dice_hacia_donde_sigue_la_mesa_desde_la_esquina_que_se_mide():
    m = Mesa.desde_esquina(-175.4, -403.9, -1500.0, 900.0, 17.6, 40.0)
    assert (round(m.x0, 1), round(m.y0, 1), m.largo, m.ancho) == (-1675.4, -403.9, 1500.0, 900.0)
    assert Mesa.desde_esquina(100.0, 200.0, 500.0, 400.0, 0.0, 20.0) == Mesa(100.0, 200.0, 500.0, 400.0, 0.0, 20.0)
    girada = Mesa.desde_esquina(0.0, 0.0, -100.0, -50.0, 0.0, 20.0, giro=90.0)
    assert (round(girada.x0, 1), round(girada.y0, 1)) == (50.0, -100.0)


def test_en_la_mesa_de_la_simulacion_entran_muchas_cajas_de_las_automaticas():
    # medidas como las automaticas de RAPID, al azar; rellenando en filas desde una esquina entraban unas 13
    mesa = Mesa.desde_esquina(-900.0, 150.0, 1200.0, 1000.0, 320.0, 20.0)
    azar = np.random.default_rng(1)
    reparto = Reparto(mesa)
    for _ in range(40):
        largo, ancho = sorted(200.0 * (0.6 + 0.1 * azar.integers(0, 5, 2)), reverse=True)
        try:
            reparto.colocar(Caja(float(largo), float(ancho), float(200 * (0.5 + 0.1 * azar.integers(0, 6))), 0.0, (700.0, 0.0)), CFG)
        except SinSitio:
            break
    assert reparto.colocadas >= 15

