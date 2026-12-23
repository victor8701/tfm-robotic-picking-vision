"""El recorrido directo a la mesa (celda.recorrido): rodea la base y las cajas dejadas, y no frena en los puntos de paso."""
import math
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from celda.ciclo import Celda
from celda.config import cargar
from celda.percepcion import Caja
from celda.planificacion import Mesa, Reparto, Tramo, planificar, _pose
from celda.recorrido import camino, cruza, distancia_al_eje

RAIZ = Path(__file__).resolve().parents[1]
MESA_RAPID = Mesa(x0=-900.0, y0=150.0, largo=1200.0, ancho=1000.0, z=320.0, hueco=40.0)   # los valores de MOD_CajaPinza.mod


def _todo(_x, _y):
    return True


def _largo(puntos):
    return sum(math.dist(a, b) for a, b in zip(puntos, puntos[1:]))


def test_si_no_hay_nada_en_medio_va_recto():
    assert camino((700.0, 0.0), (400.0, 400.0), 300.0, [], [], _todo) == [(700.0, 0.0), (400.0, 400.0)]


def test_rodea_la_zona_de_la_base_sin_entrar_en_ella():
    puntos = camino((700.0, 0.0), (-450.0, 270.0), 300.0, [], [], _todo)
    assert len(puntos) > 2 and puntos[0] == (700.0, 0.0) and puntos[-1] == (-450.0, 270.0)
    assert min(distancia_al_eje(a, b) for a, b in zip(puntos, puntos[1:])) >= 300.0 - 1e-3
    assert _largo(puntos) < 1250.0                       # la tangente y el arco, no un rodeo


def test_nunca_pasa_por_detras_de_la_base():
    # el eje 1 gira +-180 grados: aunque por delante haya que rodear, no vale dar la vuelta por detras (salio «Joint Out of Range»)
    delante = (-60.0, 60.0, 250.0, 700.0)                                     # un obstaculo que tapa el paso por delante
    puntos = camino((700.0, 40.0), (-400.0, 500.0), 300.0, [delante], [delante], _todo)
    assert puntos is None or all(y > 0.0 for _, y in puntos)
    tapiado = (-60.0, 60.0, 250.0, 3000.0)                                    # y si por delante no se puede, no hay camino
    assert camino((700.0, 40.0), (-400.0, 500.0), 300.0, [tapiado], [], _todo) is None


def test_un_destino_mas_cerca_que_el_radio_se_alcanza_igual():
    puntos = camino((700.0, 0.0), (-100.0, 260.0), 300.0, [], [], _todo)
    assert puntos[-1] == (-100.0, 260.0)
    assert min(distancia_al_eje(a, b) for a, b in zip(puntos, puntos[1:])) >= math.hypot(-100.0, 260.0) - 0.6


def test_rodea_un_obstaculo_girando_en_las_esquinas_dadas():
    obstaculo, esquinas = (200.0, 400.0, 100.0, 500.0), (170.0, 430.0, 70.0, 530.0)
    puntos = camino((700.0, 300.0), (0.0, 600.0), 0.0, [obstaculo], [esquinas], _todo)
    assert len(puntos) > 2
    assert not any(cruza(a, b, obstaculo) for a, b in zip(puntos, puntos[1:]))


def test_si_no_hay_camino_lo_dice():
    muro = (-2000.0, 2000.0, 100.0, 200.0)
    assert camino((700.0, 0.0), (0.0, 600.0), 300.0, [muro], [muro], lambda x, y: abs(x) <= 1000.0) is None


def test_solo_se_frena_donde_hace_falta():
    cfg = cargar(RAIZ / "celda" / "config_celda.json")
    caja = Caja(310.0, 210.0, 120.0, 20.0, cfg.centro_recogida)
    reparto = Reparto(MESA_RAPID)
    aprox, transporte, salida = planificar(caja, cfg, reparto.colocar(caja, cfg))
    assert aprox.de_paso == {0}                                          # el punto sobre la caja; antes de bajar si se frena
    assert transporte.de_paso == set(range(len(transporte.puntos) - 2))  # todo menos sobre el hueco y el deposito
    assert salida.de_paso == frozenset()


class _PuenteLento:
    """La brida avanza 10 mm hacia el objetivo cada vez que se le manda uno."""

    def __init__(self):
        self.real = np.array([400.0, 0.0, 600.0])
        self.mandados, self.donde, self.ciclos = [], [], 0

    def estado(self):
        self.ciclos += 1
        q = [0.0, 0.0, 1.0, 0.0]
        return {"estado": "activo", "ciclos": self.ciclos, "real": {"t": self.real.tolist(), "q": q}}

    def objetivo(self, pose):
        self.mandados.append(float(pose.t[0]))
        self.donde.append(float(self.real[0]))
        d = np.asarray(pose.t) - self.real
        n = np.linalg.norm(d)
        self.real = self.real + d * min(1.0, 10.0 / n) if n else self.real
        return {"ok": True}


@pytest.mark.parametrize("de_paso, llega", [(frozenset({0}), False), (frozenset(), True)])
def test_en_un_punto_de_paso_se_manda_el_siguiente_sin_esperar_a_llegar(de_paso, llega):
    cfg = replace(cargar(RAIZ / "celda" / "config_celda.json"), periodo_s=0.0)
    puente = _PuenteLento()
    q = np.array([0.0, 0.0, 1.0, 0.0])
    z = 600.0 - cfg.largo_herramienta_mm
    Celda(cfg, None, puente, None)._seguir(Tramo("x", (_pose(500.0, 0.0, z, q), _pose(600.0, 0.0, z, q)), None, de_paso))
    cambio = puente.mandados.index(600.0)
    donde = puente.donde[cambio]            # donde estaba la brida al mandar el segundo punto
    assert (donde >= 498.0) if llega else (465.0 <= donde <= 480.0), donde
