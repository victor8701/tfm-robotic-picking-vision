"""Planificacion de una caja: tramos de la trayectoria que manda el PC por el puente.

Convencion: la herramienta mira hacia abajo cuando la orientacion es Q_BASE (igual que pStart en
RAPID). El giro de la caja (alrededor de z) gira la pinza; las mordazas cierran sobre el lado corto
(perpendicular al hilo, que va por el lado largo).

Deposito en la mesa (Reparto): tipo tetris, en una capa, con las cajas alineadas con la mesa o giradas 90 grados,
sea cual sea el giro con el que llegaron (la pinza gira en el aire durante el transporte). La mesa puede estar en
cualquier sitio y girada. El transporte va directo (celda.recorrido), rodeando la zona de la base (radio_base), y la
caja entra desde arriba, por encima de las ya dejadas; donde no se llega a esa altura, entra a baja altura en recta
por un lado libre. Docs: docs/reparto_y_llenado.md.

Puntos "de paso" (Tramo.de_paso): el PC no espera a que el robot llegue a ellos del todo antes de mandar el siguiente.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from nucleo.geometria import Pose, a_matriz, multiplicar, normalizar

from .config import GIRO_PUENTE_RAD_S, LIMITE_X_MM, LIMITE_Y_MM, LIMITE_Z_MM, VELOCIDAD_PUENTE_MM_S
from .percepcion import Caja
from .recorrido import camino, cruza, por_detras

Q_BASE = np.array([0.0, 0.0, 1.0, 0.0])  # herramienta hacia abajo (w, x, y, z)


def envolver_giro(grados: float) -> float:
    """Lleva un angulo a [-90, 90). La caja y la pinza son simetricas cada 180 grados."""
    return ((grados + 90.0) % 180.0) - 90.0


def orientacion_pinza(giro_caja_deg: float, eje_pinzado: str, giro_pinza_deg: float = 0.0) -> np.ndarray:
    """Orientacion de la herramienta con las mordazas perpendiculares al lado largo de la caja.

    eje_pinzado: eje local de la herramienta en el que cierran las mordazas ('x' o 'y'). Se
    confirma con el CAD de la pinza. giro_pinza_deg: giro extra de las mordazas (montaje de la pinza), que la
    app del FlexPendant ajusta como giroPinza; con eje 'y', 90 equivale a eje 'x'.
    """
    psi = (giro_caja_deg if eje_pinzado == "y" else giro_caja_deg + 90.0) + giro_pinza_deg
    psi = math.radians(envolver_giro(psi))
    q_giro = np.array([math.cos(psi / 2.0), 0.0, 0.0, math.sin(psi / 2.0)])
    return normalizar(multiplicar(q_giro, Q_BASE))


class NoAgarrable(ValueError):
    """La pinza no puede agarrar esta caja (muy baja o demasiado ancha para la apertura)."""


def altura_agarre(caja: Caja, cfg) -> float:
    """Altura h (mm) del punto de agarre sobre la base de la caja, y comprobacion de que la pinza puede cogerla.

    Modo 'porcentaje': h = alto * agarre_porcentaje / 100 (50 = el centro). Modo 'tapa': h = alto - agarre_hundimiento
    (los dedos cierran siempre a esa distancia bajo la tapa, que es lo que mejor mide una camara). Despues h no baja
    de agarre_minimo (los dedos sobresalen por debajo del TCP y no deben tocar la cinta ni la mesa) ni sube de alto.
    NoAgarrable si la caja es mas baja que solape_minimo, si agarre_minimo deja el punto por encima de la tapa o si
    el lado que cierran las mordazas (el ancho) no cabe en la apertura (apertura_pinza = 0: sin comprobar).
    """
    if cfg.cuerda_altura is not None:
        # Cuerda en el centro de la tapa: los dedos cierran sobre ella, asi que ni el solape con la pared ni la apertura
        # respecto al ancho de la caja cuentan. La altura puede quedar por encima de la tapa.
        h = caja.alto + cfg.cuerda_altura
        if h < cfg.agarre_minimo:
            raise NoAgarrable(f"la cuerda queda a {h:g} mm de la base y los dedos necesitan al menos {cfg.agarre_minimo:g} mm "
                              "(agarreMinimo) para no tocar la cinta o la mesa")
        return h
    if caja.alto < cfg.solape_minimo:
        raise NoAgarrable(f"la caja mide {caja.alto:g} mm de alto y el dedo necesita tocar al menos "
                          f"{cfg.solape_minimo:g} mm de pared (solapeMinimo)")
    if cfg.apertura_pinza > 0.0 and caja.ancho > cfg.apertura_pinza:
        raise NoAgarrable(f"el lado que agarra la pinza mide {caja.ancho:g} mm y la pinza abre {cfg.apertura_pinza:g} mm "
                          "(aperturaPinza)")
    if cfg.agarre_modo == "tapa":
        h = caja.alto - cfg.agarre_hundimiento
    else:
        h = caja.alto * cfg.agarre_porcentaje / 100.0
    h = max(h, cfg.agarre_minimo)
    if h > caja.alto:
        raise NoAgarrable(f"el agarre mas bajo posible ({cfg.agarre_minimo:g} mm, agarreMinimo) queda por encima de la "
                          f"tapa de la caja ({caja.alto:g} mm)")
    return h


@dataclass(frozen=True)
class Tramo:
    nombre: str
    puntos: tuple[Pose, ...]
    accion_final: str | None  # 'cerrar' | 'abrir' | 'fin_caja' | None
    de_paso: frozenset[int] = frozenset()     # indices de los puntos por los que se pasa sin frenar


def _pose(x: float, y: float, z: float, q: np.ndarray) -> Pose:
    return Pose.crear(t=(x, y, z), q=q)


@dataclass(frozen=True)
class Mesa:
    """Zona de la mesa donde se depositan las cajas (mm, en la base del robot). Puede estar en cualquier sitio y girada.

    (x0, y0) es una esquina; desde ella la zona se extiende `largo` en la direccion `giro` (grados, antihorario desde x) y `ancho`
    en la perpendicular (con giro 0: largo en +x y ancho en +y). z es la superficie. (u, v) son las coordenadas sobre la mesa, a lo
    largo y a lo ancho desde esa esquina. hueco: lo que necesitan las mordazas por fuera de las caras que agarran; junta:
    separacion entre cajas, y con el borde, en el resto; ancho_dedo: lo ancha que es cada mordaza a lo largo de la cara (0 = toda
    la cara). Las pone la app del FlexPendant (PERS mesa* y anchoDedo de RAPID)."""
    x0: float
    y0: float
    largo: float
    ancho: float
    z: float
    hueco: float
    giro: float = 0.0
    junta: float = 15.0
    ancho_dedo: float = 0.0

    @classmethod
    def desde_esquina(cls, x, y, largo, ancho, z, hueco, giro=0.0, junta=15.0, ancho_dedo=0.0) -> "Mesa":
        """La mesa a partir de la esquina que se mide en la celda (mesaX0, mesaY0 de la app) y del sentido en el que sigue:
        un largo positivo crece hacia +x y uno negativo hacia -x; el ancho, igual en y (con giro 0)."""
        c, s = math.cos(math.radians(giro)), math.sin(math.radians(giro))
        du, dv = max(-largo, 0.0), max(-ancho, 0.0)
        return cls(x - du * c + dv * s, y - du * s - dv * c, abs(largo), abs(ancho), z, hueco, giro, junta, ancho_dedo)

    def a_base(self, u, v):
        """(x, y) en la base de un punto de la mesa. Vale con numeros y con matrices de numpy."""
        c, s = math.cos(math.radians(self.giro)), math.sin(math.radians(self.giro))
        return self.x0 + u * c - v * s, self.y0 + u * s + v * c

    def de_base(self, x: float, y: float) -> tuple[float, float]:
        c, s = math.cos(math.radians(self.giro)), math.sin(math.radians(self.giro))
        dx, dy = x - self.x0, y - self.y0
        return dx * c + dy * s, -dx * s + dy * c

    def contorno(self, u1: float, u2: float, v1: float, v2: float) -> list[tuple[float, float]]:
        """Un rectangulo de la mesa como poligono antihorario en la base."""
        return [self.a_base(u, v) for u, v in ((u1, v1), (u2, v1), (u2, v2), (u1, v2))]


@dataclass(frozen=True)
class Puesta:
    """Una caja dejada en la mesa: centro y lados en las coordenadas de la mesa (alineada con ella) y su alto."""
    u: float
    v: float
    du: float
    dv: float
    alto: float


@dataclass(frozen=True)
class Destino:
    """Donde se deja una caja y como se llega: centro (x, y) en la base, giro de su lado largo, altura a la que viaja la pinza,
    camino en planta desde la recogida (sin ella) hasta `entrada`, desde donde va en recta, a la misma altura, hasta quedar sobre
    el centro (entrada = centro si baja en vertical desde arriba) y la altura de la caja mas alta de la mesa (incluida esta)."""
    x: float
    y: float
    z_mesa: float
    giro: float
    z_viaje: float
    entrada: tuple[float, float]
    camino: tuple[tuple[float, float], ...]
    alto_libre: float
    puesta: Puesta
    por_arriba: bool = True


class SinSitio(ValueError):
    """La caja no cabe en lo que queda de la zona de la mesa (o no queda nada a lo que el robot llegue).

    causa: 'llena' (la mesa se ha llenado), 'tamano' (la caja no cabe ni en la mesa vacia), 'altura' (la altura de deposito queda fuera de lo
    que admite el puente), 'alcance' (ningun punto de la mesa cumple los limites de alcance, del EGM o del espacio del puente) o 'camino'
    (hay puntos a los que se llega, pero ninguno con camino libre). resumen: la causa en una frase corta y sin acentos (la app de RAPID solo
    guarda los 70 primeros caracteres del motivo, asi que va lo primero); detalle: lo que hay que cambiar."""

    def __init__(self, mensaje: str, causa: str = "llena", resumen: str = "", detalle: str = ""):
        super().__init__(mensaje)
        self.causa = causa
        self.resumen = resumen or mensaje
        self.detalle = detalle


PASO_BUSQUEDA_MM = 10.0       # rejilla de posiciones que se prueban (ademas de las pegadas a las cajas ya dejadas)
HOLGURA_MM = 10.0             # distancia minima en planta entre la caja que viaja y las dejadas (como mucho media junta)
HOLGURA_ALTURA_MM = 30.0      # al entrar desde arriba, lo que pasa la base de la caja por encima de la mas alta
ENTRADAS_MM = (150.0, 100.0, 60.0)   # al entrar de lado, lo que va en recta hasta quedar sobre el hueco (de mas a menos)
INTENTOS_RUTA = 150           # sitios a los que se busca camino antes de darse por vencido
# Como se elige el sitio. No se sabe que cajas vendran: a cada sitio posible se le pone nota por lo que toca (bordes, otras cajas, zona
# a la que no se llega), por lo lejos que esta (lo cercano se alcanza siempre y desde mas alturas) y por el hueco que deja para cajas de
# referencia. Los pesos salen de probar 120 tandas al azar hasta llenar: entran un 30 % mas que rellenando en filas desde una esquina.
REJILLA_MM = 10.0             # celda de la rejilla con la que se puntua
ANILLO = 3                    # celdas alrededor de la caja en las que se mira con que toca
PESO_LEJOS = 0.5
PESO_LIBRE = 1.0
SITIOS_PUNTUADOS = 40         # a los que se les mira el hueco que dejan
CAJAS_REFERENCIA = ((120, 100), (200, 160), (300, 200), (400, 300))
# La caja gira mientras sale de la recogida: recorre a lo sumo (angulo x velocidad / velocidad de giro) mm, mas el retraso.
RETRASO_MM = 40.0


# Alcance del brazo de un GoFa CRB 15000-5/0,95 con la pinza hacia abajo. La articulacion 5 queda 80 mm mas cerca del eje 1 y 101 mm
# mas alta que la brida, y de la articulacion 2 (a 265 mm de la base) a la 5 hay como mucho 926 mm, con el brazo estirado. Casi
# estirado, el EGM para el programa («close to singularity»: visto el 23-dic a 916 mm). Hasta 900 el codo queda doblado unos 27 grados.
CODO_Z_MM, MUNECA_DENTRO_MM, MUNECA_ARRIBA_MM, CODO_MAX_MM = 265.0, 80.0, 101.0, 900.0


def z_sin_singularidad(cfg, x, y):
    """La z mas alta del TCP a la que el brazo no queda casi estirado sobre (x, y). Vale con numeros y con matrices de numpy."""
    r = np.hypot(x, y) - MUNECA_DENTRO_MM
    return CODO_Z_MM + np.sqrt(np.maximum(CODO_MAX_MM ** 2 - r ** 2, 0.0)) - MUNECA_ARRIBA_MM - cfg.largo_herramienta_mm


def alcanzable_xy(cfg, x, y, z: float):
    """Lo mismo que validar_puntos (menos el suelo) para muchos puntos del TCP a la vez, con la pinza hacia abajo."""
    zb = z + cfg.largo_herramienta_mm
    x0, y0, z0 = cfg.ventana_inicio
    return ((x >= LIMITE_X_MM[0]) & (x <= LIMITE_X_MM[1]) & (y >= LIMITE_Y_MM[0]) & (y <= LIMITE_Y_MM[1])
            & bool(LIMITE_Z_MM[0] <= zb <= LIMITE_Z_MM[1] and abs(z - z0) <= cfg.ventana_semiancho)
            & (np.abs(x - x0) <= cfg.ventana_semiancho) & (np.abs(y - y0) <= cfg.ventana_semiancho)
            & (np.sqrt((x - x0) ** 2 + (y - y0) ** 2 + (z - z0) ** 2) <= cfg.desviacion_egm_max - 1.0)
            & (np.hypot(x, y) <= cfg.alcance_max) & (z <= z_sin_singularidad(cfg, x, y) + 1e-6))


class Reparto:
    """Coloca las cajas en la mesa segun llegan, tipo tetris, en una sola capa.

    Cada caja, alineada con la mesa o girada 90 grados, va al sitio libre que mas cosas deja sitio para las siguientes (ver
    REJILLA_MM y compania), sin un orden fijo, dejando `junta` con las demas y con el borde, y sitio (`hueco`) para las dos
    mordazas. Solo valen sitios a los que el robot llega: entrando desde arriba, por encima de lo ya dejado, o, si a esa altura no
    llega, a baja altura entrando en recta por un lado libre. Si no cabe, SinSitio y el reparto no cambia."""

    def __init__(self, mesa: Mesa):
        self.mesa = mesa
        self.puestas: list[Puesta] = []

    @property
    def colocadas(self) -> int:
        return len(self.puestas)

    def copia(self) -> "Reparto":
        otro = Reparto(self.mesa)
        otro.puestas = list(self.puestas)
        return otro

    def cambiar_mesa(self, mesa: Mesa) -> None:
        """Otra zona (se ha cambiado su tamano durante la tanda): las cajas ya puestas siguen en el mismo sitio de la base."""
        def mover(p: Puesta) -> Puesta:
            u, v = mesa.de_base(*self.mesa.a_base(p.u, p.v))
            return replace(p, u=u, v=v)
        self.puestas = [mover(p) for p in self.puestas]
        self.mesa = mesa

    def ocupacion(self) -> float:
        """Tanto por ciento de la superficie de la mesa que tapan las cajas."""
        return 100.0 * sum(p.du * p.dv for p in self.puestas) / (self.mesa.largo * self.mesa.ancho)

    def descripcion(self, k: int) -> tuple[float, float, float, float, float, float]:
        """La caja k (desde 0) para la app: x, y (centro, base), largo, ancho, alto y giro del lado largo."""
        p = self.puestas[k]
        x, y = self.mesa.a_base(p.u, p.v)
        girada = p.dv > p.du
        return x, y, max(p.du, p.dv), min(p.du, p.dv), p.alto, envolver_giro(self.mesa.giro + (90.0 if girada else 0.0))

    # ------------------------------------------------------------ sitios libres
    def _candidatos(self, caja: Caja, cfg, puestas: list[Puesta]):
        """Los sitios en los que la caja cabe y a los que el robot llega: matrices u, v, du, dv (una fila por sitio)."""
        m = self.mesa
        salida = []
        z_dep = m.z + altura_agarre(caja, cfg) + cfg.holgura_suelta
        for girada in (False, True):
            du, dv = (caja.ancho, caja.largo) if girada else (caja.largo, caja.ancho)
            # las mordazas agarran por las caras largas: las de v sin girar, las de u girada
            borde_u = max(m.junta, m.hueco) if girada else m.junta
            borde_v = m.junta if girada else max(m.junta, m.hueco)
            ejes = []
            for lado, borde, total, eje in ((du, borde_u, m.largo, "u"), (dv, borde_v, m.ancho, "v")):
                lo, hi = lado / 2.0 + borde, total - lado / 2.0 - borde
                if hi < lo - 1e-6:
                    ejes = None
                    break
                valores = [np.arange(lo, hi + 1e-6, PASO_BUSQUEDA_MM), np.array([hi])]
                for p in puestas:                          # pegada o alineada con las ya dejadas
                    c, d = (p.u, p.du) if eje == "u" else (p.v, p.dv)
                    valores.append(np.array([c + d / 2 + s + lado / 2 for s in (m.junta, m.hueco)]
                                            + [c - d / 2 - s - lado / 2 for s in (m.junta, m.hueco)]
                                            + [c - d / 2 + lado / 2, c + d / 2 - lado / 2]))
                todos = np.unique(np.round(np.concatenate(valores), 3))
                ejes.append(todos[(todos >= lo - 1e-6) & (todos <= hi + 1e-6)])
            if ejes is None:
                continue
            u, v = (a.ravel() for a in np.meshgrid(ejes[0], ejes[1]))
            vale = alcanzable_xy(cfg, *m.a_base(u, v), z_dep)
            largo_cara = dv if girada else du
            dedo = min(m.ancho_dedo, largo_cara) if m.ancho_dedo > 0.0 else largo_cara
            for p in puestas:
                su = np.maximum(p.u - p.du / 2 - (u + du / 2), (u - du / 2) - (p.u + p.du / 2))     # separacion en u
                sv = np.maximum(p.v - p.dv / 2 - (v + dv / 2), (v - dv / 2) - (p.v + p.dv / 2))
                vale &= (su >= m.junta - 1e-6) | (sv >= m.junta - 1e-6)
                a, b, ca, cb, pa, pda, pb, pdb = ((v, u, dv, du, p.v, p.dv, p.u, p.du) if girada
                                                  else (u, v, du, dv, p.u, p.du, p.v, p.dv))
                # a: a lo largo de la cara agarrada; b: hacia donde salen las mordazas
                frente = (a - dedo / 2 < pa + pda / 2 - 1e-6) & (a + dedo / 2 > pa - pda / 2 + 1e-6)
                antes = (b - cb / 2 - m.hueco < pb + pdb / 2 - 1e-6) & (b - cb / 2 > pb - pdb / 2 + 1e-6)
                despues = (b + cb / 2 < pb + pdb / 2 - 1e-6) & (b + cb / 2 + m.hueco > pb - pdb / 2 + 1e-6)
                vale &= ~(frente & (antes | despues))
            n = int(vale.sum())
            if n:
                salida.append((u[vale], v[vale], np.full(n, du), np.full(n, dv)))
        if not salida:
            return None
        return tuple(np.concatenate([s[i] for s in salida]) for i in range(4))

    # ------------------------------------------------------------ cual de los sitios libres
    def _rejilla(self, caja: Caja, cfg):
        """La mesa en celdas: (ocupado, alcanzable). Ocupado: el borde y cada caja dejada con su separacion."""
        m = self.mesa
        nu, nv = max(int(m.largo / REJILLA_MM), 1), max(int(m.ancho / REJILLA_MM), 1)
        u, v = np.meshgrid((np.arange(nu) + 0.5) * REJILLA_MM, (np.arange(nv) + 0.5) * REJILLA_MM, indexing="ij")
        alcanzable = alcanzable_xy(cfg, *m.a_base(u, v), m.z + 100.0 + cfg.margen_aproximacion)
        ocupado = np.zeros((nu, nv), dtype=bool)
        b = int(math.ceil(m.junta / REJILLA_MM))
        if b:
            ocupado[:b] = ocupado[-b:] = True
            ocupado[:, :b] = ocupado[:, -b:] = True
        for p in self.puestas:
            self._ocupar(ocupado, p)
        return ocupado, alcanzable

    def _ocupar(self, ocupado, p: Puesta) -> None:
        m = self.mesa
        girada = p.dv > p.du
        gu = max(m.junta, m.hueco) if girada else m.junta          # las mordazas salen por las caras largas
        gv = m.junta if girada else max(m.junta, m.hueco)
        a, b, c, d = (max(int(math.floor(x / REJILLA_MM + 0.5)), 0) for x in (
            p.u - p.du / 2 - gu, p.u + p.du / 2 + gu, p.v - p.dv / 2 - gv, p.v + p.dv / 2 + gv))
        ocupado[a:b, c:d] = True

    def _hueco_que_deja(self, ocupado, alcanzable) -> float:
        """En cuantos sitios cabrian todavia las cajas de referencia."""
        total = np.pad(ocupado, 1, constant_values=True).cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32)
        sitios = 0
        for largo, ancho in CAJAS_REFERENCIA:
            for lu, lv in ((largo, ancho), (ancho, largo)):
                p, q = int(lu / REJILLA_MM), int(lv / REJILLA_MM)
                dentro = total[p:-1, q:-1] - total[:-p - 1, q:-1] - total[p:-1, :-q - 1] + total[:-p - 1, :-q - 1]
                h, g = dentro.shape
                sitios += int(((dentro == 0) & alcanzable[p // 2:p // 2 + h, q // 2:q // 2 + g]).sum())
        return sitios / 2000.0

    def _preferencia(self, caja: Caja, cfg, c) -> list[int]:
        """Los candidatos, del que mas conviene al que menos."""
        u, v, du, dv = c
        ocupado, alcanzable = self._rejilla(caja, cfg)
        nu, nv = ocupado.shape
        r = ANILLO
        muro = np.pad(ocupado | ~alcanzable, r + 1, constant_values=True).cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32)
        i = np.clip(np.ceil(du / REJILLA_MM - 1e-6).astype(int), 1, nu)
        j = np.clip(np.ceil(dv / REJILLA_MM - 1e-6).astype(int), 1, nv)
        a = np.clip(np.round((u - du / 2) / REJILLA_MM).astype(int), 0, nu - i)
        b = np.clip(np.round((v - dv / 2) / REJILLA_MM).astype(int), 0, nv - j)

        def suma(a0, a1, b0, b1):
            return muro[a1, b1] - muro[a0, b1] - muro[a1, b0] + muro[a0, b0]

        toca = (suma(a, a + i + 2 * r, b, b + j + 2 * r) - suma(a + r, a + r + i, b + r, b + r + j)) / ((i + 2 * r) * (j + 2 * r) - i * j)
        nota = toca + PESO_LEJOS * np.hypot(*self.mesa.a_base(u, v)) / cfg.alcance_max
        orden = [int(k) for k in np.argsort(-nota, kind="stable")]
        mejores: list[int] = []                    # los primeros que no sean casi el mismo sitio
        for k in orden:
            if all(abs(u[k] - u[e]) > 45.0 or abs(v[k] - v[e]) > 45.0 or du[k] != du[e] for e in mejores):
                mejores.append(k)
                if len(mejores) >= SITIOS_PUNTUADOS:
                    break
        final = {}
        for k in mejores:
            con_ella = ocupado.copy()
            self._ocupar(con_ella, Puesta(float(u[k]), float(v[k]), float(du[k]), float(dv[k]), caja.alto))
            final[k] = 0.9 * nota[k] + PESO_LIBRE * self._hueco_que_deja(con_ella, alcanzable)
        vistos = set(mejores)
        return sorted(mejores, key=lambda k: -final[k]) + [k for k in orden if k not in vistos]

    def colocar(self, caja: Caja, cfg) -> Destino:
        inicio = caja.centro if caja.centro is not None else cfg.centro_recogida
        c = self._candidatos(caja, cfg, self.puestas)
        if c is not None:
            fallidos: list[tuple[float, float]] = []
            for i in self._preferencia(caja, cfg, c):
                u, v, du, dv = (float(a[i]) for a in c)
                if any(abs(u - a) < 35.0 and abs(v - b) < 35.0 for a, b in fallidos):
                    continue                          # pegado a uno sin camino: se salta
                destino = _ruta(caja, cfg, self.mesa, Puesta(u, v, du, dv, caja.alto), self.puestas, inicio)
                if destino is not None:
                    self.puestas.append(destino.puesta)
                    return destino
                fallidos.append((u, v))
                if len(fallidos) >= INTENTOS_RUTA:
                    break
        m = self.mesa
        causa, resumen, detalle = self.diagnostico(caja, cfg)
        raise SinSitio(f"no hay sitio en la mesa para una caja de {caja.largo:g} x {caja.ancho:g} x {caja.alto:g} mm "
                       f"(llevan {self.colocadas} cajas; zona de {m.largo:g} x {m.ancho:g} mm, hueco {m.hueco:g} mm): {resumen}. {detalle}",
                       causa, resumen, detalle)

    def diagnostico(self, caja: Caja, cfg) -> tuple[str, str, str]:
        """Por que no hay sitio para esta caja: (causa, resumen, detalle) de SinSitio. Se mira la mesa VACIA: si la caja no cabe ni asi, o
        no hay ningun punto al que el robot llegue, es la mesa (su tamano, su altura o su sitio) y no que este llena."""
        m = self.mesa
        h = altura_agarre(caja, cfg)
        z_dep = m.z + h + cfg.holgura_suelta
        # 1. tamano: con la junta del borde y el hueco de las mordazas, la caja tiene que caber en la zona en alguna orientacion
        orientaciones, justo = [], None
        for girada in (False, True):
            du, dv = (caja.ancho, caja.largo) if girada else (caja.largo, caja.ancho)
            borde_u = max(m.junta, m.hueco) if girada else m.junta
            borde_v = m.junta if girada else max(m.junta, m.hueco)
            nu, nv = du + 2 * borde_u, dv + 2 * borde_v
            if nu <= m.largo + 1e-6 and nv <= m.ancho + 1e-6:
                orientaciones.append((du, dv, borde_u, borde_v))
            else:
                falta = max(nu - m.largo, 0.0) + max(nv - m.ancho, 0.0)
                if justo is None or falta < justo[0]:
                    justo = (falta, nu, nv)
        if not orientaciones:
            _, nu, nv = justo
            return ("tamano", f"La caja no cabe en la zona de la mesa ({m.largo:g} x {m.ancho:g} mm)",
                    f"Con la junta ({m.junta:g} mm) y el hueco de las mordazas ({m.hueco:g} mm) necesita {nu:g} x {nv:g} mm. Agranda la "
                    "zona (largo y ancho de la mesa) o reduce el hueco o la junta.")
        # 2. alcance: los sitios de la mesa vacia a los que llega el robot (los mismos limites que usa el reparto)
        xs, ys = [], []
        for du, dv, borde_u, borde_v in orientaciones:
            u = np.append(np.arange(du / 2 + borde_u, m.largo - du / 2 - borde_u + 1e-6, PASO_BUSQUEDA_MM), m.largo - du / 2 - borde_u)
            v = np.append(np.arange(dv / 2 + borde_v, m.ancho - dv / 2 - borde_v + 1e-6, PASO_BUSQUEDA_MM), m.ancho - dv / 2 - borde_v)
            x, y = m.a_base(*(a.ravel() for a in np.meshgrid(u, v)))
            xs.append(x)
            ys.append(y)
        x, y = np.concatenate(xs), np.concatenate(ys)
        x0, y0, z0 = cfg.ventana_inicio
        # z del TCP que admite el robot: la brida dentro del espacio del puente, la ventana del EGM y el suelo del TCP; arriba, ademas, el
        # TCP sube margenAproximacion sobre el punto de soltar para viajar (por eso la mesa no puede estar tan alta como el punto)
        techo = min(LIMITE_Z_MM[1] - cfg.largo_herramienta_mm, z0 + cfg.ventana_semiancho) - cfg.margen_aproximacion
        if not max(LIMITE_Z_MM[0] - cfg.largo_herramienta_mm, z0 - cfg.ventana_semiancho, suelo_tcp(cfg)) - 1e-6 <= z_dep <= techo + 1e-6:
            extra = h + cfg.holgura_suelta
            suelo = max(LIMITE_Z_MM[0] - cfg.largo_herramienta_mm, z0 - cfg.ventana_semiancho, cfg.z_minima)    # no depende de mesaZ
            return ("altura", f"Altura de la mesa fuera de rango (el TCP iria a z = {z_dep:g} mm)",
                    f"Con esta caja (agarre a {h:g} mm, holgura al soltar {cfg.holgura_suelta:g} mm) la superficie de la mesa (mesaZ, desde el "
                    f"plano de la base) tiene que estar entre {suelo - extra:g} y {techo - extra:g} mm; ahora es {m.z:g} mm. Lo limitan el "
                    f"espacio del puente (brida entre {LIMITE_Z_MM[0]:g} y {LIMITE_Z_MM[1]:g} mm), la ventana vertical del EGM "
                    f"(+-{cfg.ventana_semiancho:g} mm sobre seguroZ = {z0:g}), el suelo del TCP y el margen de aproximacion.")
        # la caja, de alta: para llevarla, la pinza sube su alto mas el margen por encima de la cinta y de la mesa
        alto_max = LIMITE_Z_MM[1] - cfg.largo_herramienta_mm - cfg.margen_aproximacion - max(cfg.z_cinta, m.z)
        if caja.alto > alto_max + 1e-6:
            return ("altura", f"Caja demasiado alta: {caja.alto:g} mm (maximo {alto_max:g} mm)",
                    f"Para llevarla la brida subiria por encima de {LIMITE_Z_MM[1]:g} mm, el techo del espacio del puente (espacio_mm).")
        if not alcanzable_xy(cfg, x, y, z_dep).any():
            radio = np.hypot(x, y)
            lejos_egm = np.sqrt((x - x0) ** 2 + (y - y0) ** 2 + (z_dep - z0) ** 2)
            reglas = (
                (radio <= cfg.alcance_max,
                 f"Mesa fuera de alcance: lo mas cercano, a {radio.min():.0f} mm de la base (max {cfg.alcance_max:g})",
                 "Acerca la mesa a la base (su esquina x, y) o sube alcanceMax si el robot llega mas lejos."),
                (lejos_egm <= cfg.desviacion_egm_max - 1.0,
                 f"Mesa fuera del limite del EGM: a {lejos_egm.min():.0f} mm del punto de espera (max {cfg.desviacion_egm_max - 1.0:g})",
                 "Acerca la mesa al punto de espera (seguroX, seguroY, seguroZ) o sube egmMaxPos."),
                ((np.abs(x - x0) <= cfg.ventana_semiancho) & (np.abs(y - y0) <= cfg.ventana_semiancho),
                 "Mesa fuera de la ventana del EGM alrededor del punto de espera",
                 f"Acerca la mesa al punto de espera: a menos de {cfg.ventana_semiancho:g} mm en x e y."),
                ((x >= LIMITE_X_MM[0]) & (x <= LIMITE_X_MM[1]) & (y >= LIMITE_Y_MM[0]) & (y <= LIMITE_Y_MM[1]),
                 "Mesa fuera del espacio del puente",
                 f"El puente solo admite x de {LIMITE_X_MM[0]:g} a {LIMITE_X_MM[1]:g} mm e y de {LIMITE_Y_MM[0]:g} a {LIMITE_Y_MM[1]:g} mm."))
            for vale, resumen, detalle in reglas:
                if not vale.any():
                    return ("alcance", resumen, detalle)
            return ("alcance", "Ningun punto de la mesa cumple a la vez todos los limites",
                    "Cada limite se cumple en alguna parte de la mesa, pero no a la vez en el mismo sitio: acerca la mesa a la base y al punto de espera.")
        # 3. hay sitios a los que se llega
        if self.puestas:
            return ("llena", "Mesa llena", f"Caben {self.colocadas} {'caja' if self.colocadas == 1 else 'cajas'} ({self.ocupacion():.0f} % de la superficie) y no cabe otra como esta.")
        return ("camino", "Sin camino libre hasta ningun sitio alcanzable de la mesa",
                f"Mira la zona que se rodea alrededor de la base (radio_base, {cfg.radio_base:g} mm) y si la mesa esta junto a ella; prueba a "
                "mover la mesa. Si la mesa esta alta, puede que el brazo quedara casi estirado: bajala.")


def _ruta(caja: Caja, cfg, mesa: Mesa, puesta: Puesta, puestas: list[Puesta], inicio) -> Destino | None:
    """Como llevar la caja a ese sitio: desde arriba, por encima de las dejadas; si no se puede, a baja altura por un lado libre.
    None si no hay manera."""
    h = altura_agarre(caja, cfg)
    girada = puesta.dv > puesta.du + 1e-9
    giro = envolver_giro(mesa.giro + (90.0 if girada else 0.0))
    q = orientacion_pinza(giro, cfg.eje_pinzado, cfg.giro_pinza)
    x, y = mesa.a_base(puesta.u, puesta.v)
    x, y = float(x), float(y)
    z_dep = mesa.z + h + cfg.holgura_suelta       # holgura_suelta: la caja se suelta unos mm por encima de la superficie
    z_bajo = max(cfg.z_cinta + max(caja.alto, h) + cfg.margen_aproximacion, z_dep + cfg.margen_aproximacion)
    mas_alta = max((p.alto for p in puestas), default=0.0)
    alto_libre = max(mas_alta, caja.alto)
    z_salida = max(cfg.z_seguro, mesa.z + alto_libre + cfg.margen_aproximacion)
    z_arriba = max(z_bajo, mesa.z + mas_alta + HOLGURA_ALTURA_MM + h) if puestas else z_bajo
    holgura = min(HOLGURA_MM, mesa.junta / 2.0)
    girando_hasta = (math.radians(abs(envolver_giro(giro - caja.giro_deg))) * VELOCIDAD_PUENTE_MM_S / GIRO_PUENTE_RAD_S
                     + RETRASO_MM)

    def valido_a(z: float):
        def valido(px: float, py: float) -> bool:
            return bool(alcanzable_xy(cfg, px, py, z))
        return valido

    def probar(z_viaje: float, entrada: tuple[float, float], obstaculos, esquinas, por_arriba: bool) -> Destino | None:
        try:
            validar_puntos([Tramo("destino", (_pose(*entrada, z_viaje, q), _pose(x, y, z_viaje, q), _pose(x, y, z_dep, q),
                                              _pose(x, y, z_salida, q)), None)], cfg)
        except ValueError:
            return None
        if any(z_viaje > z_sin_singularidad(cfg, px, py) for px, py in (entrada, (x, y))) or por_detras(entrada, (x, y)):
            return None
        puntos = camino(inicio, entrada, cfg.radio_base, obstaculos, esquinas, valido_a(z_viaje))
        if puntos is None:
            return None
        return Destino(x, y, mesa.z, giro, z_viaje, entrada, tuple(puntos[1:]), alto_libre, puesta, por_arriba)

    arriba = probar(z_arriba, (x, y), [], [], True)
    if arriba is not None:
        return arriba
    # de lado, a baja altura: las cajas cuya tapa queda por encima de la base de la que viaja son obstaculos
    mia_u, mia_v = puesta.du / 2.0 + holgura, puesta.dv / 2.0 + holgura
    obstaculos, esquinas = [], []
    for p in puestas:
        if z_bajo - h >= mesa.z + p.alto + holgura:
            continue
        mu, mv = mia_u, mia_v
        r = mesa.contorno(p.u - p.du / 2 - mu, p.u + p.du / 2 + mu, p.v - p.dv / 2 - mv, p.v + p.dv / 2 + mv)
        if min(math.dist(inicio, vertice) for vertice in r) < girando_hasta:      # aun girando: ocupa hasta su diagonal
            mu = mv = math.hypot(caja.largo, caja.ancho) / 2.0 + holgura
        obstaculos.append(mesa.contorno(p.u - p.du / 2 - mu, p.u + p.du / 2 + mu, p.v - p.dv / 2 - mv, p.v + p.dv / 2 + mv))
        e = cfg.tolerancia_paso
        esquinas.append(mesa.contorno(p.u - p.du / 2 - mu - e, p.u + p.du / 2 + mu + e, p.v - p.dv / 2 - mv - e,
                                      p.v + p.dv / 2 + mv + e))
    finales = [mesa.contorno(p.u - p.du / 2 - mia_u, p.u + p.du / 2 + mia_u, p.v - p.dv / 2 - mia_v, p.v + p.dv / 2 + mia_v)
               for p in puestas if z_bajo - h < mesa.z + p.alto + holgura]
    lados = [mesa.a_base(puesta.u + du * s, puesta.v + dv * s) + (s,)
             for du, dv in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)) for s in ENTRADAS_MM]
    for px, py, _ in sorted(lados, key=lambda e: (-e[2], math.dist((e[0], e[1]), inicio))):
        entrada = (float(px), float(py))
        if any(cruza(entrada, (x, y), r) for r in finales):
            continue
        destino = probar(z_bajo, entrada, obstaculos, esquinas, False)
        if destino is not None:
            return destino
    return None


def planificar(caja: Caja, cfg, destino: Destino | None = None) -> list[Tramo]:
    """Tres tramos por caja: aproximacion y agarre, transporte y deposito, salida.

    Alturas: la caja descansa en la cinta a z_cinta. El agarre es a la altura h sobre su base (altura_agarre: el
    centro con la configuracion por defecto). Sobre la caja hay un margen de aproximacion.

    La salida sube hasta dejar la pinza por encima de la caja ya depositada (techo de la caja mas el
    margen), no solo hasta z_seguro: el TCP agarra a media altura, y con la mesa mas alta que la cinta
    z_seguro quedaba por debajo del techo de la caja (65 mm sobre el centro, techo a 100 mm).
    """
    xc, yc = caja.centro if caja.centro is not None else cfg.centro_recogida
    xm, ym = cfg.mesa
    q = orientacion_pinza(caja.giro_deg, cfg.eje_pinzado, cfg.giro_pinza)
    h = altura_agarre(caja, cfg)
    z_agarre = cfg.z_cinta + h
    z_aprox = cfg.z_cinta + max(caja.alto, h) + cfg.margen_aproximacion   # con cuerda, h puede quedar por encima de la tapa
    z_deposito = cfg.z_mesa + h + cfg.holgura_suelta
    z_seg = cfg.z_seguro
    z_salida = max(z_seg, cfg.z_mesa + caja.alto + cfg.margen_aproximacion)
    if destino is not None:
        return _planificar_en_mesa(caja, cfg, destino, (xc, yc), q, z_agarre, z_aprox)
    return [
        Tramo("aproximacion",
              (_pose(xc, yc, z_seg, q), _pose(xc, yc, z_aprox, q), _pose(xc, yc, z_agarre, q)),
              "cerrar"),
        Tramo("transporte",
              tuple([_pose(xc, yc, z_aprox, q)]
                    + ([_pose(cfg.via_transporte[0], cfg.via_transporte[1], z_aprox, q)]
                       if cfg.via_transporte is not None else [])
                    + [_pose(xm, ym, z_aprox, q), _pose(xm, ym, z_deposito, q)]),
              "abrir"),
        Tramo("salida", (_pose(xm, ym, z_salida, q),), "fin_caja"),
    ]


def _planificar_en_mesa(caja, cfg, d: Destino, centro, q, z_agarre, z_aprox) -> list[Tramo]:
    """Los tres tramos con el deposito en un sitio de la mesa (ver el principio del modulo).

    Transporte: sube sobre la recogida, sigue el camino del destino ya con la pinza girada para dejar la caja como va en la mesa,
    llega sobre el hueco y baja en vertical; sin frenar hasta quedar sobre el hueco. Salida: sube en vertical hasta dejar la pinza
    por encima de las cajas ya dejadas y avisa del fin de la caja."""
    xc, yc = centro
    q_mesa = orientacion_pinza(d.giro, cfg.eje_pinzado, cfg.giro_pinza)
    h = altura_agarre(caja, cfg)
    # Lejos del eje y muy arriba, el brazo se estira y salta la singularidad: sobre la recogida se sube lo que se puede y el
    # resto, mientras se acerca al eje por el primer tramo del camino.
    techo = float(z_sin_singularidad(cfg, xc, yc))
    z_sobre = min(d.z_viaje, max(z_aprox, techo))
    recorrido = [_pose(xc, yc, z_aprox, q)]
    if z_sobre > z_aprox:
        recorrido.append(_pose(xc, yc, z_sobre, q))
    if d.z_viaje > z_sobre:
        sx, sy = d.camino[0] if d.camino else (d.x, d.y)
        for f in np.linspace(0.05, 1.0, 20):
            px, py = float(xc + f * (sx - xc)), float(yc + f * (sy - yc))
            if d.z_viaje <= z_sin_singularidad(cfg, px, py) or f == 1.0:
                recorrido.append(_pose(px, py, d.z_viaje, q_mesa))
                break
    recorrido += [_pose(px, py, d.z_viaje, q_mesa) for px, py in d.camino]
    recorrido += [_pose(d.x, d.y, d.z_viaje, q_mesa), _pose(d.x, d.y, d.z_mesa + h + cfg.holgura_suelta, q_mesa)]
    unicos = [recorrido[0]]
    for punto in recorrido[1:]:   # sin puntos repetidos (la entrada puede coincidir con el hueco)
        if not np.allclose(punto.t, unicos[-1].t, atol=1e-6):
            unicos.append(punto)
    z_salida = max(cfg.z_seguro, d.z_mesa + max(caja.alto, d.alto_libre) + cfg.margen_aproximacion)
    z_salida = min(z_salida, max(d.z_viaje, float(z_sin_singularidad(cfg, d.x, d.y))))
    z_llegada = min(cfg.z_seguro, max(z_aprox, techo))
    return [
        Tramo("aproximacion",
              (_pose(xc, yc, z_llegada, q), _pose(xc, yc, z_aprox, q), _pose(xc, yc, z_agarre, q)),
              "cerrar", frozenset({0}) if z_llegada >= z_aprox else frozenset()),
        # sin frenar hasta quedar sobre el hueco: ahi si (la bajada es vertical, entre las cajas vecinas)
        Tramo("transporte", tuple(unicos), "abrir", frozenset(range(len(unicos) - 2))),
        Tramo("salida", (_pose(d.x, d.y, z_salida, q_mesa),), "fin_caja"),
    ]


def a_brida(punto: Pose, largo_herramienta_mm: float) -> Pose:
    """Pose de la brida (tool0) que pone el TCP de la pinza en 'punto'.

    EGM controla la brida, no el TCP: EGMActPose recibe pose_cero como herramienta. El TCP de
    herrPinza esta largo_herramienta_mm por delante de la brida, en el eje z de la herramienta. Con
    la pinza hacia abajo, la brida queda largo_herramienta_mm por encima del TCP.
    """
    eje = a_matriz(punto.q) @ np.array([0.0, 0.0, largo_herramienta_mm])
    return Pose(punto.t - eje, punto.q)


def suelo_tcp(cfg) -> float:
    """Suelo del TCP (mm): ningun punto legitimo baja de la menor de las dos superficies (el agarre y el deposito estan a h > 0 sobre ellas),
    ni de zMinima. Con las dos superficies por debajo del plano de la base y zMinima = 0, el suelo es 0, no negativo."""
    return max(cfg.z_minima, min(cfg.z_cinta, cfg.z_mesa))


def validar_puntos(tramos: list[Tramo], cfg) -> None:
    """Comprueba los puntos antes de mover nada: espacio del puente y ventana EGM.

    El espacio del puente se mide en brida, que es lo que recibe. La ventana EGM se mide en TCP: la
    pinza mira siempre hacia abajo y pSeguro tiene el mismo desfase, asi que las distancias coinciden.
    """
    x0, y0, z0 = cfg.ventana_inicio
    # Suelo del TCP (suelo_tcp): protege si una altura esta mal medida.
    suelo = suelo_tcp(cfg)
    for tramo in tramos:
        for p in tramo.puntos:
            x, y, z = (float(v) for v in p.t)
            if z < suelo - 1e-6:
                raise ValueError(f"{tramo.nombre}: punto {p.t.round(1).tolist()} por debajo del suelo del TCP "
                                 f"({suelo:g} mm: zMinima, zCinta o mesaZ)")
            xb, yb, zb = (float(v) for v in a_brida(p, cfg.largo_herramienta_mm).t)
            if not (LIMITE_X_MM[0] <= xb <= LIMITE_X_MM[1] and LIMITE_Y_MM[0] <= yb <= LIMITE_Y_MM[1]
                    and LIMITE_Z_MM[0] <= zb <= LIMITE_Z_MM[1]):
                raise ValueError(f"{tramo.nombre}: la brida {np.round([xb, yb, zb], 1).tolist()} "
                                 f"(TCP {p.t.round(1).tolist()}) queda fuera del espacio del puente")
            if (abs(x - x0) > cfg.ventana_semiancho or abs(y - y0) > cfg.ventana_semiancho
                    or abs(z - z0) > cfg.ventana_semiancho):
                raise ValueError(f"{tramo.nombre}: punto {p.t.round(1).tolist()} fuera de la ventana EGM")
            # El controlador para el EGM (Motors Off) si la referencia se aleja mas de MaxPosDeviation de la pose
            # con la que empezo la sesion: se comprueba aqui, antes de mover nada.
            lejos = math.dist((x, y, z), (x0, y0, z0))
            if lejos > cfg.desviacion_egm_max - 1.0:
                raise ValueError(f"{tramo.nombre}: punto {p.t.round(1).tolist()} a {lejos:.0f} mm del inicio del EGM "
                                 f"(maximo {cfg.desviacion_egm_max:.0f}, egmMaxPos de MOD_CajaPinza)")
            if math.hypot(x, y) > cfg.alcance_max:
                raise ValueError(f"{tramo.nombre}: punto {p.t.round(1).tolist()} a {math.hypot(x, y):.0f} mm del eje "
                                 f"del robot (alcance maximo {cfg.alcance_max:.0f}, alcanceMax de MOD_CajaPinza)")
