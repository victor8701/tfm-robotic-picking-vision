# Diario del proceso de la fase robótica (material para la memoria)

**Para qué sirve.** Cada bloque de trabajo con el robot deja aquí una entrada: qué se quería, qué pasó, por qué, qué se decidió y qué pruebas hay. Cuando toque escribir la memoria (mayo-julio 2027) no hay que acordarse de nada: se copia, se ordena y se redacta. Es **material en bruto pero exacto**: números, mensajes de error y commits reales. Lo que no se ha comprobado se dice.

**Quién lo mantiene.**
- **Claude** añade una entrada al cerrar cada bloque de trabajo, sin que se lo pidas (la regla está en su memoria de proyecto), y la completa con lo que pase en el laboratorio.
- **Tú** aportas lo que solo tú puedes: fotos, vídeos, medidas a mano y lo que se ve en el laboratorio (ver `evidencias_robotica/LEEME.md`). Puedes pedir «documenta lo de hoy» cuando quieras.

**Dónde está cada cosa**

| Qué | Dónde |
|---|---|
| Lo que pasó, día a día (este fichero) | `memoria/TFM_robotica_diario.md` |
| Problemas y decisiones, ordenados por tema, con su causa y su prueba | `memoria/TFM_robotica_problemas_y_decisiones.md` |
| Fotos, capturas, consolas y registros | `memoria/evidencias_robotica/` |
| El plan de la fase y sus visitas | `memoria/TFM_robotica_caja_bimanual.md` |
| Guías de lo que se hizo y cómo repetirlo | `robotica/docs/` |

**Etiquetas de «Para la memoria»** (cuando se sepa el índice definitivo con el tutor o la plantilla de la UC3M, se cambian por capítulos): **[Diseño]** decisiones y arquitectura · **[Implementación]** lo construido · **[Laboratorio]** puesta en marcha y problemas · **[Resultados]** números medidos · **[Discusión]** por qué pasó y qué se aprende.

**Plantilla de una entrada** (se rellena solo lo que haya):

```
### AAAA-MM-DD (día) · Título corto
**Objetivo.**  **Qué se hizo.**  **Qué pasó y por qué** (síntoma → causa → arreglo).  **Decisiones** (qué, alternativas, motivo).
**Datos medidos.**  **Evidencias** (ficheros, commits).  **Para la memoria** (etiqueta + qué figura, tabla o frase sale de aquí).
**Sin comprobar / pendiente** (incluye lo que tienes que guardar tú).
```

Las horas son las del portátil (CET). Las del *Event Log* del controlador van unos **24 min por detrás**.

---

## Entradas

### 2026-12-21 (lunes) · Visita 1 al laboratorio: primera puesta en marcha del GoFa real

**Objetivo.** Que el robot real cogiera por la cuerda una caja que viera la webcam y la dejara en una mesa: un brazo, una caja, modo 1. Estaba prevista para el martes 15-dic y se hizo el 21. La guía de la visita es `robotica/docs/visita_1_lab.md`.

**Qué se hizo y qué pasó, en orden.**

1. **Red.** El controlador (OmniCore, 192.168.125.1, puerto de gestión) repartió por DHCP primero la .6 y luego la .5 al reiniciarse. Al fijar la .6 en el portátil, Windows la marcó como *Duplicate* y el tráfico salía por la Wi-Fi. *Arreglo:* `Set-NetIPInterface -DadTransmits 0` en el adaptador y la IP fija 192.168.125.6/24.
2. **Calibración de la cámara «en casa».** A las 17:19 se guardó `camara_lab.json` con un tablero fotografiado sin el robot (21 fotos, sin tocar esquinas con el TCP). Dio un error de reproyección de 0,24 px y una validación de 0,13 mm, que parecían excelentes (ver «El robot fue a un punto equivocado»).
3. **Carga del programa.** Un «Reemplazar todo» en el editor de RAPID cambió `MODULE` por `Local_IO_0_DO` y el módulo dejó de compilar. *Arreglo:* a mano, y regla nueva en la guía (commit 094d0cb): no usar «Reemplazar todo».
4. **T_COM no conectaba con el PC** («El PC no está conectado a RAPID (T_COM)»). *Causa:* en el controlador, `SIO / FIREWALL_MANAGEMENT / RapidSockets` tenía `EnableOnPublicNet`, `EnableOnPrivateNet` y `EnableOnIONet` en falso. *Arreglo:* `EnableOnPrivateNet = true` (el Event Log lo anota: «Parámetro de configuración modificado SIO FIREWALL_MANAGEMENT») y reinicio del controlador.
5. **Valores guardados que no cambian.** Al recargar el módulo, `ipPC` y `confirmarPinza` conservaron su valor: las PERS que ya existen en el sistema no se sobrescriben. Se cambian desde la app o desde *Program Data*. Mientras la .6 estaba en *Duplicate* se usó la .50 de forma provisional: el puente, que escucha en la .6, falló con `SocketException 10049`; se intentó cambiar `ipPC` a la .50 (no se pudo escribir por RWS) y, arreglado el *Duplicate*, se volvió a la .6.
6. **Los motores no arrancaban.** Event Log: 90525 «Funcionamiento en el modo actual no permitido por el Safety Controller», 90865 «Dispositivo de habilitación activo en modo Automático» y 37001 «Error de activación del contactor Motores ENC». *Arreglo:* solo funciona en **Manual** con el dispositivo de habilitación a medio recorrido.
7. **Primer ciclo completo con cámara (21:10).** El robot empezó la aproximación y el puente paró con `desviacion_excesiva`. *Causa:* una protección propia del puente (desviación de rotación mayor que el límite; la de posición, 32 mm, estaba dentro de los 40 mm). *Arreglo:* se quitaron las protecciones propias de alcance y desviación (límites de 40 mm y 0,2 rad a 2000 mm y 10 rad; espacio de ±1500 mm). Commit 6a8d973. Decisión de Víctor: *«Si es por alcance que pete ABB, no nosotros»*.
8. **Segundo intento (21:18).** `fallo_pinza`: el PC esperaba la señal `PinzaCerrada`, que esta pinza no tiene (solo hay una salida, `Local_IO_0_DO1`), y `confirmarPinza = TRUE` seguía guardado en el robot. *Arreglo:* *No esperar* en la app y pausas fijas de 1,5 s al agarrar y al soltar.

**El robot fue a un punto equivocado: por qué.** El robot hizo exactamente lo que le mandaron: en el registro del puente (`registros/puente.csv`) el último ciclo alcanzó (366,76; 40,42; 396,98) mm cuando se pedía (366,759; 40,422; 397,0), un error de seguimiento de **0,04 mm**. El que mandó un punto equivocado fue el PC, con la posición que dio la cámara:
- La cámara puso la caja en **(367, 40)** y estaba en la marca **(950, 300)**: unos **640 mm** de diferencia. Midió la caja de **542 × 344 mm** cuando mide unos 370-375 × 240 (escala ≈ 1,44 veces mayor).
- La calibración tenía valores absurdos: focal **fx ≈ 9102 px** (una webcam de 1280×720 suele estar entre 900 y 1100), distorsión **k1 = 6,75 y k2 = −765** (lo normal es entre −1 y 1) y la cámara a **6,46 m** de la base. Como el tablero se puso en casa, nadie midió dónde está la cámara respecto al robot (`rms_toques_mm` ≈ 0 porque no hubo toques).
- El **0,24 px** y los **0,13 mm** de «validación» no dicen nada de la relación cámara-robot: miden lo bien que el modelo reproduce las propias fotos del tablero.
- El PC lo avisó en pantalla y siguió: *«fuera de la zona permitida (±50, ±50 mm)… Voy igualmente (recogida_estricta = false)»*. Era un aviso, no un freno.
- También estaba sin medir la altura: ese día `z_cinta` era 100 mm y `z_mesa` 0 mm, tecleadas, no tocadas con la pinza.

**Decisiones del día.**
- Quitar las protecciones propias de alcance y desviación: las de ABB bastan.
- Sin sensor de pinza cerrada: no esperar confirmación y usar pausas fijas.
- Documentar durante la visita: siete commits de guía hechos mientras se trabajaba (aad15ff, 4a71448, 7de517e, a6ec15d, ec9e77a, 79fa327, 094d0cb) y uno de código (6a8d973).

**Datos medidos.**

| Dato | Valor | Fuente |
|---|---|---|
| Error de seguimiento del robot en el último ciclo | 0,04 mm | `puente.csv` |
| Posición dada por la cámara frente a la marca | (367, 40) frente a (950, 300): 640 mm | consola del PC |
| Tamaño medido frente al real | 542 × 344 frente a ≈ 375 × 240 mm | consola del PC |
| Focal, distorsión y altura de la cámara calibradas | fx 9102 px; k1 6,75; k2 −765; z 6,46 m | `camara_lab.json` |
| Reproyección y «validación» | 0,24 px y 0,13 mm | `camara_lab.json` |
| Desfase de reloj del controlador | ≈ 24 min por detrás | Event Log frente al portátil |
| Parámetros de la app guardados a las 19:56: velocidad máxima, pausas al agarrar y soltar, confirmación de la pinza | 100 mm/s, 0 s y 0 s, *Esperar* | `evidencias_robotica/2026-12-21_parametros_de_la_app_guardados_en_el_laboratorio.csv` |
| Idem: altura de la cinta y de la mesa | 100 mm y 0 mm (tecleadas, no tocadas con la pinza) | idem |
| Idem: posición de la caja y zona permitida | *Cámara*, (950, 300) ± 50 mm | idem |

**Evidencias.** `evidencias_robotica/2026-12-21_consola_pc_ciclo_con_camara_desviacion_excesiva.txt`, `…_fallo_pinza.txt` y `…_parametros_de_la_app_guardados_en_el_laboratorio.csv`. Commits: 6a8d973 y los de guía citados arriba.

**Para la memoria.**
- **[Laboratorio]** Tabla «Problemas de la primera puesta en marcha» (P01-P08 de `TFM_robotica_problemas_y_decisiones.md`).
- **[Resultados]** El robot sigue la referencia con 0,04 mm de error: el fallo de posiciones no es del control sino de la percepción.
- **[Discusión]** Por qué un error de reproyección bajo no valida una calibración cámara-robot; y por qué un aviso que no detiene no protege.
- **Figura a hacer:** la consola del PC con la línea «Voy igualmente» (ya está el texto en `evidencias_robotica/`) y la cadena de comunicación ya dibujada (`programas_y_comunicaciones_con_rele_en_el_puente.png`).

**Sin comprobar.** Que `Local_IO_0_DO1` = 1 cierre la pinza (supuesto, sin probar con la app). El modelo del robot (0,95 o 1,52 m).

---

### 2026-12-22 (martes) · Análisis del fallo, primer contacto sin cámara y mejoras de la app

**Objetivo.** Entender por qué el robot fue a un punto equivocado y preparar la segunda visita (por la tarde) sin depender de la cámara.

**Qué se hizo y qué pasó.**

1. **Análisis de la causa (mañana).** Se contrastó el registro del puente con la consola del PC (ver arriba): el robot siguió la orden con 0,04 mm de error y la orden venía de la cámara, a 640 mm de la caja. Víctor lo discutió («el error no fue de 10 cm, se fue a un punto completamente distinto») y se comprobó con los números, no con una suposición.
2. **Posiciones del trabajo anterior.** Víctor propuso usar las de Robótica Industrial (mismo robot; la base en la misma posición y orientación, sobre otra mesa). Se localizó el proyecto (`rob_industrial`) y de él salen, en el sistema Base y medidas con el propio robot el 8-may-2026: recogida de cubos centrada en **(858, 242)**; palé 3×3 con celdas en x = −102,5 / 57,5 / 217,5 e y = 367,5 / 527,5 / 687,5. Solo valen X e Y: las alturas de la mesa nueva hay que medirlas.
3. **Corrección sobre el alcance.** Se había dado por bueno un alcance de 950 mm (GoFa CRB 15000-5/0,95, el del controlador virtual). En el proyecto antiguo la brida llegó a **1004 mm** de la base, lo que un 0,95 no alcanza; el robot real es probablemente el GoFa 10 de 1,52 m. Pendiente de confirmar con la etiqueta.
4. **Caja fija sin cámara** (commits 54f5f72, bae91a8). El PC puede trabajar sin cámara con `percepcion.caja_fija` (tamaño y giro en el JSON; posición = `recogidaX/Y` de la app). `alcanceMax` pasa a ser editable en la app (con 790 el PC rechaza recoger a 891 mm). Fichero de parámetros del primer contacto y guía `robotica/docs/primer_contacto_posiciones_fijas.md`.
5. **El PC dice dónde va a recoger** (commit 4cafb76). La línea de cada caja incluye «recoge en (x, y), a N mm de la base» y el aviso «Voy igualmente» sale con `!!!`. Recomendación: `recogida_estricta: true` cuando se vuelva a usar la cámara.
6. **App del FlexPendant** (commits d3206ae, 20ca036, f069a13). (a) Todo lo que guarda (ficheros de ajustes, `ultimos_ajustes.csv` autoguardado a los 2 s de cada cambio, historial de tandas) va dentro de la carpeta de la app en el controlador (`HOME/WebApps/CajaPinza/datos`), para traerla de vuelta con todo. (b) Modo **Ir a punto**: tercer botón junto a Simulación y Real, con X, Y, Z y «vacío = como está»; en RAPID, `PROC IrAPunto` (MoveL o MoveJ con la herramienta de la pinza, a la velocidad de la app, sin límites propios).
7. **Un fallo de proceso.** Los cambios de la app se hicieron en el repositorio y en la carpeta de carga del laboratorio, pero no en la copia que sirve RobotStudio (era la del 12-dic), y Víctor no veía el modo nuevo. *Regla:* tras cada cambio de la app, copiarla también a `…\Virtual Controllers\ControllerTFG_EGM\HOME\WebApps\CajaPinza` y cargar el módulo del simulador.
8. **Manual del día** (`robotica/docs/manual_hoy_22dic.md`) y este diario.
9. **Parámetros a vigilar (tarde).** Víctor sospechó que el error estaba en los parámetros. Mirando los que la app guardó el 21-dic a las 19:56 (ver «Datos medidos» de esa fecha): la causa del punto equivocado fue la cámara, pero **los parámetros tampoco avisaron de nada**: velocidad máxima 100 mm/s en vez de los 30 de la guía, pausas de agarre y suelta a 0 s, confirmación de la pinza en *Esperar* (de ahí el `fallo_pinza`), altura de la cinta tecleada, y la caja pedida por cámara con una zona que el PC no hacía cumplir. Se escribió una **tabla de 14 parámetros** (valor de hoy, qué pasa si está mal, cómo se comprueba) en el paso 4 del manual y el **PC escribe la línea `PARAMETROS A VIGILAR`** antes de mover (commit 58d25bb).
10. **Usar la posición del robot en cada parámetro medido** (commit 58d25bb). Junto a recogida X, Y y altura de la cinta, esquina X, Y y altura de la mesa y punto de espera X, Y, Z hay un botón «Usar X/Y/Z del robot»: lee la posición de la punta de los dedos y la pone **solo en ese campo**, con la confirmación de siempre. Antes solo había botones de grupo que cambiaban tres campos a la vez y obligaban a volver a teclear X e Y para medir solo la altura.
11. **Usar la cámara hoy (tarde).** Víctor quiere el modo *Cámara* y pregunta si «debería funcionar aunque tenga un error de x cm». Respuesta: con la calibración del 21-dic **no**, porque no es un error de unos cm sino de 640 mm (focal y distorsión absurdas, calculada en casa); con una calibración **medida** tocando esquinas en el laboratorio (guía `visita_1_lab.md`, bloque 5) sí. Se añadió al manual la sección 10 (≈ 45 min: lente nueva con ~15 fotos, tocar las esquinas [1], [2], [3] con la pinza, comprobar con la caja sobre la marca a ≤ 10 mm, y los parámetros de la app). Se dejó la recomendación de hacer antes un ciclo en *Fija*.
12. **El PC se niega por defecto a mover si la cámara pone la caja fuera de la zona** (`recogida_estricta = true` por defecto; antes `false`). La propia app decía «si la cámara pone la caja más lejos que esto, el PC no se mueve» y la guía de la visita ya recomendaba ponerlo a `true` en el robot real, pero el JSON de laboratorio no lo tenía y el PC fue igualmente. Con el valor por defecto, ese olvido ya no es posible; quien quiera lo de antes pone `"recogida_estricta": false`. La línea `PARAMETROS A VIGILAR` lo dice con `!!!` si está en permisivo. Los tests que dependían del valor antiguo lo piden ahora explícitamente (batería de Python en verde).
13. **La prueba del puente que fallaba desde el 20-nov** (`tests/test_puente_e2e.py::test_desviacion_provoca_fallo_y_exige_rearme`, en las dos semánticas). El commit 7290dfc ya lo decía («sigue esperando la retención antigua (referencia = pose real) y falla»): en fallo el puente **retiene la última consigna válida** a propósito (si siguiera a la pose real, el desplazamiento que se manda al controlador se realimentaría y el brazo se alejaría). La prueba pedía lo contrario. Se actualizó para comprobar lo que de verdad debe pasar: la referencia retenida queda a entre 19 y 20 mm del robot (el límite de esa prueba) y **no se mueve** mientras dure el fallo aunque sigan llegando objetivos. Las 19 pruebas del puente pasan. No tiene que ver con quitar las protecciones del laboratorio (esa prueba usa su propia configuración).
14. **Las pruebas ya no abren ventanas en el escritorio.** Al pasar la batería completa se abrían ventanas de Tk (calibración de la cámara) y de OpenCV (visor) en Windows a través de WSLg, mientras Víctor trabajaba. `tests/conftest.py` quita la pantalla y fuerza a Qt a pintar fuera de pantalla, salvo con `TFM_VER_VENTANAS=1`; las 31 pruebas de Tk se saltan solas. Resultado de la batería completa sin pantalla: 0 fallos.
15. **El PC y un comando detectan una calibración de cámara absurda.** El 21-dic la calibración tenía 0,24 px de error de reproyección y, aun así, focal 9102 px, k2 = −765 y la cámara a 5,7 m. Ahora `ModeloCamara.dudas()` rechaza lo que no se parece a ninguna webcam (focal fuera de 0,35 a 4 veces el ancho de la imagen, fx y fy muy distintas, centro óptico lejos del centro, distorsión |k1| > 2 o |k2| > 5, cámara a menos de 150 mm o más de 4000 mm del plano de la cinta), el PC **no arranca en modo cámara** con ella (salvo `camara.permitir_calibracion_rara`), las líneas de arranque la destacan con `!!!` y `python -m celda.comprobar_camara <config>.json` la juzga en 5 s sin abrir ninguna ventana (0 = creíble y medida, 2 = creíble pero aproximada, 1 = no creíble). Con los números reales del 21-dic salen tres dudas (focal, distorsión, altura).
16. **El robot choca con la cámara (≈ 18:00).** El ciclo iba casi seguro con la **caja fija** (`config_celda_lab_fija.json`), no con la posición de la cámara: el destino que mandó el PC, (906,7; 310,1), tiene un solo decimal, como los valores de «Usar X/Y del robot», y desde antes de las 17:26 el PC rechaza la calibración que había. La cámara no guiaba al robot: era el obstáculo. En la fase «EGM abierto: a por la caja» el robot chocó con la cámara o su soporte. *Quién mandaba:* **EGM, o sea el PC** (la trayectoria la planificó `celda.ciclo`); RAPID solo había abierto la sesión y esperaba. *Qué dice el registro del puente* (`evidencias_robotica/2026-12-22_choque_con_la_camara_resumen_del_registro_del_puente.txt`): recta de la espera (brida 798, 343, 418) al punto de aproximación sobre la caja (907, 310, 632) a unos **60 mm/s** (la guía pedía 30); el robot siguió la referencia con 15-25 mm de retraso y se **paró en (855,0; 325,4; 531,5), 114 mm antes**, donde estaba el obstáculo; siguió parado 28 s con la referencia fija en el punto de aproximación. *Por qué:* el PC no conoce obstáculos (la cámara está en la recta entre la espera y la caja). *Y por qué el puente no cortó:* desde el 21-dic su límite de desviación es de 2000 mm (D01), así que un robot bloqueado a 114 mm no es fallo. *Sin saber todavía:* qué lo detuvo (colisión del controlador, paro del usuario) y qué dice el Event Log. *Pendiente de decidir con Víctor:* volver a poner un límite de desviación de posición (propuesta: 150 mm, con la de rotación sin límite) para que el puente deje de empujar si el robot se queda parado, y/o una zona prohibida en el planificador para la cámara.
17. **«Se queda así y no abre la cámara».** Tras el choque, Víctor lanzó `config_celda_lab_fija.json` (la configuración **sin cámara**) queriendo probar la cámara, y el PC se quedó en «Esperando al socket de RAPID del puente…». Las dos cosas eran normales: esa configuración no abre ninguna cámara y el PC esperaba a que **T_COM** se conectara (tras el choque, RAPID estaba parado). Nada en la consola lo decía, así que ahora el PC escribe **al arrancar** con qué configuración va (`SIN CAMARA`, `SIMULACION` o `CON CAMARA (índice, calibración)`) y, mientras espera a RAPID, dice que falta Reset y Play en T_ROB1 y T_COM y lo recuerda cada 30 s con lo que hay que mirar.
18. **La calibración de hoy (17:57) tampoco vale.** `celda.comprobar_camara` la da por **no creíble**: focal 2740 px, k2 = 7,69 y la cámara a 1729 mm del plano, con 0,22 px de reproyección (15 fotos). Sigue hecha «en casa» (sin tocar esquinas) y con la superficie a z = **660 mm**, que no puede ser la altura en la base del robot: en esa zona las puntas de los dedos estuvieron a z ≈ 271-385 mm. La relación altura/focal es la misma que el 21-dic (0,631 mm por píxel en las dos): las fotos fijan esa relación pero no la focal y la altura por separado, que es lo que pasa cuando el tablero se fotografía casi siempre plano y a la misma distancia.
19. **Cambio de robot (≈ 18:20).** Víctor pasó a otra celda «igual» con la cámara más alta. Leído el controlador nuevo por RWS (solo lectura): es un **CRB 15000-5/0,95** (alcance 950 mm, no 1,52 m), con Multitasking y EGM, pero **sin tarea `T_COM`**, sin las señales de la celda (`PinzaCerrar`, `CintaMover`…; sí `Local_IO_0_DO1`), con `EGMsensor` apuntando a 127.0.0.1 y sin la app. Se preparó `Desktop\TFM_RAPID\celda2` (módulo con los valores de la celda ya puestos y `alcanceMax` 950, las tres configuraciones y la app). El chequeo de cámara pasó a admitir gran angular: rechazaba tres calibraciones de la webcam con buen ajuste solo por la focal (413-537 px).
20. **Calibración rehecha desde las capturas (≈ 18:55).** Con prisa, se calculó sin la ventana: tres toques del robot (residuo 8-12 mm), el tablero de la calibración «en casa» (reproduce las esquinas de la captura a 1 px) y la altura de cámara que cuadra el tamaño de la caja (≈ 600 mm). El detector del PC ve sobre la captura una caja de 376 × 242 (real 375 × 240) en (776, 326). Queda APROXIMADA. **Causa probable del choque:** `z_seguro` = 485 sube la brida a 632 justo encima de la caja, donde está la cámara (≈ 684). Para esta celda, `celda/config_celda2_camara.json` con `z_seguro` 300 (brida máxima 447 en la simulación, con la mesa de depósito a z = 85). Sin probar en el robot.
21. **Corrección del punto 20 (medido después).** La lente está a **955 mm** de la mesa, no a 600: la cámara queda a unos 1040 mm de la base y la explicación del choque por `z_seguro` = 485 **no vale para esta celda** (el choque fue en la otra, cuya altura de cámara no se midió). Recalculada con 955 mm: caja vista en (788, 336) con 410 × 268; para que mida 375 × 240 tendría que ser de unos 20 cm de alto y no de 13. Pendiente de medir la caja.
22. **La cámara coincide con la realidad (≈ 19:30).** Víctor llevó el robot a mano al centro que ve la cámara y coincide con el centro de la caja; las medidas de la caja también salen bien. Primera localización por visión validada en el robot real (celda 2). Copia de la calibración y la configuración en `evidencias_robotica/2026-12-22_celda2_calibracion_que_funciona/`. Antes del primer ciclo, la lectura por RWS mostró que el robot seguía con los valores de fábrica del módulo (posición Fija en (700, 0), velocidad 100, alturas 220 y 320).
23. **El ciclo con cámara fue a otro punto (≈ 20:11).** Causa, leída por RWS: el robot seguía en posición **Fija** (700, 0), con `zCinta` 220, `mesaZ` 320 y velocidad 100; los valores de la celda no se habían cargado, y el PC obedece a los del robot. La cámara no intervino en el destino. Se preparó `camara_celda2.csv` para cargarlo desde la app (incluye `alcanceMax` 950: la caja está a unos 890 mm y con 790 el PC la rechaza). Pendiente de probar.
24. **Primer agarre con la cámara (≈ 20:22) y parada al transportar.** El robot fue al punto que vio la cámara (820, 350), bajó y cerró la pinza. Parado ahí, RAPID cerró la sesión EGM: `tAgarre` = 1,5 s (puesto por nosotros) no es menor que el tiempo quieto que da la sesión por terminada (`tiempoConv` 1, mínimo real 1,5). El PC dejó de recibir datagramas y RAPID paró con «El PC no ha dirigido la caja 1». Arreglo: `tiempoConv` = 4 s (sin probar). Pendiente: que el PC o la app avisen si `tAgarre` no es bastante menor que `tiempoConv`.
25. **Primeros ciclos completos con cámara (20:28 y 20:33, historial de la app: 1 caja colocada de 1).** La dejaba muy alta. Víctor bajó `mesaZ` a 16 sin notar cambio; en el robot `zCinta` estaba también en 16. La altura al soltar respecto al agarre es `mesaZ − zCinta` (+ holgura): bajar las dos a la vez no la cambia. Propuesto: `zCinta` 85 y `mesaZ` 16 (agarra a z = 215, suelta a 156). Sin probar.
26. **La mesa de depósito salía al revés.** El PC y la app tomaban (`mesaX0`, `mesaY0`) como la esquina de X e Y menores y extendían la mesa siempre hacia +X, +Y; con la esquina medida (−175, −404) la zona incluía al propio robot. Víctor mide la esquina **más cercana** al robot. Ahora la mesa crece alejándose de la base (`Mesa.desde_esquina_cercana` en el PC, `origenMesa` en la app). La mesa de la simulación pasa a esquina (−100, 150) de 800 × 1000 y la app estima 5 cajas en ella (antes 8 con 1200 × 1000). Pruebas del PC, puente y app en verde. Sin probar en el robot.
27. **«Ir a punto»: puntos característicos con distancia de seguridad.** Botones para la caja, la altura de la mesa, el centro y las esquinas de la zona de entrega, el punto de espera y bajo la cámara. El robot sube, cruza por encima de las cajas (rodeando la base a 350 mm) y baja hasta quedarse a la distancia de seguridad (configurable, 150 mm por defecto). Para los traslados largos hace falta `ConfL \Off` en `IrAPunto`. Probado solo con la app simulada; sin probar en el robot.
28. **Cierre de la jornada. Situación, en palabras de Víctor:**
    - «Ha hecho una ronda completa con dos cajas. Las medidas son aceptables.»
    - «Cambio de celda a una con cámara más alta, mejores resultados de visión y no colisiones.»
    - «Sigo sin poder usar la pinza de agarre porque no está disponible, habrá que ajustar parámetros con esta.»
    - «Mejorar mesa de depósito. Que sea dinámica y no me diga al principio cuántas cajas caben, que vaya jugando al tetrix y al acabar me diga que no entran más.»
29. **Cambios pedidos al cerrar.** El sentido de la mesa se elige en la app (+X/−X, +Y/−Y; se guarda como signo de `mesaLargo`/`mesaAncho`) y sustituye a la regla «alejándose del robot» del punto 26. Zona permitida de recogida: 200 mm por defecto. En `config_celda2_camara.json`, `recogida_estricta` = false (el PC avisa y va igualmente) porque paró dos veces con la caja a 82 y 141 mm del punto. Sin probar en el robot.
30. **Pendiente para la próxima puesta en marcha (≈ enero 2027):** probar en simulación «Ir a punto» con puntos característicos (y añadir `ConfL \\Off` en `IrAPunto`); elegir el sentido de la mesa; ajustar la pinza real (tiempos: `tiempoConv` bastante mayor que `tAgarre`; confirmación; agarre); mesa de depósito dinámica tipo Tetris, sin anunciar la capacidad al principio (revisar el modo «hasta llenar» que ya existe); recalibrar la cámara si se ha movido.
31. **Mesa dinámica («Tetris») y cajas a mano en simulación** (después del laboratorio). El modo «hasta llenar la mesa» pasa a ser el de por defecto (`modoTanda` = 1) y se elige en la app; en ese modo la app no dice cuántas caben y dibuja las cajas que el PC ha dejado de verdad. En simulación, «Las pongo yo»: antes de cada caja se escriben largo, ancho, alto, giro y posición del centro, y se pulsa PONER CAJA o «No vienen más». RAPID escribe la caja en `caja.csv` (8 campos) y la mesa en `mesa.csv`; el complemento CajasVariables pone en el 3D la caja en ese punto y redibuja la mesa. Probado: pruebas de la app (102 de lógica, 64 de pantalla con RAPID simulado) y del PC (316, con RAPID y puente falsos), y compilación del complemento. **Sin probar:** compilar el módulo RAPID y ver el 3D en RobotStudio.
32. **23-dic, primera prueba en RobotStudio de las cajas a mano.** El módulo nuevo se cargó y corrió, y el complemento redibujó la mesa al cambiar sus medidas. La app mostraba «Las pongo yo» pero RAPID tenía `cajasAMano` = FALSE (generó cajas automáticas) y la app había escondido CAJA EN POSICIÓN. Al llegar la primera caja el complemento dio `NullReferenceException`. Cambios: el botón y la opción de esperarlo valen también a mano; la app vuelve a buscar las PERS que faltaban y no da por puesto lo que RAPID no tiene; el complemento registra la traza del error. Sin probar otra vez en RobotStudio; la causa del `NullReferenceException` no se conoce.
33. **23-dic, segunda prueba y correcciones.** En RobotStudio las cajas a mano aparecían ya en el sensor, todas las cajas del 3D medían igual y el modo no se podía cambiar en marcha. El registro del complemento dio la traza: `NullReferenceException` en `Body.MoveToPart`, porque `CajaGrande` es una pieza solo con dibujo, sin sólido; ahora se estira el dibujo (lo que hace `Part.Scale`). RAPID prepara cada caja justo antes de colocarla (`caja.csv` de una línea también en las automáticas): las puestas a mano van por la cinta con su X, y quién las pone y cuántas son se pueden cambiar durante la tanda. El reparto llena desde la esquina de la mesa más cercana a la base: con la mesa de simulación y cajas de 200 × 200 × 160, la primera pasa de 782 a 310 mm de la base y caben 11 en vez de 12. Probado: pruebas de la app (103 de lógica, 65 de pantalla) y del PC, y compilación del complemento. **Sin probar:** el módulo RAPID nuevo y el 3D en RobotStudio.
34. **Este sistema de documentación:** `memoria/TFM_robotica_diario.md` (este fichero), `memoria/TFM_robotica_problemas_y_decisiones.md` y `memoria/evidencias_robotica/`, con una lista de lo que hay que guardar en el laboratorio.

**Decisiones.**
- Primer contacto con **posiciones fijas** medidas con el robot, no con la cámara; la cámara se recalibra tocando esquinas más adelante.
- La recogida se coloca **a mano en (858, 242)** y las alturas se **miden tocando** la superficie con los dedos («Tomar posición del robot»), no se teclean.
- «Ir a punto» se resuelve **en RAPID** (la app escribe unas PERS y RAPID mueve), no desde el PC por EGM: no necesita el puente y vale en Manual con el dispositivo de habilitación.
- Sin límites de alcance propios: que pare el controlador.
- Los datos que guarda la app viajan **con la carpeta de la app**.
- Cada parámetro que se mide con la pinza tiene su botón «Usar X/Y/Z del robot» (medir, no teclear) y el PC dice los parámetros a vigilar antes de mover (que un valor mal puesto se vea).
- La cámara solo se usa tras recalibrarla **tocando esquinas** en el laboratorio y comprobarla con la caja sobre la marca; la del 21-dic no vale.
- **El PC es estricto por defecto con la zona permitida**: un olvido en el JSON ya no puede mandar el robot a un punto equivocado.

**Datos medidos (de las pruebas, no del robot).** La batería de Python (contrato con RAPID, celda y puente) pasa entera sin pantalla, y las de la app: 96 de lógica y 62 de pantalla con jsdom, todas en verde.

**Evidencias.** Commits 54f5f72, bae91a8, 4cafb76, d3206ae, 20ca036, f069a13 y 58d25bb. Guías: `primer_contacto_posiciones_fijas.md` y `manual_hoy_22dic.md` (tabla de parámetros a vigilar en el paso 4).

**Para la memoria.**
- **[Diseño]** Arquitectura PC-puente-RAPID-app y por qué cada orden de movimiento va por donde va (EGM para el ciclo, RAPID para «Ir a punto»).
- **[Implementación]** `FuenteFija`, `IrAPunto` y la carpeta de datos de la app.
- **[Discusión]** Lecciones: validar la percepción contra una medida hecha con el robot antes de confiar en ella; un aviso no es un freno; no suponer el modelo del robot (el alcance salía de la simulación); poner a la vista, antes de cada ciclo, todos los parámetros que mueven el robot.

**Sin comprobar / pendiente.**
- **El RAPID nuevo no está compilado ni probado en el robot real** (no hay RobotStudio desde donde se desarrolla). Tampoco el guardado en `HOME/WebApps/CajaPinza/datos` en el controlador real.
- Modelo del robot (etiqueta) y alturas de las dos superficies.
- **Lo que tienes que guardar hoy en el laboratorio** (lista completa en `evidencias_robotica/LEEME.md` y en el manual): foto de la etiqueta del robot, de la celda y de las mesas con cinta métrica; capturas o fotos de la app (modo Ir a punto, Parámetros) y del *Event Log*; vídeo del primer ciclo; la carpeta de la app de vuelta, el backup del controlador, `puente.csv` y el texto de la consola del PC; las alturas medidas.

---

*(La siguiente entrada se añade debajo de esta línea.)*
