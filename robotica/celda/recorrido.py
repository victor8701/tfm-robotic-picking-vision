"""Recorrido directo del transporte: en planta, de la recogida al hueco de la mesa rodeando solo la base del robot y las cajas ya dejadas.

El viaje va entero a la altura de viaje. Se busca el camino mas corto (grafo de visibilidad y Dijkstra) que:
- no pasa por detras de la base: el eje 1 gira +-180 grados y no puede cruzar esa linea (hay que volver por delante);
- no entra en el circulo de radio `radio` alrededor del eje de la base (si el principio o el final estan mas cerca, hasta su distancia);
- no mete el punto de la pinza en ningun obstaculo (las cajas ya dejadas, engordadas con la caja que se lleva);
- solo gira en puntos a los que el robot llega.
Docs: docs/recorrido_directo.md.
"""
from __future__ import annotations

import heapq
import math

PASOS_CIRCULO = 36      # puntos de giro alrededor de la base (cada 10 grados)

Punto = tuple[float, float]
Rect = tuple[float, float, float, float]      # x1, x2, y1, y2


def poligono(forma) -> list[Punto]:
    """Un obstaculo como poligono convexo antihorario: un rectangulo (x1, x2, y1, y2) o ya una lista de vertices."""
    if len(forma) == 4 and all(isinstance(v, (int, float)) for v in forma):
        x1, x2, y1, y2 = forma
        return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    return list(forma)


def distancia_al_eje(a: Punto, b: Punto) -> float:
    """Lo mas cerca que pasa el segmento a-b del eje de la base (el origen)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0.0 else max(0.0, min(1.0, -(a[0] * dx + a[1] * dy) / l2))
    return math.hypot(a[0] + t * dx, a[1] + t * dy)


def por_detras(a: Punto, b: Punto) -> bool:
    """El segmento a-b toca o cruza la linea de detras de la base (y = 0, x < 0): ahi el eje 1 tendria que pasar de 180 grados."""
    (ax, ay), (bx, by) = a, b
    if ay * by > 0.0:
        return False
    if ay == by:                       # los dos sobre y = 0
        return min(ax, bx) < 0.0
    return ax + (bx - ax) * ay / (ay - by) < 0.0


def cruza(a: Punto, b: Punto, forma, eps: float = 1e-6) -> bool:
    """El segmento a-b entra en el interior del obstaculo (tocar el borde no cuenta)."""
    vertices = poligono(forma)
    t0, t1 = 0.0, 1.0
    for (px, py), (qx, qy) in zip(vertices, vertices[1:] + vertices[:1]):
        largo = math.hypot(qx - px, qy - py)
        if largo == 0.0:
            continue
        nx, ny = -(qy - py) / largo, (qx - px) / largo                 # normal hacia dentro (poligono antihorario)
        valor = nx * (a[0] - px) + ny * (a[1] - py) - eps
        cambio = nx * (b[0] - a[0]) + ny * (b[1] - a[1])
        if abs(cambio) < 1e-12:
            if valor <= 0.0:
                return False
            continue
        corte = -valor / cambio
        if cambio > 0.0:
            t0 = max(t0, corte)
        else:
            t1 = min(t1, corte)
        if t0 > t1:
            return False
    return True


def dentro(p: Punto, forma) -> bool:
    return cruza(p, p, forma)


def camino(inicio: Punto, fin: Punto, radio: float, obstaculos: list, esquinas: list, valido) -> list[Punto] | None:
    """Puntos de inicio a fin (los dos incluidos) por el camino mas corto, o None si no lo hay.

    obstaculos: rectangulos o poligonos convexos en los que no puede entrar el camino. esquinas: los (algo mayores) en cuyos
    vertices se puede girar: la holgura entre unos y otros absorbe lo que el robot recorta al no frenar. valido(x, y): el robot
    llega a ese punto."""
    radio = max(0.0, min(radio, math.hypot(*inicio) - 0.5, math.hypot(*fin) - 0.5))

    def libre(a: Punto, b: Punto) -> bool:
        return (distancia_al_eje(a, b) >= radio - 1e-6 and not por_detras(a, b)
                and not any(cruza(a, b, r) for r in obstaculos))

    if libre(inicio, fin):
        return [inicio, fin]
    giros: list[Punto] = []
    if radio > 0.0:
        rc = radio / math.cos(math.pi / PASOS_CIRCULO)      # asi la cuerda entre dos puntos seguidos no entra en el circulo
        giros += [(rc * math.cos(2.0 * math.pi * k / PASOS_CIRCULO), rc * math.sin(2.0 * math.pi * k / PASOS_CIRCULO))
                  for k in range(PASOS_CIRCULO)]
    for forma in esquinas:
        giros += poligono(forma)
    nodos = [inicio, fin] + [p for p in giros if math.hypot(*p) >= radio - 1e-6
                             and not any(dentro(p, r) for r in obstaculos) and valido(*p)]
    mejor, previo, cola = {0: 0.0}, {}, [(0.0, 0)]
    while cola:
        d, i = heapq.heappop(cola)
        if i == 1:
            break
        if d > mejor[i]:
            continue
        for j, q in enumerate(nodos):
            nd = d + math.dist(nodos[i], q)
            if j != i and nd < mejor.get(j, math.inf) and libre(nodos[i], q):
                mejor[j], previo[j] = nd, i
                heapq.heappush(cola, (nd, j))
    if 1 not in previo:
        return None
    i, indices = 1, [1]
    while i != 0:
        i = previo[i]
        indices.append(i)
    return [nodos[k] for k in reversed(indices)]
