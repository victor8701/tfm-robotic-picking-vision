# Celda 2 (GoFa 0,95 m): como retomarlo (cierre del 22-dic-2026)

## Orden
1. App: copiar `app.js`, `logica.js`, `index.html`, `app.css` (carpeta `robotica/flexpendant/CajaPinza/`) a `HOME/WebApps/CajaPinza` y reiniciar la app.
2. Robot: en `PROC IrAPunto`, `ConfL \Off;` tras `AplicarSeguro;` y `ConfL \On;` tras el `ENDIF` del movimiento (y en `ERROR`).
3. Copiar `puesta_en_marcha_celda2.csv` a `HOME/WebApps/CajaPinza/datos/parametros` y cargarlo (Parametros > Cargar de fichero).
4. Mesa de deposito: elegir con los botones hacia donde sigue (+X/-X, +Y/-Y). En el dibujo la base del robot tiene que quedar FUERA.
5. Camara: si se ha movido algo, recalibrar. La calibracion de `camara_lab.json` es APROXIMADA y solo vale con la camara donde estaba
   (lente a 955 mm de la mesa). Para recuperarla: copiarla a `robotica/celda/camara_lab.json`.
6. PC (PowerShell, en `robotica/`):
   `& "C:\Program Files\Python311\python.exe" -m celda.ciclo celda\config_celda2_camara.json`
   Portatil 192.168.125.6, controlador 192.168.125.1.

## Ojo
- `recogida_estricta` = false en esa configuracion: si la caja cae fuera de la zona, el PC avisa y VA igualmente.
- `tiempoConv` tiene que ser bastante mayor que `tAgarre`, o el ciclo se para al cerrar la pinza.
- Las alturas (cinta 16, mesa 17,6) se tomaron en esta mesa: medirlas otra vez si cambia.

## Pendiente
Ir a punto (simulacion), pinza real, mesa de deposito dinamica tipo Tetris.

## Ficheros
`datos_app/` (copia de los datos de la app en el robot), `PERS_del_robot.json` (lo leido del controlador), `camara_lab.json`, `config_celda2_camara.json`.
