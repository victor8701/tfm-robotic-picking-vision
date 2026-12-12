# Encargo para la visita 1 al laboratorio (martes 15-dic-2026)

## Contexto

El martes se prueba por primera vez la celda en el laboratorio: un GoFa (OmniCore, RobotWare 7) con pinza, una webcam USB y una caja con cuerda. El robot debe identificar la caja con la cámara, agarrarla por la cuerda y dejarla en otra mesa. El PC es un portátil Windows con el puente EGM y `celda.ciclo`; la app CajaPinza corre en el FlexPendant. En el laboratorio cambian la red, la cámara, la pinza y todas las medidas respecto a la simulación.

**Plazo:** terminado y probado en el controlador virtual de RobotStudio antes del martes (lo ideal, el lunes 14).

## Reglas generales

- La simulación sigue funcionando igual: todo valor nuevo tiene un valor por defecto que mantiene el comportamiento actual.
- Tests de Python y de JS en verde, con tests nuevos para la lógica nueva.
- La CLAVE de la cámara del móvil no va en ficheros ni documentos (`TU-CLAVE`). Grep antes de commitear.
- El puente EGM sigue en semántica `absoluta`.

## Orden de trabajo

| # | Tarea | Prioridad |
|---|---|---|
| 1 | Subir todo lo pendiente | Imprescindible |
| 2 | Script de configuración de red | Imprescindible |
| 3 | RAPID y planificador: pinza, carga, soltar, `ipPC` | Imprescindible |
| 4 | Botón abrir/cerrar pinza en la app | Muy recomendada |
| 5 | Mesa y cuerda en la app | Puntos 1–3 imprescindibles; el resto, recomendado |
| 6 | Avisos al arrancar el PC | Recomendada |
| 7 | App de cámara | Mínimo: apartados 1 y 3; el resto si hay tiempo |
| 8 | Tomar posición del robot y valores de la visita | Si hay tiempo |

---

## 1. Subir todo lo pendiente

Estado el 12-dic: la rama `robotica-un-robot` tiene 4 commits sin subir, unos 11 ficheros modificados (app del FlexPendant, `cuerda_altura` en `celda/config.py` y `planificacion.py`, tests, complemento `CajasVariables`, `memoria/Estado_arte.md`) y varios sin seguimiento (`config_celda_lab.json`, las hojas de `docs/visita_1_*`, `tablero.png`, `ParaBinAddins2023/`, dos ficheros de `memoria/`).

1. Pasar los tests de Python y de JS.
2. Grep de la URL del móvil (`onrender.com/c/`): ningún fichero pendiente puede llevar la CLAVE. El 12-dic ninguno la tenía; repetirlo justo antes de commitear.
3. Revisar el diff de `ruta_caja_csv.txt` (ruta personal) y de `Addin.cs`/`.csproj`; decidir si entran `ParaBinAddins2023/` (8 KB) y los PNG.
4. Commits por temas y `git push origin robotica-un-robot`.

**Hecho cuando:** `git status -sb` no muestra `ahead` ni pendientes y un clon limpio trae `config_celda_lab.json` y `cuerda_altura`.

## 2. Script de configuración de red

Crear `robotica/scripts/configurar_lab.ps1` (PowerShell de Windows). La IP del portátil, vista desde el robot, va hoy en tres sitios que apuntan a la simulación; el script debe dejarlos todos listos con una sola IP de entrada.

**Entrada:**
- `-Controlador <IP>` (p. ej. `192.168.125.1`): busca el adaptador del portátil cuya subred contiene esa IP y usa su IPv4. Si no hay ninguno, error claro (cable, adaptador o IP fija sin poner). Si hay varios, pide elegir.
- `-Ip <IP>`: la IP del portátil, explícita.
- Sin parámetros: lista los adaptadores con su IPv4.

**Con la IP del portátil (`$ip`), escribe en `salida_lab/` (añadir a `.gitignore`), sin tocar los originales de la simulación:**
1. Copia de `MOD_CajaPinza.mod` con `ipPC` = `$ip`.
2. Copia de la configuración del puente (la de Windows; ruta en `comandos.md` §0) con `rapid.ip` = `$ip`, `ip_control` = `127.0.0.1` y `ip_controlador` = IP del controlador (si se dio). `ip_control` debe ser `127.0.0.1` porque puente y PC corren en Windows; el script de `comandos.md` §0 lo pone en la IP de WSL y no debe usarse en el laboratorio.
3. UdpUc: nombre `EGMsensor`, dirección remota `$ip`, puerto remoto 6511. Generar un `.cfg` de comunicación para cargarlo con RobotStudio; si no se puede generar, imprimir los valores para teclearlos. Corregir `docs/configuracion.md`, que lo llama `EGM`: el módulo usa `EGMsensor` (`nombreUdp`).
4. Comprobar que `puente.host` de `config_celda_lab.json` es `127.0.0.1` (avisar si no).

**Cortafuegos (pide administrador):** reglas de entrada **TCP 5010** y **UDP 6511**, solo desde la IP del controlador, con nombre propio para no duplicarlas. `-Quitar` las borra.

**Comprobaciones y salida:** ping al controlador, puertos 5010 y 6511 libres, reglas creadas. Termina imprimiendo qué cargar en el robot y en qué orden (módulo, configuración, **reiniciar el controlador**).

**Modos extra:**
- `-Casa`: usa la IP real del portátil (Wi-Fi o Ethernet) en lugar de `127.0.0.1` para ensayar con el controlador virtual de RobotStudio que T_COM y EGM conectan por red.
- `-Local`: vuelve a la configuración de simulación.

**Fuera de alcance:** cargar nada en el robot.

**Hecho cuando:** `.\configurar_lab.ps1 -Controlador <IP>` deja todo listo y el ensayo con `-Casa` acaba con el puente mostrando «primer datagrama» y RAPID conectado.

## 3. RAPID y planificador

**3.1 `ipPC` editable.** En `MOD_CajaPinza.mod`, cambiar `CONST string ipPC` por `PERS string ipPC := "127.0.0.1"`, editable desde el FlexPendant sin recargar el módulo.

**3.2 Confirmación de pinza opcional.** Añadir `PERS bool confirmarPinza := TRUE`, con interruptor en la sección de pinza de Parámetros (modo técnico).
- Con `FALSE`, T_COM activa o desactiva `PinzaCerrar` sin esperar `PinzaCerrada`; espera `tAgarre` (al cerrar) o `tSuelta` (al abrir), con un mínimo de 0,5 s, y contesta `cerrada` o `abierta`. Nunca `fallo_pinza`.
- La tarjeta «Pinza» de la app muestra «Sin confirmación (espera fija)» en vez de error o «SIN CONFIRMACIÓN».

**3.3 Soltar por encima de la mesa.** Hoy la caja baja hasta `z_mesa + h` (`planificacion.py`: `z_dep`, línea ~330, y `z_deposito`, ~403). Añadir `PERS num holguraSuelta` (mm, por defecto 0 para no cambiar la simulación; 10 en el laboratorio) y usar `z_mesa + h + holguraSuelta` en ambos sitios. El PC y el port de JS de la app la leen de RAPID, igual que el resto (ver tarea 5).

**3.4 Carga de la pinza.** Hoy `MoveJ pStart/pSeguroBrida` y `EGMActPose` usan `tool0`, sin la masa de la pinza. Declarar la pinza como carga sin cambiar las coordenadas que manda el PC (que son de la brida):
- Definir un `PERS tooldata` con el TCP en la brida (`[0,0,0]`) y la carga de `herrPinza` (hoy 0,5 kg, centro de gravedad `[0,0,50]`); masa y centro de gravedad deben poder editarse, porque el laboratorio dará los reales.
- Usarlo en `MoveJ`, `MoveAbsJ` y en `EGMActPose` (opción `\Tool`; verificar la sintaxis en la versión de RobotWare).
- Comprobar en el controlador virtual que el robot llega a las mismas posiciones que antes.

**Hecho cuando:** los cuatro puntos funcionan en el controlador virtual con sus valores por defecto (simulación sin cambios) y con los del laboratorio (`confirmarPinza = FALSE`, `holguraSuelta = 10`).

## 4. Botón abrir/cerrar pinza (app CajaPinza)

**Dónde:** tarjeta «Pinza», junto a las luces de orden (`PinzaCerrar`) y confirmación (`PinzaCerrada`) que ya tiene. Botón visible solo en modo técnico.

**Qué hace:**
- «Cerrar» pone `PinzaCerrar` a 1 y «Abrir» a 0, como RAPID.
- Muestra el tiempo hasta la confirmación («confirmada en 0,8 s») o «SIN CONFIRMACIÓN» pasados `tMaxPinza` (3 s). Con `confirmarPinza = FALSE` (tarea 3.2), no espera confirmación.

**Cuándo se puede pulsar:** solo con RAPID parado y fuera de una tanda, sea simulación o real (el mismo criterio que hoy habilita los ajustes de la tanda, `ajustesEditables()`). Gris, con el motivo, mientras corre.

**Cómo:** escribir la señal por RWS desde la app (`setSignalValue` de `rws-api/omnicore-rws.js`; `PinzaCerrar` tiene `Access All` en `EIO.cfg`). No sirve una variable PERS para que la lea RAPID: con el programa parado nadie la lee. Si el controlador no deja escribir (modo, permisos), mostrar el motivo.

**Seguridad:** pedir confirmación antes de actuar («Se moverá la pinza: manos fuera»).

**Configurable:** los nombres de las señales deben poder cambiarse, por si la pinza real usa dos salidas (abrir y cerrar) en vez de una.

**Hecho cuando:** en el controlador virtual la luz de confirmación sigue al botón, y el botón está gris con un ciclo en marcha (simulación y real) y se activa al parar.

## 5. Mesa y cuerda en la app

La pestaña **Mesa** (modo técnico) ya permite teclear esquina X/Y, altura, largo, ancho, giro y hueco (PERS `mesaX0`…`mesaJunta`), dibuja los sitios y la zona inalcanzable, y bloquea INICIAR si la tanda no cabe. RAPID manda esos valores al PC al empezar la tanda: `mesa` y `z_mesa` de `config_celda_lab.json` son solo valores de arranque.

**Convención (escribirla en la ayuda de la pestaña):** cotas desde el origen de la base del robot (X hacia delante, Y a la izquierda, Z hacia arriba desde el plano donde está atornillada). La «primera esquina» es la de **x e y menores**; el largo va hacia +x, el ancho hacia +y y `giro` (antihorario) gira la zona sobre esa esquina.

**Límites que aplica hoy el PC** (con caja de 120 mm y cuerda de 40 mm): superficies de −160 a +400 mm sobre el plano de la base (cambia con el alto de la caja), hasta 790 mm del eje y con x, y entre −600 y 800 mm. No hay radio mínimo.

**Cambios:**
1. **Altura negativa.** `mesaZ` no admite menos de 0 en la app (`logica.js`, `CAMPOS`). Bajar el mínimo a −500, como `zCinta`.
2. **La cuerda y la holgura de soltar a RAPID y a la app.** Hoy `cuerda_altura_mm` solo está en el JSON del PC; el dibujo, el «cabe» y el bloqueo de INICIAR usan el agarre por paredes (`agarre*`) y pueden contradecir al PC.
   - Añadir como ajustes de RAPID (campos en Parámetros) un modo de agarre «cuerda» con su altura sobre la tapa (propuesta: un tercer `agarreModo` que reutilice `agarreHundimiento` como altura, sin cambiar el mensaje `agarre:`) y `holguraSuelta` (tarea 3.3).
   - El PC los lee de RAPID. Si RAPID no manda el modo cuerda, el comportamiento es el actual.
   - El port de JS del planificador en `logica.js` usa los mismos valores (`test_flexpendant.py` ya compara constantes con el PC: ampliarlo).
3. **Que no bloquee de más.** En modo técnico, «la tanda no cabe» pasa a ser un aviso con opción de iniciar igualmente; en operario sigue bloqueando.
4. **Mensajes con causa.** Hoy el PC dice «No encuentro ningún sitio…» tanto si la mesa está fuera de alcance como si la altura sale de rango o la caja no cabe. Decir cuál.
5. **Probar** en el controlador virtual con valores del laboratorio: mesa pequeña (~50×40 cm), baja (altura negativa), cerca de la base y pegada al límite de 790 mm. Si es posible, también en un FlexPendant real (la app no se ha probado en uno).

**Hecho cuando:** con esquina (x, y, z) y dimensiones tecleadas, el dibujo de la app y el PC coinciden en dónde cae la primera caja, el modo cuerda da el mismo resultado en ambos, y los rechazos dicen su causa.

## 6. Avisos al arrancar el PC (`celda.ciclo`)

Al arrancar, imprimir en consola, antes del primer movimiento:
- **Agarre:** «AGARRE: CUERDA +40 mm sobre la tapa» o «AGARRE: PAREDES (modo …)».
- **Calibración de la cámara:** «MEDIDA» (viene de la calibración con tablero) o «APROXIMADA» (modelo cenital aproximado), esta última como aviso destacado.
- **Resolución:** la configurada, la calibrada y la que entrega la cámara.
- **Alturas usadas:** `z_cinta`, `z_mesa`, alto de la caja, `h` = alto + cuerda y `holguraSuelta`.

**Hecho cuando:** las cuatro líneas salen siempre, con un test que comprueba el texto.

## 7. App de cámara

`calibracion.app_camara` ya es una ventana (Tkinter) con imagen en vivo y cuatro pestañas: Tablero, Cámara (≈15 fotos), Posición (centro del tablero en casa, o esquinas tocadas con el robot) y Probar (cajas identificadas y coordenadas de cada clic; guarda `camara.json`). Ampliarla para que se metan las **medidas reales** y todo lo demás se configure solo. Solo modo color.

1. **Sin comandos.** Se abre con doble clic (acceso directo o `.bat`). Recuerda cámara, resolución y último guardado; la resolución se elige en la ventana (hoy, `--indice`, `--tam` y `--salida`).
2. **Medidas reales como campos:** lado del cuadro del tablero (con regla), altura de la superficie de recogida, alto de la caja, largo × ancho de la caja de prueba, y dónde está el tablero (en casa) o las esquinas tocadas (en el laboratorio).
3. **Detección en vivo.** Hoy «Probar» fija el modo color con el marrón por defecto (`app_camara.py:552`). Añadir controles cuyo efecto se vea al instante, con la imagen y la máscara lado a lado:
   - Color marrón/negro y rango HSV (deslizadores H, S y V mín–máx) con cuentagotas: clic sobre la caja rellena el rango.
   - Área mínima, lado mínimo y limpieza de la máscara.
   - Alto de la caja (`alto_mm`).
4. **Lo que lee el programa, en vivo:** contorno y rectángulo dibujados; centro (x, y) en mm, giro, largo, ancho, alto y confianza; aviso si la caja toca el borde de la imagen. Junto a las medidas reales tecleadas, el **error en mm** (mediana de ≈10 imágenes), en verde si es < 10 mm.
5. **Estado siempre visible:** calibración «APROXIMADA» o «MEDIDA» (con su error).
6. **«Guardar todo»:** escribe `camara_lab.json` y la sección `camara` de `config_celda_lab.json` (`calibracion`, `origen` con índice y resolución de esta misma sesión, `modo`, `color` o `hsv_*`, `alto_mm`), con copia del anterior. La altura de la superficie y el punto de recogida los manda RAPID (se teclean en la app del FlexPendant): la ventana los muestra y avisa si no coinciden con los que usó.

**Hecho cuando:** alguien que no la ha usado calibra la webcam en ≤ 20 min, la caja de prueba sale con error < 10 mm y `config_celda_lab.json` queda escrito sin editar nada a mano. Probar con la webcam del portátil y con el móvil (`--url`), con la caja y su cuerda sobre madera, blanco y gris y con luz de tubo.

## 8. Tomar posición del robot y valores de la visita (app CajaPinza)

**8.1 «Tomar posición del robot».** Botón junto a cada grupo de campos:
- Recogida X/Y y `zCinta`.
- Mesa: esquina X/Y y `mesaZ`.
- Punto de espera X/Y/Z.

Lee por RWS la posición del TCP de `herrPinza` respecto a la base del robot (`robtarget` de ROB_1 con esa herramienta) y rellena los campos. Mostrar el valor leído y pedir confirmación antes de escribirlo; respetar los rangos de cada campo. Solo en modo técnico y con RAPID parado. Requiere que `tcpZ` sea el real: medirlo antes de tomar posiciones.

**8.2 «Valores de la visita».** Botón en Parámetros (modo técnico, con los ajustes editables) que pone: modo Real, 1 caja, velocidad 30 mm/s, recogida por cámara (`recogidaModo`) y `holguraSuelta` = 10.

**Hecho cuando:** en el controlador virtual, mover el robot con el joystick y pulsar el botón rellena el campo con la posición correcta; el botón de valores deja esos cinco ajustes y no toca el resto.
