# Evidencias de la fase robótica (para la memoria)

Aquí van las **pruebas** de lo que cuenta `../TFM_robotica_diario.md`: fotos, capturas, consolas y registros. Sin esto, la memoria dice «el robot hizo X» sin enseñarlo.

## Cómo se guarda

- **Nombre:** `AAAA-MM-DD_que-es.extension`, por ejemplo `2026-12-22_etiqueta-robot.jpg` o `2026-12-22_event-log-modo-ir-a-punto.png`.
- **Fotos y capturas pequeñas** (JPG o PNG de menos de 2 MB cada una): aquí, en el repositorio.
- **Vídeos y ficheros grandes:** **no** al repositorio. Guárdalos aparte (tu nube o disco) y anota en el diario el nombre y dónde están.
- **Texto** (consolas, registros, Event Log): como `.txt` o `.csv` aquí. Si lleva alguna clave o dirección privada (por ejemplo la del móvil de la cámara), se tapa antes.
- Cada fichero se nombra en la entrada del diario del día en «Evidencias», con una frase de qué se ve.

## Qué guardar en cada visita al laboratorio

| Qué | Para qué sirve en la memoria |
|---|---|
| Foto de la **etiqueta del robot** (modelo y número de serie) | Dejar claro qué robot es (0,95 o 1,52 m) |
| Foto de **toda la celda**: robot, mesas, cámara, pinza, controlador | Figura de la descripción de la celda |
| Foto de las **dos superficies con cinta métrica** o con la pinza tocándolas | Alturas medidas (recogida y depósito) |
| Foto de la **caja con la cuerda** en la marca y del agarre (antes, agarrada, soltada) | Resultados del ciclo |
| **Capturas o fotos de la pantalla** de la app: Tanda, Parámetros, Ir a punto, Mesa | Figuras de la interfaz |
| Foto o exportación del **Event Log** cuando haya errores o avisos | Problemas encontrados |
| **Vídeo** del primer ciclo (30-60 s) | Demostración; se enseña al tutor |
| Texto de la **consola del PC** de cada ciclo | Pruebas de lo medido y de los avisos |
| `registros\puente.csv` (carpeta `net8.0\registros` del puente) | Seguimiento del robot (error en mm por ciclo) |
| La **carpeta de la app** traída del controlador (`HOME\WebApps\CajaPinza`, con `datos\`) y el **backup** del controlador | Valores usados y historial de tandas |
| **Medidas a mano** (apuntadas en un papel o en el móvil): alturas, posición real de la caja, tiempos | Tabla de datos medidos |

Todo lo que se guarde, **con la fecha y la hora** (las del portátil), para poder contarlo en orden.

## Lo que ya hay

- `2026-12-21_consola_pc_ciclo_con_camara_desviacion_excesiva.txt`: el ciclo con la cámara mal calibrada («Voy igualmente») y la parada del puente.
- `2026-12-21_consola_pc_fallo_pinza.txt`: el `fallo_pinza` por no tener sensor de pinza cerrada.
