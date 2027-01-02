# Datos del catálogo de prendas (Modo 2)

Los escribe la página `/prendas` del panel. Esta rama solo tiene datos; el código está en `main` (`experimentos/ingesta_x/panel/prendas.py`).

- `config.json`: `abierto_hasta` es el último día en que la página deja guardar. Para abrirla o cerrarla, cambia la fecha aquí (tarda como mucho un minuto en notarse).
- `erp_global.json`: fichas de las prendas por SKU, y cajas con sus medidas en mm.
- `fotos/<SKU>/<hueco>_<fecha>_<cámara>.jpg`: F = extendida; C1-C4 = en la caja, para el catálogo; P1-P2 = prueba, nunca entran en el índice. Si un hueco tiene varias, vale la más reciente.
