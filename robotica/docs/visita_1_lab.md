# Visita 1. En el laboratorio, paso a paso

**Único objetivo:** el robot real detecta una caja con la webcam USB, la coge por la **cuerda** del centro de la tapa y la deja en la mesa. Un brazo, una caja, solo el Modo 1.

**Sin cámara (22-dic): [primer_contacto_posiciones_fijas.md](primer_contacto_posiciones_fijas.md)**: la caja en un punto conocido, con las posiciones del trabajo de Robótica Industrial, hasta calibrar la cámara tocando esquinas (Bloque 5).

Lo de casa (pruebas y preparativos) está en [visita_1_casa.md](visita_1_casa.md). Este documento es **solo lo del laboratorio**, ordenado para que **lo primero no necesite el robot**: nada más llegar avisas al tutor y, mientras el técnico prepara el controlador, tú ya vas calibrando la cámara.

**Reglas del día:** primer ciclo a **30 mm/s** y con la **mano en el paro**. Guarda `registros/puente.csv`, la consola, fotos y vídeo (valen para la memoria). Si un bloque falla, **para y anota**: no se salta al siguiente. Los comandos de PowerShell se copian **enteros** (el `cd` va dentro de cada bloque).

| Bloque | Qué | ¿Robot? | Tiempo orientativo |
|---|---|---|---|
| **0** | Llegada: avisar al tutor, portátil y red | No | 10 min |
| **1** | **La cámara sin robot**: fijarla, calibrar «en casa», detectar la caja y medir el error | **No** | 45–60 min |
| **2** | Leer el controlador (no se mueve nada) | Conectado, parado | 20 min |
| **3** | Cargar el programa en el controlador | Conectado, parado | 40 min |
| **4** | Parámetros y medir la celda | En manual | 30 min |
| **5** | Calibración **MEDIDA** de la cámara tocando esquinas | En manual | 30 min |
| **6** | La primera caja | **Sí** | 30 min |

---

## Bloque 0. Llegada (10 min)

- [ ] **Avisa al tutor** de que ya estás. Dile que empiezas por la cámara, que no necesita el robot.
- [ ] Confirma con el técnico los permisos y las respuestas a las preguntas de [visita_1_casa.md](visita_1_casa.md) (RobotWare, EGM, Multitasking, pinza, red).
- [ ] Abre el portátil y deja a mano: webcam y cable, tablero **A3**, caja con cuerda, flexómetro, cinta y cartulina lisa.

## Bloque 1. La cámara, sin robot (45–60 min)

Todo esto se hace con la cámara y el portátil. El robot puede estar apagado o en manos del técnico.

**Qué se puede comprobar sin robot y qué no.** El **tamaño** de la caja (largo, ancho) y que el resultado sea **estable** sí: no dependen de dónde está el robot. La **posición absoluta** (X, Y en mm desde la base) **no es fiable** hasta el Bloque 5, cuando se tocan las esquinas del tablero con el robot. Hasta entonces la calibración dirá **APROXIMADA**: es lo esperado.

1. **Fija la webcam cenital sobre la marca donde irá la caja**, mirando recto hacia abajo, y **no la muevas** después de calibrar. Cámara y soporte a ≥ 900 mm de la base o fuera del recorrido del brazo. **Mide con el flexómetro la altura de la lente a la superficie y anótala** (sirve de comprobación).
2. **Abre la ventana.** Se abre desde `C:\` para que Windows no avise de rutas UNC:

```powershell
cd C:\
\\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica\scripts\app_camara.bat
```

   Elige la webcam (la ventana recuerda la cámara y la resolución) a **1920×1080**. Si dudas de qué escribir en una casilla, pulsa **«¿Qué escribo en esta pestaña?»** (arriba a la derecha), o mira la [referencia](#referencia-qué-escribo-en-cada-casilla-de-la-ventana-de-la-cámara) del final.
3. **Pestaña 1 Tablero:** Columnas **9**, Filas **6** (esquinas interiores), Cuadro = lo que mediste con regla en el **A3** (unos 35 mm). Pon el A3 **tendido y plano** sobre la superficie de recogida, **entero en la imagen** y sin brillos. Debajo del aviso de «tablero detectado», el tamaño de los cuadros tiene que salir **verde** (20 px o más); si sale naranja o rojo, acerca la cámara o sube la resolución.
4. **Pestaña 2 Cámara (intrínsecos):**
   - Si es **la misma webcam y la misma resolución** que en casa, lo más rápido: **«Usar los intrínsecos de un camara.json anterior…»** → `celda\camara_lab.json` (en casa salió con 9 fotos y 0,1 px de error).
   - Si no, **unas 15 fotos** del tablero moviéndolo e inclinándolo, y «Calcular los intrínsecos» (bueno: error < 0,5 px).
   - Sin fotos y sin saber el campo de visión: escribe la altura que mediste en **Altura de la cámara** y pulsa **Calcular el °**.
5. **Pestaña 3 Posición → «En casa»:** Centro X = **700**, Y = **0** (provisional: la marca real se mide en el Bloque 5), Giro 0 si el tablero está recto, y Altura z = **0** (provisional también). «Calcular la posición de la cámara». Saldrá **APROXIMADA**.
6. **Pestaña 4 Detección:** quita el tablero y pon **la caja con su cuerda sobre la marca**, con la **luz del laboratorio**. Elige el color (marrón, negro o cuentagotas pinchando en la caja) hasta que la máscara sea una **mancha blanca limpia**; la cuerda **no** debe cambiar el contorno ni el centro. Escribe el **alto real** de la caja (la webcam no lo mide).
7. **Pestaña 5 Probar y guardar:** teclea el **largo y el ancho reales de la tapa**. El error tiene que salir **en verde (< 10 mm)**. Mueve y gira la caja en 3 sitios y mira que se mantiene. Pulsa **Congelar imagen** para leer los números sin que cambien.
8. **Guardar todo.** Deja `celda\camara_lab.json` y la sección `camara` de `celda\config_celda_lab.json` (con copia de lo anterior).

**Seguir si:** el tamaño sale en verde y estable. **Si no:** luz difusa, caja sobre una cartulina lisa de otro color, webcam sin moverse; si el error es siempre un 5–10 % de más o de menos, casi seguro es el campo de visión o el alto de la caja. Anota qué pasa.

## Bloque 2. Leer el controlador (no se mueve nada)

- [ ] Conecta el cable. En PowerShell mira qué IP tiene tu portátil por ese cable (el adaptador USB-Ethernet, no la Wi-Fi ni la `172.x` de WSL) y haz ping al controlador:

```powershell
cd C:\
ipconfig
ping 192.168.125.1
```

  Cambia `192.168.125.1` por **la IP del controlador** (ver el recuadro de abajo). Si no hay ping: cable, IP fija sin poner o firewall (algunos controladores no contestan al ping).

**La IP del controlador. `192.168.125.1` es solo la del puerto de servicio; no es «la IP del robot».** El controlador tiene una IP por cada puerto de red y la que vale es la de **la red a la que va tu cable**:

| Tu cable va a… | IP del controlador | Tu portátil |
|---|---|---|
| El puerto **SERVICE** del controlador | `192.168.125.1` (fija, de ABB) | Recibe sola una `192.168.125.x` (DHCP): míralo en `ipconfig` |
| La red del laboratorio (puerto WAN o un switch) | **La que haya puesto el laboratorio**, otra | Hace falta una IP fija en esa red |

Cómo saber cuál es: (1) **pregúntaselo al técnico**, que es lo más seguro; (2) si `ipconfig` te da una `192.168.125.x` en el adaptador del cable, estás en el puerto de servicio y es `192.168.125.1`; (3) RobotStudio → Controlador → Añadir controlador **lista los controladores que ve, con su IP**; (4) en el FlexPendant, en la información del sistema / red; (5) si no la sabes: en el Bloque 3 da tu IP con `-Ip <IP del portátil>` en lugar de `-Controlador`; el puente no filtra por origen y su consola dice `primer datagrama de X:Y`, donde **X es la IP del controlador**.

**Para qué se usa:** para el ping, para que RobotStudio lo encuentre, para que `configurar_lab.ps1` elija el adaptador correcto y para que el puente **acepte solo los datagramas EGM que vienen de esa IP** (si no coincide, el puente los marca `ignorado` y no pasa nada). **No** la usa RAPID para hablar con el PC: T_COM se conecta a la IP **del portátil**.
- [ ] Conecta RobotStudio al controlador (pestaña Controlador → añadir controlador; los menús pueden variar un poco, pregunta al técnico). Anota **versión de RobotWare** y **modelo del GoFa**.
- [ ] **Opción EGM instalada** (689-1 en la hoja de visita, 3124-1 en RobotWare 7): confirmarlo con el técnico. Es lo que decide si hay ciclo o solo parte de visión.
- [ ] **Haz la copia de seguridad del controlador** (RobotStudio → Controlador → Backup → Create Backup) antes de cargar nada.
- [ ] **Cómo se abre y cierra la pinza real:** qué salida digital la gobierna y qué entrada confirma que está cerrada. Anota los nombres.

**Cómo averiguar las señales de la pinza.** El módulo la maneja con **una salida digital** (`PinzaCerrar`: 1 cierra, 0 abre) y espera **una entrada digital** de confirmación (`PinzaCerrada`: 1 cuando está cerrada, 0 al abrir). Esos dos nombres son de la simulación: hay que poner los reales.

1. **Pregunta al técnico:** «¿Qué salida digital cierra y abre la pinza? ¿Qué entrada confirma que está cerrada? ¿Es de nivel (1 cierra, 0 abre) o tiene dos salidas, pulsos, bus de campo o un add-in del fabricante?»
2. **Míralas en el controlador.** FlexPendant → menú → **Entrada/Salida**. Ojo: la primera pantalla, «I/O Networks», solo lista las **redes** (EtherNetIP…); las señales están en el menú ≡ de arriba a la izquierda, en **Signals** (y los dispositivos de cada red, en **Devices**). Ahí salen con su nombre y valor: mira las salidas digitales `DO` y las entradas `DI`. O RobotStudio → Controlador → Configuración → **I/O System → Signal**: da el tipo y el dispositivo al que están conectadas. Busca nombres de pinza o de la herramienta (gripper, pinza, tool…).
3. **Pruébalas con cuidado:** robot parado, nada entre los dedos y las manos fuera. En la app, tarjeta **Pinza → Señales…**: escribe el nombre de la salida candidata y pulsa **Cerrar / Abrir** (RAPID parado). Si la pinza se mueve, es esa; la entrada que cambia al cerrar es la confirmación. **Ese panel solo sirve para probar y para los indicadores de la app**: los nombres se guardan en el navegador del FlexPendant y **RAPID no los lee**. Para el ciclo hay que cambiarlos también en el módulo (paso 4).
4. **Reemplaza en el módulo** (Bloque 3, paso 2). **Ojo: `PinzaCerrar` está dentro de `PinzaCerrada`.** Si reemplazas `PinzaCerrar` a ciegas, `PinzaCerrada` queda como `<nombre nuevo>da`. Reemplaza **primero `PinzaCerrada`** y después `PinzaCerrar`, o marca «palabra completa». `PinzaCerrar` por la salida real (4 apariciones) y `PinzaCerrada` por la entrada real (7), con «Reemplazar todo». La primera tiene que ser un `DO` y la segunda un `DI`. **Cambiar el nombre solo funciona si, además:** (a) **1 cierra y 0 abre** (si la pinza real está al revés, abrirá cuando debe cerrar: míralo en el paso 3); (b) la entrada vale **1 cuando está cerrada y 0 al abrir**, y también cuando agarra algo **tan fino como la cuerda** (si es «pieza detectada», puede no subir nunca: usa «No esperar»); (c) el módulo pasa **Check Program** en las dos tareas; y (d) las demás señales que nombra el módulo existen (Bloque 3, paso 3).

   **Nunca «Reemplazar todo» en el editor de RAPID de RobotStudio con un texto corto como `module` o `PinzaCerrar`:** el 21-dic rompió el módulo del robot real (`SetDO module1`, y la cabecera de `Wizard_Data` pasó a `Local_IO_0_DO`). Si hay que corregir un nombre en el controlador, busca la palabra y cámbiala a mano, o recarga el módulo preparado de `lab_carga` (recargar devuelve los ajustes a los valores del fichero).

   **Caso real de este laboratorio (21-dic): salida `Local_IO_0_DO1` y sin sensor de pinza cerrada.** Está hecho en `C:\Users\Viktor\Desktop\TFM_RAPID\lab_carga\MOD_CajaPinza.mod` (el original está al lado como `MOD_CajaPinza.mod.original`): solo cambian 3 líneas: `SetDO PinzaCerrar, 1` y `SetDO PinzaCerrar, 0` pasan a `SetDO Local_IO_0_DO1, 1/0` (líneas 787 y 817), y `confirmarPinza` arranca en `FALSE` (línea 225). `PinzaCerrada` no se toca: la crea `EIO.cfg` como señal virtual y, sin confirmación, RAPID nunca la mira. En la app: Parámetros → Pinza y agarre → **«Pausa al agarrar»** y **«Pausa al soltar»** = lo que tarde la pinza en cerrar/abrir del todo (empieza con 1,5 s: con 0 espera 0,5 s y puede subir la caja sin haber cerrado). Esas pausas, y «Confirmación = No esperar», **se pierden si recargas el módulo con otro valor**.
5. **Si no hay entrada de confirmación:** «Confirmación de la pinza = No esperar». Pero el módulo **no carga si nombra una señal que no existe** en el controlador: deja `PinzaCerrada` y carga `rapid\cfg\EIO\EIO.cfg` en modo «Load parameters if no duplicates», que crea las virtuales que falten.
6. **Si la pinza no se maneja así** (dos salidas, pulsos, o instrucciones/add-in del fabricante), cambiar nombres no basta: hay que adaptar dos sitios del módulo (cerrar, hacia la línea 787, y abrir, hacia la 817). Anota cómo se maneja y se adapta.

**Seguir si:** hay EGM y se sabe cómo se cierra la pinza. **Si no hay EGM:** parar el ciclo aquí; con el Bloque 1 y el 5 ya hay parte de visión.

## Bloque 3. Cargar el programa

Es la parte con más riesgo: es un controlador ajeno.

1. **Genera los ficheros con la IP.** `-Controlador` es la IP del controlador; el script busca tu adaptador en esa red y usa su IP:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
powershell -ExecutionPolicy Bypass -File .\scripts\configurar_lab.ps1 -Controlador 192.168.125.1
```

   (**Cambia `192.168.125.1` por la IP del controlador que anotaste en el Bloque 2.** Si no la tienes: `-Ip <IP del portátil>` en lugar de `-Controlador`.)

   Escribe en `salida_lab\` (`MOD_CajaPinza.mod`, `config.celda.json`, `SIO_EGMsensor.cfg`). Las reglas del cortafuegos necesitan **PowerShell como administrador**: si no lo eres, repite el mismo comando en una de administrador. **Deja `ip_control` del puente en `127.0.0.1`** (lo pone el script): el PC lo busca ahí. **No ejecutes** el apartado 0 de `comandos.md` (lo cambia por la IP de WSL y el PC deja de ver el puente).

2. **Señales de la pinza.** El ciclo usa **`PinzaCerrar`** (salida) y **`PinzaCerrada`** (entrada), escritas en el módulo. Antes de cargarlo, abre `salida_lab\MOD_CajaPinza.mod` con el Bloc de notas y **busca y reemplaza** esos dos nombres (**ojo: `PinzaCerrar` está dentro de `PinzaCerrada`: reemplaza primero `PinzaCerrada`, o marca «palabra completa»**) por los de las señales reales (el original del repositorio no se toca). Si la pinza no da confirmación: en la app, Parámetros → *Pinza y agarre* → «Confirmación de la pinza» = **No esperar**. La caja `Señales…` de la tarjeta Pinza solo cambia qué señal mueven los botones **Cerrar/Abrir de la app**, no lo que usa RAPID.
3. **Las otras señales** (`CajaEnRecogida`, `CintaMover`, `FinCajaEGM`, `CajaPos01…12`) también las nombra el módulo. Si no existen en el controlador, cárgalas con `rapid\cfg\EIO\EIO.cfg` en modo **«Load parameters if no duplicates»** (añade las que faltan). **Nunca** «Delete existing parameters before loading» en un controlador ajeno: borraría sus señales.
4. **Configuración del dispositivo UDP:** RobotStudio → Controlador → Configuración → Comunicación → clic derecho → **Cargar parámetros** → `salida_lab\SIO_EGMsensor.cfg` (reemplazar duplicados).
5. **Módulo:** en `T_ROB1` y en `T_COM` borra el `MOD_CajaPinza` anterior y carga `salida_lab\MOD_CajaPinza.mod` en las dos. **Check Program** en las dos. Si no existe `T_COM`, hace falta la opción Multitasking y cargar `SYS.cfg` (manual_robotstudio, paso 4).
6. **App:** copia la carpeta `flexpendant\CajaPinza` a `HOME\WebApps\CajaPinza` del controlador (RobotStudio → Controlador → transferencia de archivos / File Transfer; si no la encuentras, pídele al técnico que la copie o usa el pendrive). La app aparece **al reiniciar**.
7. **Reinicia el controlador** (reinicio normal). La configuración de comunicación solo se aplica al reiniciar.

**Ficheros listos para cargar, en local.** RobotStudio a veces no abre bien las rutas `\\wsl.localhost\...`; usa esta copia: `C:\Users\Viktor\Desktop\TFM_RAPID\lab_carga\` (`SIO_EGMsensor.cfg`, `EIO.cfg`, `SYS.cfg`, `MOD_CajaPinza.mod` y la carpeta `CajaPinza`). Es una copia de `salida_lab\` hecha el 21-dic con `ipPC = "192.168.125.6"`: **si repites el script o cambias los nombres de la pinza, vuelve a copiar o edita directamente esta**.

**Si RobotStudio no te deja cargar parámetros** (por orden de probabilidad):
1. **Falta el permiso de escritura.** Pestaña Controlador → **Request Write Access** y acepta en el FlexPendant. Sin él, «Cargar parámetros» sale en gris o da «acceso denegado».
2. **Menú equivocado.** Se carga con clic derecho en el *tema*: `SIO_EGMsensor.cfg` en Configuración → **Comunicación**; `EIO.cfg` en Configuración → **I/O System**; `SYS.cfg` en Configuración → **Controller**.
3. **El usuario no tiene permiso de configuración** (UAS): entra con otro usuario o pídeselo al técnico.
4. **Robot en automático:** ponlo en manual.
5. **Sin ninguna de las anteriores:** desde el **FlexPendant**: Panel de control → Configuración → menú de archivo → *Cargar parámetros*, con el `.cfg` en un pendrive o en `HOME`. O pídele al técnico que lo cargue.
6. **Solo para `SIO_EGMsensor.cfg`**, a mano (son 4 valores): Comunicación → UDP Unicast Device → Añadir: Name `EGMsensor`, Type `UDPUC`, Remote Address `192.168.125.6`, Remote Port Number `6511`.

### Qué se carga, qué cambia el script y dónde se guardan los parámetros

- **El código RAPID hay que cargarlo en el controlador real** (paso 5 de arriba: `salida_lab\MOD_CajaPinza.mod` en `T_ROB1` y en `T_COM`). Sin eso el robot no tiene el programa. Es el mismo código que corre en tu controlador virtual: solo cambian los valores de los ajustes en vivo.
- **El script de las IP no carga nada ni toca el código.** Genera `salida_lab\MOD_CajaPinza.mod` copiando `rapid\MOD_CajaPinza.mod` y cambiando **una sola línea**: `PERS string ipPC := "<IP de tu portátil>"`. El original del repositorio no se modifica.
- **Cada vez que ejecutas el script, esa copia se regenera entera, sin copia de seguridad.** Si ya habías cambiado a mano los nombres de las señales de la pinza en `salida_lab\MOD_CajaPinza.mod`, **se pierden: hazlo después de la última ejecución**. Si cambia la IP del portátil, repite el script y **vuelve a cargar** el módulo.
- **Al cargar el módulo, todos los ajustes vuelven a los valores del fichero** (velocidad 100, altura de la cinta 220, la mesa de la simulación…). Por eso los parámetros se ponen **después** de cargarlo (Bloque 4), y si tienes que recargar el módulo, hay que volver a poner los ajustes.
- **Los `.csv` de parámetros se guardan en el controlador, no en tu portátil.** «Guardar en fichero» (también desde el FlexPendant físico) escribe `<nombre>.csv` **dentro de la carpeta de la app en el controlador real**: `HOME\WebApps\CajaPinza\datos\parametros` (y `ultimos_ajustes.csv` se reescribe solo con cada cambio, y el historial de tandas va en `datos\tandas`). Para tenerlo en el portátil: RobotStudio → Controlador → **File Transfer** (transferencia de archivos) → copia la carpeta `HOME\WebApps\CajaPinza` entera; o, desde el FlexPendant, cópiala a un USB. **Antes de volver a copiar la app al controlador, trae esa carpeta**: si la sustituyes sin traerla, pierdes lo guardado. Hazlo **antes de irte**: la copia de seguridad del controlador suele incluir HOME, pero no cuentes con ello.
- **Para cargar un `.csv` preparado en el portátil:** cópialo a `HOME\parametros` del controlador (File Transfer o USB) y en la app, Parámetros → **Cargar de fichero**. El formato es `parametro;valor;unidad;descripcion` y se puede editar en Excel. **Revisa lo que dice antes de aceptar**: enseña cuántos ajustes cambian y avisa de los protegidos.

## Bloque 4. Parámetros y medir la celda

Con el robot en **manual**, la pinza hacia abajo sobre cada punto y **RAPID parado**, usa en la app el botón **Tomar posición del robot** de cada sección (lee el TCP y lo escribe tras confirmar). Todo en mm respecto a la **base del robot**: X delante, Y a la izquierda, Z arriba.

**Primero, «Valores de la visita»** (Parámetros): pone modo Real, 1 caja, velocidad 30 mm/s, posición de la caja por cámara y holgura 10 mm. Después, **Altura de agarre = Cuerda**. Y luego la tabla siguiente.

### Parámetros: qué cambiar en el laboratorio

Revisados el 21-dic-2026 sobre `PM_2026_12_13.csv` (`$HOME/parametros/` del controlador virtual). **No cargues ese fichero tal cual en el controlador real**: lleva la mesa y el punto de espera de la simulación.

**A. Hay que cambiarlos sí o sí** (valen la simulación o están sin medir):

| Parámetro (sección de la app) | Ahora | Qué pasa si se queda | Qué poner en el laboratorio |
|---|---|---|---|
| **Altura de la cinta** `zCinta` (Recogida) | 0 | Hoy **tres sitios dicen alturas distintas**: RAPID 0, `config_celda_lab.json` 220 y la calibración de la cámara guardada en casa 777. El PC calcula la caja y el descenso con ella. | La **z que lee el TCP al tocar la superficie** donde va la caja («Tomar posición del robot»). **La misma** en la pestaña 3 de la ventana de la cámara («Altura z»). Si la caja está en la misma mesa que el robot, será ≈ 0: **mídela, no la supongas**. |
| **Recogida X / Y** `recogidaX/Y` (Recogida) | 700 / 0 | Es la marca de la simulación: la caja se rechaza («fuera de la zona permitida») si no está ahí. | La **marca real**, con «Tomar posición del robot». Tiene que estar a **≤ `alcanceMax` del eje** de la base (790 por defecto = GoFa de 0,95 m; se cambia en Parámetros → Movimiento y seguridad). |
| **Mesa de depósito** `mesaX0, mesaY0, mesaLargo, mesaAncho, mesaZ` | −900, 150, 1200, 1000, 320 | Es la `mesa_marron` de la simulación: casi toda **fuera del alcance** del robot (la app marca 25 tiras inalcanzables). | La **zona real** donde dejar la caja: esquina de x e y **menores**, largo en X, ancho en Y, y altura de la superficie. Toda dentro de **`alcanceMax` del eje**, y de tamaño **aproximado** largo+80 × ancho+80 mm (hueco de 40 mm a cada lado; con la caja de casa, 320×248: unos 400×328). La pestaña **Mesa de depósito** dibuja en rojo lo inalcanzable y dice cuántas caben: tiene que salir **1 o más**. |
| **Cuerda sobre la tapa** `agarreHundimiento` (Pinza y agarre) | 0 | En modo Cuerda es la altura de cierre **sobre la tapa**. Con 0 los dedos (que sobresalen por debajo del TCP) bajan **a ras de la tapa**, no a la cuerda. `cuerda_altura_mm = 40` del JSON **no se usa** si la app está en Cuerda. | Lo que mediste de la cuerda: cierra hacia la **mitad de lo que sobresale** (si sobresale 40–60 mm, unos 25–30). Tiene que caber entre la punta de los dedos y la tapa. |
| **Largo de la pinza** `tcpZ` (Pinza y agarre) | 147 | Con la pinza real distinta, el robot baja de más o de menos. | La distancia **brida → punto de agarre** de la pinza real (ficha técnica o medida). |
| **Carga de la pinza** `pinzaMasa`, `pinzaCdgX/Y/Z` | 0,5 kg · (0, 0, 50) | Provisional. Con la carga mal, el controlador real puede pararse por colisión o sobrecarga. | La **masa y el centro de gravedad respecto a la brida** de la pinza real (ficha o pesada). |
| **Confirmación de la pinza** `confirmarPinza` (Pinza y agarre) | Sí (1) | Si la pinza real no devuelve confirmación, RAPID para por `fallo_pinza` a los 3 s. | Prueba **Cerrar / Abrir** en la tarjeta Pinza (RAPID parado). Si llega la señal: se queda. **Si no:** «No esperar» y **Pausa al agarrar** y **Pausa al soltar** = lo que tarde la pinza en cerrar y abrir (con «No esperar» RAPID espera como mínimo 0,5 s). |
| **Punto de espera X / Y / Z** `seguroX/Y/Z` (Movimiento y seguridad) | 600, −6,5, 543 | Es el de la simulación. El TCP espera a 543 mm de altura (la brida a ~690) y a solo 100 mm de la marca (700, 0): puede **taparle la caja a la cámara** mientras mide. | Comprueba en la ventana de la cámara, con el robot esperando, que **se ve la caja entera**. Si la tapa, ponlo a un lado (con «Tomar posición del robot»), dentro de 790 mm del eje y fuera del campo de la cámara. |

**B. Revisados: se pueden dejar como están** (cambia solo si pasa lo que dice):

| Parámetro | Ahora | Cuándo tocarlo |
|---|---|---|
| Velocidad máxima `velocidad` | 30 mm/s | No: es la del primer ciclo. Súbela solo después de una caja buena. |
| Posición de la caja `recogidaModo` · Altura de agarre `agarreModo` · Holgura al soltar `holguraSuelta` | Cámara · Cuerda · 10 mm | Están bien (es lo que pone «Valores de la visita» más la Cuerda). |
| Zona permitida ± X / ± Y `recogidaTolX/Y` | 50 / 50 mm | **Por defecto solo avisa y el PC va igualmente** (ver «Protección» en el Bloque 6). Si sale «fuera de la zona permitida», **acerca la caja a la marca** antes que ensanchar. |
| Corrección cámara X / Y / giro `camaraOffset*` | 0 | Déjalos en 0 hasta medir con el flexómetro el error del centro (Bloque 5). Si es fijo, se corrige aquí. |
| Máximo esperando a la cámara `tMaxCamara` | 5 s | Si el PC dice «no ve ninguna caja entera en 5 s» y la caja está bien, pon 10. |
| Límite del EGM `egmMaxPos` | 1500 mm | **Sin comprobar** que el controlador real lo acepta. Si falla al abrir el EGM (`EGMActPose`), pon **1000** (la mesa tiene que quedar cerca del punto de espera). |
| Caja de referencia `cajaLargo/Ancho/Alto` | 200 · 200 · 200 | **No mueve el robot**: solo la simulación y el dibujo de cuántas caben. Pon la caja real para que el dibujo coincida. |
| Alto mínimo agarrable, Apertura de la pinza, Agarre (porcentaje), Agarre mínimo | 10 · 0 · 50 · 10 | En modo Cuerda **no cuentan** (salvo el agarre mínimo: la cuerda tiene que quedar a ≥ 10 mm de la base). |
| Grosor del dedo `grosorDedo` | 0 | 0 = sin comprobar. Si lo pones, tiene que caber en el hueco de 40 mm. |
| Suelo del TCP `zMinima` | 0 | Automático (el menor de la cinta y la mesa). |
| Mesa: giro, junta, hueco | 0 · 15 · 40 | Bien. |
| Pausa antes de agarrar, Máximo esperando a la pinza y a la caja | 0 · 3 s · 40 s | Bien. |

**C. Lo que el CSV no guarda y hay que mirar:** en la pestaña **Tanda**, Modo **Real**, **1 caja** y «Esperar CAJA EN POSICIÓN» activado («Valores de la visita» lo pone); los **nombres de las señales de la pinza** dentro del módulo (Bloque 3, paso 2); y `ipPC` y la configuración del puente, que salen de `configurar_lab.ps1 -Controlador <IP>`.

**Para el PC también:** la sección `camara` de `celda\config_celda_lab.json` (cámara USB índice 1, 1920×1080, `alto_mm`, color) la deja **Guardar todo** del Bloque 1. Los valores de la celda del JSON solo son de arranque: manda RAPID, que es lo de la tabla.

### Alturas: todo en el sistema Base del robot (no desde el suelo)

Todas las alturas (`zCinta`, `mesaZ`, `zMinima`, la `z_superficie` de la cámara) son la **z del sistema Base del robot**: z = 0 es el plano donde está atornillada la base. **No** es la altura desde el suelo ni la que sale en el sistema *World*. Si la base está sobre la misma mesa donde está la caja y donde se deposita, esa superficie vale **≈ 0**. En la simulación no es así (cinta 220, mesa 320), y esos valores no valen aquí.

| Dónde | Qué | Valor |
|---|---|---|
| App → Parámetros → Recogida → *Altura de la cinta* (`zCinta`) | superficie donde está la caja | la medida (≈ 0) |
| App → Parámetros → Mesa de depósito → *Altura de la mesa* (`mesaZ`) | superficie donde se suelta | la medida (≈ 0). Con 320 suelta cada caja desde 32 cm |
| App de la cámara → pestaña 3 → *altura de la superficie* (`z_superficie`) | plano donde está el tablero | **el mismo valor que `zCinta`** |
| `config_celda_lab.json`: `z_cinta` y `z_mesa` | — | **no cuentan**: RAPID los pisa al arrancar el PC |
| `config_celda_lab.json`: `z_seguro` (485) | altura de viaje | sí cuenta; vale si queda por encima de la caja con margen |

**Si `z_superficie` de la cámara y `zCinta` no coinciden, las X/Y de la cámara salen corridas**: la cámara se calibra con el tablero a `z_superficie` y el PC busca la tapa a `zCinta + alto`. El 21-dic estaba `z_superficie = 715` con `zCinta = 0` (715 es la altura de la mesa desde el suelo o la z en *World*): hay que recalcular la posición (pestaña 3) con la misma z.

**Cómo medirla:** FlexPendant → movimiento manual, sistema de coordenadas **Base**, velocidad mínima y a mano; con la pinza cerrada, apoya los dedos en la mesa donde irá la caja y lee la z. Si solo tienes `tool0` activa (brida), z de la mesa = z de la brida − `tcpZ` (147), con la pinza vertical. Al arrancar, el PC escribe `ALTURAS: z_cinta … z_mesa … alto de la caja … El TCP agarra a z = …`: comprueba que ese último número es la altura física a la que quieres los dedos.

### Medir la celda

Antes de la tabla, comprueba que **Largo de la pinza (TCP z)** es el real. Luego:

| Qué | Dónde en la app |
|---|---|
| Marca donde se pone la caja: X, Y y altura de la superficie | Parámetros → **Recogida** (Recogida X, Recogida Y, Altura de la cinta) |
| Esquina de la mesa y su altura, largo y ancho | Pestaña **Mesa de depósito** (la esquina es la de x e y menores) |
| Punto de espera (sobre la caja, sin tapar la cámara) | Parámetros → **Movimiento y seguridad** |
| Masa de la pinza y su centro de gravedad | Parámetros → **Carga de la pinza** |

Si la mesa queda lejos del punto de espera, sube el **Límite del EGM** (pide confirmación). Comprueba el alcance **moviendo el TCP con el joystick** hasta los dos puntos (sin EGM). No ejecutes `prueba_alcance` ni `MOD_PruebaAlcance.mod`: llevan los puntos de la simulación.

**Seguir si:** el TCP llega a los dos puntos con la pinza vertical y el brazo en espera no tapa la caja a la cámara (la brida espera a 630–690 mm de la base).

## Bloque 5. Calibración MEDIDA de la cámara (tocando esquinas)

1. Vuelve a la ventana de la cámara (sin mover la cámara). **Pestaña 3 Posición → «Con el robot»** (la imagen rotula las esquinas **[1] [2] [3] [v]**). Con el tablero **A3 tendido en la superficie de recogida** y entero en la imagen:
   1. Mueve el robot en manual y despacio hasta que la **punta del TCP toque la esquina [1] «0,0 ORIGEN»** (la que rotula la imagen; con la hoja derecha, arriba a la izquierda). Lee en el FlexPendant la posición X, Y del TCP (en «Base») y escribe en el cuadro: `0,0:X,Y` (por ejemplo `0,0:612.5,-103.2`, con punto decimal).
   2. Lo mismo con la **[2]** (`8,0:X,Y`, arriba a la derecha) y la **[3]** (`0,5:X,Y`, abajo a la izquierda).
   3. La **[v]** (`v 8,5:X,Y`, abajo a la derecha) lleva una **v** delante: no entra en el cálculo, solo comprueba el resultado.
   4. **Altura z:** la z que lee el TCP cuando toca el tablero. **Es la misma que «Altura de la cinta»** del Bloque 4.
   5. «Calcular la posición de la cámara»: debe salir el error de validación **< 2 mm** (objetivo) o **< 5 mm** (aceptable). La calibración pasa a **MEDIDA**.
   Si una línea queda sin números (`0,0:`), la ventana avisa en vez de calcular.
2. **Pestañas 4 y 5** otra vez con la caja y su cuerda sobre la marca: error en verde (< 10 mm). **Comprueba el centro con el flexómetro** desde la base.
3. **Guardar todo.** Si avisa de que la superficie o el punto de recogida no son los de RAPID, pon los mismos en la app (Parámetros → Recogida) o corrígelos en la ventana.

4. **Comprueba lo guardado** (sin ventana): `python -m celda.comprobar_camara celda\config_celda_lab.json` tiene que acabar en `RESULTADO: creible y MEDIDA`. Dice la focal, la distorsión y a qué altura queda la cámara; una focal de 9000 px o una distorsión de cientos (como el 21-dic) sale como **NO CREIBLE**, y el PC no arranca en modo cámara con ella.

**Seguir si:** el centro medido coincide con el real a 10 mm o menos.

## Bloque 6. La primera caja

**Orden de arranque (no lo cambies):** puente → PC → Reset y Play en el robot → app.

1. **Puente** (una PowerShell solo para él):

```powershell
cd C:\Users\Viktor\source\repos\TFM_Windows\robotica\puente_egm\PuenteEgm\bin\Release\net8.0
.\PuenteEgm.exe "\\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica\salida_lab\config.celda.json"
```

   Debe decir `semantica=absoluta`, `socket de RAPID TCP <la IP de tu portátil>:5010` (la que dio el script) y `Puente en marcha`.
2. **PC** (otra PowerShell), con la caja sobre la marca:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& "C:\Program Files\Python311\python.exe" -m celda.ciclo celda\config_celda_lab.json
```

   Al arrancar escribe avisos con `!!!` (por ejemplo calibración APROXIMADA o agarre que no es Cuerda): léelos. Si dice `aun no llego al puente EGM en 127.0.0.1:7001`, el puente no escucha ahí (mira `ip_control`).
3. **Robot:** **Reset** y **Play** en `T_ROB1` y `T_COM` (los dos en marcha). Abre la app y pulsa **INICIAR TANDA**; con la caja en la marca, **CAJA EN POSICIÓN**.
4. **Primer descenso a 30 mm/s, mano en el paro:** míralo hasta la cuerda **sin cerrar**. Si los dedos no pasan a ambos lados de la cuerda, corrige «Cuerda sobre la tapa» o el giro de la pinza.
5. **Cerrar, subir 10 cm y comprobar que la caja cuelga bien.** Llevarla a la mesa, soltar (a 10 mm de holgura) y volver a la espera.

### Si el primer descenso no cae donde toca

**Qué hace el PC** (para saber qué tocar). Va al punto **(X, Y) = centro de la tapa que mide la cámara + «Corrección cámara X/Y»**. Baja en vertical: primero a `z_aprox = altura de la cinta + (alto de la caja + cuerda) + 65 mm`, **se detiene un instante** ahí, y luego baja a `z_agarre = altura de la cinta + alto de la caja + cuerda sobre la tapa`. El alto de la caja es el **`alto_mm` de la ventana de la cámara** (pestaña 4, «Guardar todo»), no un campo de la app. El PC lo escribe al arrancar: busca la línea `ALTURAS: … El TCP agarra a z = … mm`.

**Antes del primer ciclo** (robot en manual, sin EGM): lleva la punta de los dedos a **tocar la superficie de la cinta** y mira que la z que lee es la «Altura de la cinta» (si los dedos están en el aire o aplastan, `tcpZ` o `zCinta` están mal). Luego pon el TCP **en el punto de la cuerda donde quieres que cierren los dedos** y lee la z en «Base»: tiene que ser igual a `z_agarre`.

**Altura: se pasa o no llega.**

| Qué ves | Qué tocar |
|---|---|
| Los dedos **bajan demasiado** (tocan la tapa o la aplastan) | **Cuerda sobre la tapa**: **súbela** los mm que se pasa (1 mm de cuerda = 1 mm de z). |
| Cierran **por encima de la cuerda** (no llegan) | **Cuerda sobre la tapa**: **bájala** los mm que faltan. |
| El fallo es el **mismo al soltar** (la caja queda más alta o más baja de lo esperado) | El error está en `tcpZ` (largo de la pinza) o en `alto_mm`, no solo en la cuerda: el agarre y el depósito usan los dos la misma altura `h = alto + cuerda`. Corrígelos en su sitio. |
| Solo falla en la **recogida**, no al soltar | `zCinta` (la superficie de recogida está mal medida; cámbiala también en la pestaña 3 de la ventana de la cámara). |

**Alcance: el brazo no llega.** El PC lo comprueba **antes de mover nada** y no se mueve, con un mensaje como `punto [...] a N mm del eje del robot (alcance maximo 790)`, `fuera de la ventana EGM` o `a N mm del inicio del EGM (maximo …, egmMaxPos)`. Qué hacer: **acerca la marca a la base** (Recogida X/Y y vuelve a medir la cámara, Bloque 5). `alcanceMax` (Parámetros → Movimiento y seguridad) vale 790 por defecto, el alcance cómodo del GoFa de 0,95 m: si el robot es el de 1,52 m, **súbelo** (el trabajo de Robótica Industrial llegó a 1004 mm de la base); si es por alcance, que pare ABB. `egmMaxPos` también se puede subir, hasta lo que acepte el controlador. Si es el propio controlador quien para el brazo (límite de ejes, singularidad) antes de llegar, el punto no es alcanzable: acércalo.

**X o Y incorrectos** (los dedos bajan al lado de la cuerda):

| Qué ves | Qué tocar |
|---|---|
| **Siempre el mismo error**, en cualquier sitio (p. ej. siempre 12 mm de más en X) | **Corrección cámara X / Y** (Recogida): **nuevo = valor actual − error**, donde el error es *dónde fue el TCP − dónde estaba la cuerda*, en la base. Ejemplo: el TCP queda 12 mm más a +X y 5 mm más a −Y que la cuerda → X = −12, Y = +5. |
| **El error cambia con la posición** o crece hacia los bordes de la imagen | No es un desplazamiento: es la calibración. Repite el Bloque 5 (tablero **plano**, cámara **sin moverse**, error de validación < 2 mm) y comprueba el campo de visión. |
| Falla **solo con una caja** | La cuerda no está en el centro de la tapa: el PC va al centro. No hay parámetro para una cuerda descentrada: **recéntrala**. |
| Baja bien en X, Y pero los dedos **no abrazan la cuerda** (orientación) | **Giro de la pinza** (Pinza y agarre) o **Corrección cámara giro**. |

**Protección.** Desde el 22-dic-2026, **si la cámara pone la caja fuera de la zona permitida de la recogida (±50 mm de la marca), el PC no se mueve** (`celda.recogida_estricta` es `true` por defecto; antes era `false`, el PC solo avisaba y el 21-dic el robot fue a 640 mm de la caja con una calibración mala). Para volver a «avisar y seguir», `"recogida_estricta": false` en la sección `celda` del JSON. No protege de un error de 30 mm **dentro** de la zona: eso lo para tu mano.

**Cómo hacer el primer descenso sin riesgo:** velocidad **15 mm/s** si quieres más tiempo; pon «Cuerda sobre la tapa» **unos 30 mm más** de lo que mediste (el robot se queda por encima) y mira primero en el punto de aproximación (65 mm sobre la cuerda, donde se detiene un instante) si los dedos están **centrados sobre la cuerda**. Si lo están, baja la cuerda de 10 en 10 mm por intento hasta que los dedos la abracen. Si no, para (el paro de emergencia o soltar el pulsador de habilitación; **ABORTAR** de la app no es un paro de emergencia) y corrige X/Y con la tabla.

**Si RAPID se queda en «Midiendo la caja» y el PC se ha cerrado** con «RAPID contestó 'ok' a 'adelante' pero el EGM no ha arrancado en 30 s»: el `adelante` llegó cuando T_ROB1 no lo esperaba (un intento anterior dejó `cajaLista` en TRUE). **Reset y Play**, pulsa **INICIAR TANDA** (limpia los indicadores) y **solo entonces** lanza el PC.

**Parar:** **ABORTAR** en la app (no es un paro de emergencia) o `Ctrl+C` en cada ventana. Cada tanda nueva necesita **Reset** y **Play**.

---

## Si falla, y qué se anota

| Lo que sale | Qué hacer |
|---|---|
| `timed out` / `aun no llego al puente EGM` | El puente no está en marcha, o no escucha donde lo busca el PC: `ip_control` debe ser `127.0.0.1` o `0.0.0.0` (repite `configurar_lab.ps1`) |
| `RAPID (T_COM) aun no contesta` | `T_ROB1` o `T_COM` en `stopped`: **Reset** y **Play**; o hay otro PC en marcha |
| `el EGM no ha arrancado en 30 s` | `T_ROB1` ya se había parado, o el `adelante` llegó antes de tiempo: **Reset**, **Play**, **INICIAR TANDA** y luego el PC |
| App en gris o la pestaña Mesa no sale | Versión vieja de la app: copia `flexpendant\CajaPinza` y reinicia el controlador |
| `no veo ninguna caja entera` | Caja entera en la imagen, color correcto, `alto_mm` = alto de la caja; ¿el brazo en espera la tapa? |
| `fuera de la zona permitida … no me muevo` | **El PC se para** (por defecto): la caja está más lejos de la marca que ±X/±Y. Acércala o corrige la calibración; **no subas la zona para que pase**. Con `recogida_estricta: false` saldría «Voy igualmente» y se movería |
| La caja sale un 5–10 % más grande o pequeña | Campo de visión mal (pestaña 2: «Calcular el °» con la altura de la cámara, o las fotos) o `alto_mm` mal |
| La pinza no cierra o RAPID para por `fallo_pinza` | Revisa los nombres de señal (Bloque 3, paso 2) o «Confirmación de la pinza» = No esperar |
| Mide mal | La cámara se ha movido: calibra otra vez |

Más casos: [comandos.md](comandos.md) apartado 10.

**Qué se anota al final** (para la memoria y la visita 2):

- RobotWare, opción EGM sí/no, IP del controlador y nombre de las señales de la pinza.
- Altura de la superficie de la caja y de la mesa, centro de recogida, esquina y medidas de la mesa, «Cuerda sobre la tapa», largo y masa de la pinza que quedaron.
- Error de la cámara del Bloque 1 (tamaño) y del Bloque 5 (APROXIMADA o MEDIDA) y el color o los parámetros de detección que quedaron.
- Lo que falló y en qué punto se paró.

---

## Referencia: qué escribo en cada casilla de la ventana de la cámara

(Lo mismo, con más detalle y con el dibujo del tablero, sale en la propia ventana con el botón **«¿Qué escribo en esta pestaña?»**, arriba a la derecha.)

**Cómo se numeran las esquinas del tablero.** Cada esquina interior (punto donde se tocan cuatro cuadros) es `columna,fila`. La **(0,0) es la que tiene fuera el cuadrado negro de la esquina de la hoja**: con la hoja derecha (el texto del pie abajo), la de arriba a la izquierda, y si giras el tablero se va con él (nunca cambia de esquina). La imagen la rotula **«0,0 ORIGEN»**: fíate de lo rotulado. Las **columnas** (flecha naranja) van a lo largo del lado largo, de 0 a 8; las **filas** (flecha magenta), a lo largo del lado corto, de 0 a 5. Las otras puntas son `8,0`, `0,5` y `8,5` (la opuesta al origen); con la hoja derecha, arriba a la derecha, abajo a la izquierda y abajo a la derecha.

| Pestaña | Casilla | Qué escribo |
|---|---|---|
| 1 Tablero | **Columnas** | **9**: esquinas interiores en horizontal (= cuadros de ancho menos 1; el tablero tiene 10 cuadros de ancho). |
| | **Filas** | **6**: esquinas interiores en vertical (7 cuadros de alto menos 1). |
| | **Cuadro (mm)** | El lado de un cuadro de la hoja **impresa**, medido con regla: unos 25 (A4) o 35 (A3). |
| 2 Cámara | **Fotos / Calcular** | Unas 15 fotos moviendo e inclinando el tablero; luego «Calcular los intrínsecos» (bueno: error < 0,5 px). |
| | **Automático** | Guarda sola cada foto cuando el tablero se queda quieto. |
| | **Campo de visión (°)** | Solo si no haces fotos: lo ancha que ve la cámara en horizontal. Una webcam normal: 62; un móvil con gran angular, 100-120. Si no lo sabes, escribe en **Altura de la cámara** los mm de la lente al tablero (con cinta) y pulsa **Calcular el °**. Con un valor equivocado, la caja sale más grande o más pequeña de lo real. |
| 3 Posición | **Altura z (mm)** | La altura de la superficie donde está el tablero, sobre el plano de la base del robot. Con el robot, la z que lee el TCP al tocar el tablero. |
| | **En casa: Centro X, Y** | Dónde pones el **centro** del tablero, en mm desde la base. Para imitar la recogida: 700 y 0. |
| | **En casa: Giro (°)** | Cuánto está girado el tablero respecto al eje X del robot (0 si está recto). |
| | **Con el robot: cuadro de esquinas** | Una línea por esquina: `columna,fila:X,Y` (mm, en «Base», leídos con la punta del TCP tocando esa esquina). Tres esquinas de ajuste (`0,0` · `8,0` · `0,5`) y la cuarta con `v ` delante (`v 8,5:X,Y`), que solo comprueba. Las líneas con `#` no cuentan. |
| 4 Detección | **Color de la caja** | Marrón, Negro, o «Otro» y ajustas H, S, V a mano. |
| | **Cuentagotas** | Pincha en la caja, en la imagen: el rango de color se rellena solo. |
| | **H, S, V (mín y máx)** | H = el color en sí, S = lo vivo que es, V = lo claro que es. Lo que cae entre mín y máx sale en blanco en la máscara. |
| | **Área mín. (px)** / **Lado mín. (mm)** | Tamaño mínimo para que una mancha cuente como caja (descarta motas). |
| | **Quitar motas / Cerrar huecos (px)** | Limpia puntitos sueltos / rellena agujeros dentro de la caja. |
| | **Alto caja (mm)** | La altura real de la caja (la webcam no la mide). |
| 5 Probar y guardar | **Largo y ancho (mm)** | Mide con regla la **tapa** de la caja: el programa compara y da el error (verde: < 10 mm). |
| | **Dónde está su centro (opcional)** | Si pones la caja en un punto de coordenadas conocidas (mm, en la base), da cuánto se equivoca al localizarla. |
| | **Guardar todo** | Deja la calibración y la detección donde las lee la celda (con copia de lo anterior). |
