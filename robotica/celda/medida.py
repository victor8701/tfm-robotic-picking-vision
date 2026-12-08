"""Medida estable de la caja que ha llegado: se espera a que este quieta y se juntan varias medidas.

Estados (los mismos que ve la app, PERS medidaEstado):
  NADA      no se ve ninguna caja entera
  VIENDO    se ve, pero aun no esta quieta: no se guarda nada
  MIDIENDO  quieta: se guardan las medidas para la mediana
  FIJADA    hay medidas suficientes: esa es la caja

Se toma la mediana (una mala imagen o una mano no la mueven) y el giro teniendo en cuenta que una caja se ve igual girada 180
grados (90 si es casi cuadrada). Si una imagen se sale de lo que se venia viendo, se empieza otra vez.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from .percepcion import Caja

NADA, VIENDO, MIDIENDO, FIJADA = 0, 1, 2, 3
CASI_CUADRADA = 0.08       # largo y ancho se diferencian menos que esto (fraccion del largo): el giro vale cada 90 grados
FALLOS_SEGUIDOS = 3        # imagenes seguidas sin caja para olvidar lo guardado


@dataclass(frozen=True)
class Parametros:
    """camara.medida de la configuracion."""
    quieto_mm: float = 15.0        # lo que puede moverse el centro entre imagenes (las medidas, el doble)
    quieto_grados: float = 6.0     # y lo que puede girar
    ventana_s: float = 1.0         # tiempo minimo guardando medidas
    muestras: int = 3              # y cuantas como minimo (con el movil por internet llega una imagen cada 0,5 a 1 s)
    estricta: bool = False         # True: si en tMaxCamara no se estabiliza, para. False: usa la mediana de lo que haya y avisa


def _periodo(c: Caja) -> float:
    return 90.0 if c.largo - c.ancho < CASI_CUADRADA * c.largo else 180.0


def _diferencia(a: float, b: float, periodo: float) -> float:
    return (a - b + periodo / 2.0) % periodo - periodo / 2.0


def mediana(cajas: list[Caja]) -> Caja:
    """La caja mediana de varias medidas de la misma caja (el giro, alrededor del primero y vuelto a [-90, 90))."""
    periodo = _periodo(cajas[0])
    referencia = cajas[0].giro_deg
    giro = referencia + median(_diferencia(c.giro_deg, referencia, periodo) for c in cajas)
    centro = None
    if all(c.centro is not None for c in cajas):
        centro = (median(c.centro[0] for c in cajas), median(c.centro[1] for c in cajas))
    return Caja(median(c.largo for c in cajas), median(c.ancho for c in cajas), median(c.alto for c in cajas),
                (giro + 90.0) % 180.0 - 90.0, centro)


class Medidor:
    def __init__(self, parametros: Parametros = Parametros()):
        self.p = parametros
        self.reiniciar()

    def reiniciar(self) -> None:
        self._muestras: list[tuple[float, Caja]] = []
        self._fallos = 0
        self.estado = NADA
        self.imagenes = 0              # imagenes recibidas desde que se creo el medidor
        self.ultimo_motivo: str | None = None   # por que se tiro lo guardado la ultima vez

    @property
    def n(self) -> int:
        """Medidas guardadas."""
        return len(self._muestras)

    def caja(self) -> Caja | None:
        """La caja segun lo guardado hasta ahora (None si nada)."""
        return mediana([c for _, c in self._muestras]) if self._muestras else None

    def _diferencia_con(self, c: Caja, otra: Caja) -> str | None:
        """None si la caja se parece a la que se venia viendo; si no, en que se ha movido o cambiado."""
        p = self.p
        if c.centro is not None and otra.centro is not None:
            d = max(abs(c.centro[0] - otra.centro[0]), abs(c.centro[1] - otra.centro[1]))
            if d > p.quieto_mm:
                return f"el centro se movio {d:.0f} mm (limite {p.quieto_mm:g})"
        d = max(abs(c.largo - otra.largo), abs(c.ancho - otra.ancho), abs(c.alto - otra.alto))
        if d > 2.0 * p.quieto_mm:
            return f"el tamano cambio {d:.0f} mm (limite {2.0 * p.quieto_mm:g})"
        g = abs(_diferencia(c.giro_deg, otra.giro_deg, _periodo(otra)))
        if g > p.quieto_grados:
            return f"el giro cambio {g:.0f} grados (limite {p.quieto_grados:g})"
        return None

    def anadir(self, caja: Caja | None, t: float) -> int:
        """Una imagen mas (caja = None si en ella no se ve una caja entera), tomada en el instante t. Devuelve el estado."""
        self.imagenes += 1
        if caja is None:
            self._fallos += 1
            if self._fallos >= FALLOS_SEGUIDOS:
                self.reiniciar()
            return self.estado
        self._fallos = 0
        if self._muestras:
            motivo = self._diferencia_con(caja, self.caja())
            if motivo is not None:
                self.ultimo_motivo = motivo
                self._muestras = []
        self._muestras.append((t, caja))
        if self.n >= self.p.muestras and t - self._muestras[0][0] >= self.p.ventana_s:
            self.estado = FIJADA
        elif self.n < 2:
            self.estado = VIENDO
        else:
            self.estado = MIDIENDO
        return self.estado
