"""Comprueba, sin abrir ninguna ventana y sin mover nada, si la calibracion de la camara de una configuracion es creible:

    python -m celda.comprobar_camara celda\\config_celda_lab.json

Dice la focal, la distorsion, a que altura queda la camara sobre la cinta, si la resolucion es la del JSON y si la calibracion es MEDIDA (tocando
esquinas con el robot) o APROXIMADA, con las mismas lineas que escribe el PC al arrancar. Se lanza justo despues de «Guardar todo» en la ventana de
la camara: en 5 segundos dice si lo guardado vale. El 21-dic-2026 una calibracion con focal 9102 px y k2 = -765 (y 0,24 px de error de reproyeccion)
puso la caja a 640 mm de donde estaba.

Termina con 0 si es creible y esta MEDIDA, con 2 si es creible pero APROXIMADA, y con 1 si no es creible o no se puede leer. Todo en ASCII.
"""
from __future__ import annotations

import sys
from types import SimpleNamespace

from vision.camara import ModeloCamara

from . import avisos
from .config import cargar

USO = "uso: python -m celda.comprobar_camara celda\\config_celda_lab.json"


def comprobar(ruta_config) -> tuple[int, list[str]]:
    """(codigo de salida, lineas a escribir)."""
    try:
        cfg = cargar(ruta_config)
    except (OSError, ValueError, KeyError) as e:
        return 1, [f"No puedo leer la configuracion {ruta_config}: {e}"]
    cam = cfg.camara or {}
    if not cam.get("calibracion"):
        return 1, [f"{ruta_config} no tiene camara.calibracion: no hay calibracion que comprobar"]
    try:
        modelo = ModeloCamara.cargar(cam["calibracion"])
    except ValueError as e:
        return 1, [str(e)]

    K = modelo.K
    d = list(modelo.dist.reshape(-1))
    info = modelo.info or {}
    lineas = [f"Calibracion de la camara: {cam['calibracion']}" + (f" (del {str(info['fecha'])[:10]})" if info.get("fecha") else "")]
    configurada = (cam.get("origen") or {}).get("tam")
    if configurada is not None and tuple(int(v) for v in configurada) != tuple(modelo.tam):
        lineas.append(f"!!! Imagen calibrada {modelo.tam[0]}x{modelo.tam[1]} y configurada en el JSON {int(configurada[0])}x{int(configurada[1])}: NO COINCIDEN !!!")
    else:
        lineas.append(f"Imagen {modelo.tam[0]}x{modelo.tam[1]}" + (" (la del JSON)" if configurada is not None else ""))
    lineas.append(f"Focal fx {K[0, 0]:.0f} px, fy {K[1, 1]:.0f} px (con esta imagen suele estar entre {0.3 * modelo.tam[0]:.0f} y {1.5 * modelo.tam[0]:.0f}); "
                  f"distorsion k1 {d[0]:.3f}, k2 {d[1]:.3f}" if len(d) >= 2 else f"Focal fx {K[0, 0]:.0f} px, fy {K[1, 1]:.0f} px")
    altura = modelo.altura_sobre_el_plano()
    if altura is not None:
        lineas.append(f"Camara a {altura:.0f} mm del plano de la cinta (z = {float(info['z_plano_mm']):g} mm); mide con el flexometro de la lente a la superficie "
                      "y tiene que salir parecido")
    lineas.extend(avisos.lineas_calibracion(SimpleNamespace(modelo=modelo)))   # lo mismo que escribe el PC al arrancar

    dudas = modelo.dudas()
    if dudas:
        lineas.append("RESULTADO: NO CREIBLE. El PC no arrancara con ella en modo camara. Calibra otra vez (unas 15 fotos del tablero inclinado y tocar "
                      "las esquinas con el robot).")
        return 1, lineas
    if any(linea.startswith("CALIBRACION DE LA CAMARA: MEDIDA") for linea in avisos.lineas_calibracion(SimpleNamespace(modelo=modelo))):
        lineas.append("RESULTADO: creible y MEDIDA (tocando esquinas). Falta comprobar con la caja sobre la marca: el centro a 10 mm o menos.")
        return 0, lineas
    lineas.append("RESULTADO: creible pero APROXIMADA: falta tocar las esquinas con el robot (Bloque 5). No muevas el robot con la camara hasta entonces.")
    return 2, lineas


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(USO)
        return 1
    codigo, lineas = comprobar(argv[1])
    print("\n".join(lineas))
    return codigo


if __name__ == "__main__":
    sys.exit(main(sys.argv))
