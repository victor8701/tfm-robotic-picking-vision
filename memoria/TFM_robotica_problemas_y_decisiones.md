# Fase robótica: problemas encontrados y decisiones tomadas

Catálogo ordenado por tema, alimentado por `TFM_robotica_diario.md` (que tiene el relato de cada día). Sirve para escribir los apartados de laboratorio, resultados y discusión sin tener que releer el diario. Cada fila lleva su prueba (fichero, mensaje o commit). Lo que no está comprobado se marca **[sin comprobar]**.

**Cómo se mantiene.** Al añadir una entrada al diario, se añade aquí una fila por cada problema o decisión nueva (siguiente número libre) y se enlaza con la fecha del diario.

## 1. Problemas

| Id | Fecha | Síntoma | Causa | Arreglo | Prueba | Etiqueta |
|---|---|---|---|---|---|---|
| P01 | 21-dic | Sin comunicación; la IP fija .6 sale como *Duplicate* y el tráfico va por la Wi-Fi | Tras el reparto DHCP del controlador (.6, luego .5), Windows detecta la .6 como duplicada | `Set-NetIPInterface -DadTransmits 0` en el adaptador y IP fija 192.168.125.6/24 | `ping` al controlador; `AddressState = Preferred` | [Laboratorio] |
| P02 | 21-dic | El módulo RAPID deja de compilar | «Reemplazar todo» cambió `MODULE` por `Local_IO_0_DO` | Corregido a mano. Regla: ediciones puntuales; el módulo del laboratorio se genera del del repositorio con cuatro cambios conocidos | Commit 094d0cb | [Laboratorio] |
| P03 | 21-dic | «El PC no está conectado a RAPID (T_COM)» | En el cortafuegos del controlador, `RapidSockets` estaba desactivado en las tres redes (`EnableOnPublicNet`, `EnableOnPrivateNet`, `EnableOnIONet`) | `EnableOnPrivateNet = true` y reinicio | Event Log: «Parámetro de configuración modificado SIO FIREWALL_MANAGEMENT» | [Laboratorio] |
| P04 | 21-dic | Recargar el módulo no cambia `ipPC` ni `confirmarPinza` | Las PERS que ya existen en el sistema no se sobrescriben al cargar el módulo | Cambiarlas desde la app o *Program Data* | Comportamiento observado | [Laboratorio] |
| P05 | 21-dic | Los motores no se encienden; el modo Auto se rechaza | Event Log 90525 (Safety Controller no permite el modo), 90865 (dispositivo de habilitación activo en Auto), 37001 (contactor Motores ENC) | Manual con el dispositivo de habilitación a medio recorrido | Event Log (hora del controlador, 24 min por detrás) | [Laboratorio] |
| P06 | 21-dic | El puente para con `desviacion_excesiva` en la aproximación | Protección propia del puente: desviación de rotación mayor que su límite (la de posición, 32 mm, estaba dentro de 40) | Límites de 2000 mm y 10 rad y espacio de ±1500 mm: lo demás lo para ABB | Commit 6a8d973; `evidencias_robotica/2026-12-21_consola_pc_ciclo_con_camara_desviacion_excesiva.txt` | [Laboratorio] |
| P07 | 21-dic | `fallo_pinza` al cerrar | El PC esperaba `PinzaCerrada`, que esta pinza no tiene; `confirmarPinza = TRUE` seguía guardado | *No esperar* y pausas de 1,5 s | `evidencias_robotica/2026-12-21_consola_pc_fallo_pinza.txt` | [Laboratorio] |
| P08 | 21-dic | El robot va a un punto muy distinto del de la caja | Calibración de la cámara «en casa» absurda (fx 9102 px, k2 −765, cámara a 6,46 m) y posición fuera de zona aceptada con «Voy igualmente»; alturas tecleadas sin medir | Primer contacto con posiciones fijas medidas con el robot; fuente sin cámara; alturas tocando con la pinza; `recogida_estricta` y línea «recoge en (x, y)» | Error de seguimiento 0,04 mm (el robot hizo lo ordenado); cámara a 640 mm de la marca y caja 1,44× mayor | [Laboratorio] [Discusión] |
| P09 | 22-dic | El PC rechazaría recoger a 891 mm (límite 790) | `alcanceMax = 790` sale de la cinemática del GoFa 0,95 m del controlador virtual; en el trabajo anterior la brida llegó a 1004 mm | `alcanceMax` editable en la app; confirmar el modelo en la etiqueta | Proyecto `rob_industrial` (cal2: 1004 mm) **[modelo sin comprobar]** | [Discusión] |
| P10 | 22-dic | La app nueva no aparece en RobotStudio | La copia que sirve el controlador virtual era la del 12-dic | Copiar la app y cargar el módulo del simulador tras cada cambio | Fechas de los ficheros de `HOME/WebApps/CajaPinza` | [Implementación] |
| P11 | 22-dic | La app dice «Caben 0 cajas» con la zona real y el PC sí la coloca | La estimación de la app deja el hueco de las mordazas por los cuatro lados; el planificador del PC, solo por los lados que agarra, y usa la junta en el otro | Zona de 460 mm para que ambas coincidan. **Pendiente:** unificar las dos cuentas | Colocación (50; 527,5) frente a (75; 517,5) estimada | [Implementación] |
| P12 | 21-dic (visto el 22) | Velocidad 100 mm/s en vez de 30, pausas de agarre y suelta a 0 s, confirmación de la pinza en *Esperar* y altura de la cinta tecleada: nada lo avisaba junto | Los parámetros se ponían y miraban de uno en uno, sin una lista de lo que hay que comprobar antes de mover | Tabla de 14 parámetros a vigilar (manual del 22-dic, paso 4), línea `PARAMETROS A VIGILAR` en la consola del PC y botones «Usar X/Y/Z del robot» | `evidencias_robotica/2026-12-21_parametros_de_la_app_guardados_en_el_laboratorio.csv`; commit 58d25bb | [Laboratorio] [Discusión] |

## 2. Decisiones

| Id | Fecha | Decisión | Alternativas | Motivo | Consecuencia |
|---|---|---|---|---|---|
| D01 | 21-dic | Sin protecciones propias de alcance ni de desviación | Mantenerlas o ampliarlas poco | El controlador ya vigila el robot y las propias bloqueaban las pruebas (decisión de Víctor) | Toda la vigilancia de movimiento recae en ABB |
| D02 | 21-dic | Sin confirmación de pinza: pausas fijas de 1,5 s al agarrar y soltar | Poner un sensor | La pinza solo tiene una salida | Un agarre fallido no se detecta **[sin comprobar]** |
| D03 | 22-dic | Primer contacto con posiciones fijas del trabajo anterior (recogida (858, 242), palé como zona de depósito) | Recalibrar la cámara en el laboratorio; teclear medidas con cinta | Medidas con el propio robot, misma base; la calibración necesita tiempo y acceso al robot | Hasta calibrar tocando esquinas no se usa la cámara |
| D04 | 22-dic | Fuente de caja fija en el PC (`percepcion.caja_fija`) | Reutilizar la fuente de simulación (CSV) | Que en modo real no se abra ninguna cámara ni se use ninguna calibración | Un ciclo real sin cámara; el PC avisa con `!!!` |
| D05 | 22-dic | Medir las alturas tocando con los dedos («Tomar posición del robot») | Teclear números | Las tecleadas fueron parte del fallo de P08 | Hay que hacerlo en cada cambio de mesa |
| D06 | 22-dic | «Ir a punto» como modo de la app y orden en RAPID (`IrAPunto`) | Moverlo desde el PC por EGM; usar el *jog* de RWS | No necesita el puente, vale en Manual con habilitación y se ve en la app **[RAPID sin compilar ni probar en el robot]** | Solo vale con RAPID esperando INICIAR TANDA |
| D07 | 22-dic | Los datos de la app van en su propia carpeta (`HOME/WebApps/CajaPinza/datos`) | Seguir en `$HOME/parametros` | Que vuelva todo al traer la carpeta de la app | Hay que traer la carpeta antes de volver a copiar la app |
| D08 | 22-dic | Documentar el proceso en `memoria/` con un diario y este catálogo | Un documento aparte o escribirlo todo al final | Se olvida lo que pasa en el laboratorio; el repositorio ya guarda `memoria/` | Mantenimiento al cierre de cada bloque |
| D09 | 22-dic | Un botón «Usar X/Y/Z del robot» junto a cada parámetro que se mide con la pinza | Teclear los números; botones de grupo que cambian tres campos | Medir tocando y no cambiar más campos que el que se mide | Solo con RAPID parado o esperando INICIAR TANDA |
| D10 | 22-dic | El PC escribe los parámetros a vigilar antes de mover | Confiar en que se miren en la app | Un valor mal puesto lleva el robot a otro sitio sin avisar (P08, P12) | Una línea más en la consola; no bloquea nada |

## 3. Lecciones aprendidas (borrador para la discusión)

1. **Validar la percepción contra una medida hecha con el robot** antes de fiarse de ella: un error de reproyección bajo no demuestra que la relación cámara-robot sea correcta.
2. **Un aviso no es un freno.** Si algo no debe ocurrir (mover el robot a un sitio que la app no espera), que sea un error y no una línea de texto.
3. **Medir, no suponer:** el modelo del robot, el alcance y las alturas se habían dado por buenos desde la simulación.
4. **Los valores guardados (PERS) no se actualizan al recargar el código.** Hay que cambiarlos donde viven.
5. **Una sola fuente de verdad para lo que se despliega:** las copias de la app y del módulo en cada sitio se desincronizan si no se copian siempre.
6. **Poner a la vista, antes de cada ciclo, todos los parámetros que mueven el robot** y compararlos con una lista: ayer se miraron de uno en uno y se escaparon cuatro.
7. **Documentar durante la visita, no después:** las guías escritas mientras se trabajaba (siete commits el 21-dic) son lo que mejor recuerda qué pasó.
