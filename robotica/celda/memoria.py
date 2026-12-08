"""Lo que hay en la mesa, guardado en el PC para poder seguir llenandola en otra tanda o tras reiniciar.

Por defecto cada tanda empieza de cero; «seguir llenando» (app, PERS seguirLlenando) carga lo guardado, y solo vale si la mesa no
ha cambiado de sitio, de tamano ni de giro: si no, las cajas guardadas ya no estan donde se cree.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .planificacion import Mesa, Puesta

IGUAL_MM = 1.0
CAMPOS_DE_LA_MESA = ("x0", "y0", "largo", "ancho", "z", "giro")


def guardar(ruta, mesa: Mesa, puestas: list[Puesta]) -> None:
    r = Path(ruta)
    temporal = r.with_name(r.name + ".nuevo")
    temporal.write_text(json.dumps({"mesa": asdict(mesa), "puestas": [asdict(p) for p in puestas]}, indent=1), encoding="utf-8")
    temporal.replace(r)          # de una vez: un corte a medias no deja el fichero roto


def cargar(ruta, mesa: Mesa) -> list[Puesta]:
    """Las cajas guardadas ([] si no hay fichero). ValueError si son de otra mesa o el fichero no se entiende."""
    r = Path(ruta)
    if not r.is_file():
        return []
    try:
        d = json.loads(r.read_text(encoding="utf-8"))
        puestas = [Puesta(**p) for p in d["puestas"]]
        antes = d["mesa"]
        distintos = [c for c in CAMPOS_DE_LA_MESA if abs(float(antes[c]) - float(getattr(mesa, c))) > IGUAL_MM]
    except (ValueError, KeyError, TypeError) as e:
        raise ValueError(f"no entiendo lo guardado en {r.name} ({e})") from None
    if puestas and distintos:
        raise ValueError("la mesa ha cambiado desde que se guardo (" + ", ".join(distintos) + ")")
    return puestas
