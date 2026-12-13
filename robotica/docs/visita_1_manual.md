# Manual de la visita 1 (martes 15-dic-2026)

**Único objetivo:** el robot real detecta una caja con la webcam USB, la coge por la **cuerda** del centro de la tapa y la deja en la mesa. Un brazo, una caja, solo el Modo 1.

Cómo se usa este manual:

- **Parte 1 (hoy, domingo 13):** qué puedes probar en casa antes de ir. Elige tú; está ordenado por lo que más merece la pena.
- **Parte 2 (martes):** paso a paso, con cada comando con su `cd`. Si una etapa falla, **para y anota**: no se salta a la siguiente.
- **Parte 3:** si algo falla y qué se anota al final.

Los comandos de PowerShell se copian **enteros** (el `cd` va dentro de cada bloque). Más detalle: [visita_1_cuerda.md](visita_1_cuerda.md) (lista corta), [comandos.md](comandos.md), [vision.md](vision.md) y [manual_robotstudio_cajapinza.md](manual_robotstudio_cajapinza.md).

## Lo que está probado y lo que no

| Probado (simulación y tests) | Sin probar: el martes es la primera vez |
|---|---|
| El ciclo completo con el controlador virtual de RobotStudio | **La webcam real** y la luz del laboratorio |
| La app «Celda de cajas» en el controlador virtual y en los tests | La app en un **FlexPendant real** y con la **pinza real** |
| La ventana de la cámara con una cámara falsa | Que el EGM conecte con el **OmniCore real** y por la red del laboratorio |
| El script de red `configurar_lab.ps1` (genera los ficheros) | El paso del cortafuegos del script (pide administrador) |
| El agarre por cuerda en el PC (la geometría) | Cómo se cierra la pinza real y qué señal la confirma |

Por eso la Prueba A de hoy (la cámara con tu webcam) es la que más aporta.

---

# Parte 1. Qué puedes probar hoy

| Prueba | Qué demuestra | Necesitas | Tiempo | Merece la pena |
|---|---|---|---|---|
| **A.** Ventana de la cámara con tu webcam y la caja con cuerda | Que calibras y detectas la caja de verdad, y qué error mide | Webcam, caja con cuerda, tablero impreso, regla | 30–45 min | **Sí, la primera** |
| **B.** La app en el controlador virtual | Que sabes moverte por la app y rellenar los valores de la visita | RobotStudio con el controlador en marcha | 20 min | **Sí** |
| **C.** Ensayo general: webcam + puente + controlador virtual | El mismo camino del martes, con el robot de mentira | A + B hechas | 40 min | Sí, si te sobra tiempo |
| **D.** Ensayo de red con la configuración del laboratorio (`-Casa`) | Que los ficheros de `salida_lab` funcionan y T_COM y el EGM conectan por red | RobotStudio, administrador | 30 min | Opcional: cambia la configuración del controlador virtual |
| **E.** Preparativos (no son pruebas del programa) | Que no te falte nada en el laboratorio | Impresora, flexómetro, la caja | 30 min | **Sí, imprescindible** |

## Prueba A. La ventana de la cámara con tu webcam

1. **Imprime el tablero** `robotica\tablero_A4.pdf` (cuadros de 25 mm, hoja A4 apaisada) **al 100 %** (en el cuadro de impresión elige «tamaño real», **no** «ajustar a la página») y pégalo en un cartón rígido y plano. Mide con la regla el lado de **un cuadro** en mm (si la impresora ha cambiado la escala, vale lo que mides tú). **Para el laboratorio** imprime también `robotica\tablero_A3.pdf` (cuadros de 35 mm, A3): la cámara estará más alta y los cuadros grandes se ven mejor.
2. **Fija la webcam** mirando recto hacia abajo sobre la mesa, a una altura que puedas medir, y no la muevas hasta acabar.
3. **Abre la ventana.** Se abre desde `C:\` para que Windows no avise de rutas UNC:

```powershell
cd C:\
\\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica\scripts\app_camara.bat
```

4. **Pestañas 1 a 3 (calibrar «en casa»):** tablero (**Columnas 9, Filas 6**: son las esquinas interiores, no los cuadros), fotos del tablero (unas 15, en distintas posiciones) y posición (centro del tablero = 700, 0). Arriba pondrá **APROXIMADA**: es lo normal en casa. **Si dudas de qué escribir en una casilla, pulsa «¿Qué escribo en esta pestaña?» (arriba a la derecha):** lo explica todo, con el dibujo del tablero.
   - En la imagen en vivo, cuando el programa ve el tablero, lo marca: **flecha naranja = COLUMNAS** (0 a 8, a lo largo del lado largo), **flecha magenta = FILAS** (0 a 5, a lo largo del lado corto) y **«0,0 ORIGEN» = la esquina junto al cuadrado negro de la esquina de la hoja** (arriba a la izquierda con la hoja derecha; si giras el tablero, la 0,0 se va con él).
   - Debajo del aviso de «tablero detectado» dice el tamaño de los cuadros en píxeles: **verde** (20 px o más) bien, **naranja** (12 a 20) justo, **rojo** (menos de 12) demasiado lejos. Si sale rojo: acerca el tablero, usa el A3 o sube la resolución a 1920x1080.
5. **Pestaña 4 Detección:** pon la caja con su cuerda sobre la mesa. Ajusta el color (marrón, negro o cuentagotas) hasta que la máscara sea una **mancha blanca limpia**. La cuerda **no** debe cambiar el contorno ni el centro.
6. **Pestaña 5:** teclea el largo y el ancho reales de la caja. El error tiene que salir **en verde (< 10 mm)**. Mueve y gira la caja en 3 sitios y mira que se mantiene.
7. **Guardar todo.** Deja `celda\camara_lab.json` y la sección `camara` de `celda\config_celda_lab.json` (con copia de lo anterior). La ventana recuerda la cámara y la resolución para el martes.

**Debe salir:** error < 10 mm y centro estable. **Si no:** luz difusa, caja sobre una cartulina lisa de otro color, webcam sin moverse; anota qué pasa.

Si la ventana no abre, pega lo que escriba la consola.

## Prueba B. La app «Celda de cajas» en el controlador virtual

Con el controlador virtual en marcha (RobotStudio → Controlador → FlexPendant → menú de aplicaciones → **Celda de cajas**). Arriba deben salir tres pestañas: **Tanda**, **Mesa de depósito** y **Parámetros**. Si no, el controlador sirve la versión vieja: reinícialo.

1. **Parámetros → «Valores de la visita»** (confirma). Pone solo cinco ajustes: modo Real, 1 caja, velocidad 30 mm/s, posición de la caja por cámara y holgura al soltar 10 mm.
2. **Parámetros → Pinza y agarre → «Altura de agarre» = Cuerda** y «Cuerda sobre la tapa» = lo que midas (hoy 40 mm provisional).
3. **Pestaña Mesa de depósito.** Pulsa «Medidas de la mesa de la simulación» y cambia un valor: la mesa se redibuja. Con el robot parado y la pinza sobre un punto, **«Tomar posición del robot → esquina y altura»** rellena esquina X, esquina Y y altura.
4. **Pestaña Tanda → tarjeta Pinza → Cerrar / Abrir** (con RAPID parado): debe encenderse `PinzaCerrar` y llegar `PinzaCerrada`.

**Cómo se rellena la mesa** (todo en mm desde el origen de la base: X delante, Y a la izquierda, Z arriba):

- **Esquina X mínima / Esquina Y mínima:** la esquina de la mesa de **x e y menores**, no «la más cercana al robot». Solo coinciden si la mesa está delante del robot y a su izquierda.
- **Largo (en X)** y **Ancho (en Y):** las medidas de la mesa, hacia +X y +Y desde esa esquina (con giro 0).
- **Altura de la mesa (Z):** la superficie. Negativa si queda por debajo del plano de la base.
- **Hueco para las mordazas, Junta entre cajas y Giro:** ajustes del reparto. Con giro distinto de 0 el dibujo de la app no gira la zona (lo hace el PC).

**Movimiento y seguridad (Parámetros):** *Velocidad máxima* (mm/s, tope del TCP), *Suelo del TCP* (altura mínima de la pinza; 0 = automático), *Punto de espera X/Y/Z* (donde empieza y adonde vuelve cada caja), *Límite del EGM* (distancia máxima al punto de espera antes de que el controlador pare; lo que más limita cuántas cajas caben en la mesa) y *Alcance máximo* (solo se muestra).

## Prueba C. Ensayo general en casa (webcam + puente + controlador virtual)

Es lo mismo que [comandos.md](comandos.md) apartados **0 → 1 → 2 → 6 → 8**. Resumen:

1. Si has reiniciado el PC, apartado 0 (la IP de WSL cambia).
2. **Puente** (una PowerShell solo para él, no la cierres):

```powershell
cd C:\Users\Viktor\source\repos\TFM_Windows\robotica\puente_egm\PuenteEgm\bin\Release\net8.0
.\PuenteEgm.exe "C:\Users\Viktor\Desktop\TFM_RAPID\config.celda.json"
```

3. **PC con la webcam** (otra PowerShell; `--indice`: 0 el portátil, 1 la webcam):

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& "C:\Program Files\Python311\python.exe" -m celda.ciclo celda\config_celda_real_webcam.json --indice 1
```

4. En RobotStudio: **Reset** y **Play** (T_ROB1 y T_COM en marcha, no `stopped`). Abre la app: **INICIAR TANDA**; pon la caja entera delante de la webcam y pulsa **CAJA EN POSICIÓN**.

**Debe salir:** en la consola del PC `Celda: caja 1 de N (...)` con las medidas, y el robot virtual coge la caja y la deja en la mesa. **Parar:** `Ctrl+C` en cada ventana.

## Prueba D. Ensayo de red con la configuración del laboratorio (opcional)

Es el ensayo más parecido al martes, pero **cambia la configuración del controlador virtual** (la IP del PC y el dispositivo UDP) hasta que vuelvas con `-Local`. Haz antes una copia: RobotStudio → Controlador → Backup → Create Backup (en español, «Copia de seguridad»).

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
powershell -ExecutionPolicy Bypass -File .\scripts\configurar_lab.ps1 -Casa
```

El script escribe en `salida_lab\` y **al final dice qué cargar y en qué orden** (no carga nada solo): la configuración UDP, el módulo en `T_ROB1` y `T_COM`, **reiniciar el controlador**, el puente con `salida_lab\config.celda.json` y el PC con `celda\config_celda_lab.json`. El éxito es ver `primer datagrama` en el puente y a RAPID conectado. Para volver a la simulación:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
powershell -ExecutionPolicy Bypass -File .\scripts\configurar_lab.ps1 -Local
```

(y carga otra vez ese `.mod` y ese `.cfg`, o los originales del repositorio, y reinicia).

## Prueba E. Preparativos de hoy (imprescindible)

No es una prueba del programa: son las cosas que preparas hoy con las manos (imprimir, medir, escribir, hacer la maleta). **El martes sí usarás tu portátil** para el puente, el PC y la ventana de la cámara; la maleta lo incluye.

- [ ] **Tablero impreso** al 100 % y pegado en rígido (Prueba A, paso 1): **uno A4 (`tablero_A4.pdf`) y uno A3 (`tablero_A3.pdf`)**, mejor dos copias del A3. Mide un cuadro de cada uno con la regla y apúntalo.
- [ ] **Medir la caja:** largo, ancho y alto reales (mm).
- [ ] **Medir la cuerda:** cuántos mm sobresale por encima de la tapa y de qué color es (si es como el cartón, la máscara la confunde). Que se mantenga de pie (≥ 40 mm).
- [ ] **Preguntas al laboratorio** (mándalas hoy o el lunes): RobotWare (≥ 7.12) y opciones **EGM** y **Multitasking** (sin Multitasking no hay `T_COM`); permisos para cargar módulos, configuración y reiniciar; red (¿puerto de servicio `192.168.125.1` o red del laboratorio? ¿IP fija para tu portátil?); cómo se abre y cierra la pinza (salidas, entrada de confirmación, masa y TCP); fotos con cinta de las dos mesas (**altura sobre el plano de la base** y hacia dónde apunta X); dónde fijar la cámara; horario y normas.
- [ ] **Pendrive (plan B)** con: `MOD_CajaPinza.mod`, `SYS.cfg`, `EIO.cfg`, la carpeta `flexpendant\CajaPinza` y la carpeta `salida_lab` cuando la generes. Si no dejan conectar el portátil, el FlexPendant carga módulo y configuración desde USB.
- [ ] **Maleta:** portátil y cargador · webcam, trípode y USB largo activo · adaptador USB-Ethernet y cable de red · tablero impreso · flexómetro y cinta · cartulina lisa · caja y cuerda de repuesto · una punta para tocar esquinas · bandeja de ~50×40 cm por si no hay mesa de depósito · pendrive.
- [ ] **`git pull`** en `TFM_Windows` (para tener el puente al día; si no has cambiado su código, no hace falta recompilarlo: comandos.md apartado 10, «Recompilar el puente»).

---

## Referencia. Qué escribo en cada casilla de la ventana de la cámara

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
| 3 Posición | **Altura z (mm)** | La altura de la superficie donde está el tablero, sobre el plano de la base del robot. Con el robot, la z que lee el TCP al tocar el tablero; en casa, 220. |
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

# Parte 2. El martes, paso a paso

**Reglas del día:** primer ciclo a **30 mm/s** y con la **mano en el paro**. Guarda `registros/puente.csv`, la consola, fotos y vídeo (valen para la memoria). Si una etapa falla, anota y para.

## Etapa 0. Llegada (10 min)

- [ ] Confirma con el técnico los permisos y las respuestas a las preguntas de la Prueba E (RobotWare, EGM, Multitasking, pinza, red).
- [ ] Conecta el cable. En PowerShell mira qué IP tiene tu portátil por ese cable (el adaptador USB-Ethernet, no la Wi-Fi ni la `172.x` de WSL) y haz ping al controlador:

```powershell
cd C:\
ipconfig
ping 192.168.125.1
```

(`192.168.125.1` es el puerto de servicio; si te dan otra IP, úsala.) Si no hay ping: cable, IP fija sin poner o firewall.

## Etapa 1. Leer el controlador (no se mueve nada)

- [ ] Conecta RobotStudio al controlador (pestaña Controlador → añadir controlador; los menús pueden variar un poco, pregunta al técnico). Anota **versión de RobotWare** y **modelo del GoFa**.
- [ ] **Opción EGM instalada** (689-1 en la hoja de visita, 3124-1 en RobotWare 7): confirmarlo con el técnico. Es lo que decide si hay ciclo o solo parte de visión.
- [ ] **Haz la copia de seguridad del controlador** (RobotStudio → Controlador → Backup → Create Backup) antes de cargar nada.
- [ ] **Cómo se abre y cierra la pinza real:** qué salida digital la gobierna y qué entrada confirma que está cerrada. Anota los nombres.

**Seguir si:** hay EGM y se sabe cómo se cierra la pinza. **Si no hay EGM:** parar el ciclo aquí y hacer solo la Etapa 3 (visión).

## Etapa 2. Cargar el programa y medir la celda

**2a. Cargar.** Es la parte con más riesgo: es un controlador ajeno.

1. **Genera los ficheros con la IP.** `-Controlador` es la IP del controlador; el script busca tu adaptador en esa red y usa su IP:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
powershell -ExecutionPolicy Bypass -File .\scripts\configurar_lab.ps1 -Controlador 192.168.125.1
```

   Escribe en `salida_lab\` (`MOD_CajaPinza.mod`, `config.celda.json`, `SIO_EGMsensor.cfg`). Las reglas del cortafuegos necesitan **PowerShell como administrador**: si no lo eres, repite el mismo comando en una de administrador.
2. **Señales de la pinza.** El ciclo usa **`PinzaCerrar`** (salida) y **`PinzaCerrada`** (entrada), escritas en el módulo. Antes de cargarlo, abre `salida_lab\MOD_CajaPinza.mod` con el Bloc de notas y **busca y reemplaza** esos dos nombres por los de las señales reales (el original del repositorio no se toca). Si la pinza no da confirmación: en la app, Parámetros → *Pinza y agarre* → «Confirmación de la pinza» = **No esperar**. La caja `Señales…` de la tarjeta Pinza solo cambia qué señal mueven los botones **Cerrar/Abrir de la app**, no lo que usa RAPID.
3. **Las otras señales** (`CajaEnRecogida`, `CintaMover`, `FinCajaEGM`, `CajaPos01…12`) también las nombra el módulo. Si no existen en el controlador, cárgalas con `rapid\cfg\EIO\EIO.cfg` en modo **«Load parameters if no duplicates»** (añade las que faltan). **Nunca** «Delete existing parameters before loading» en un controlador ajeno: borraría sus señales.
4. **Configuración del dispositivo UDP:** RobotStudio → Controlador → Configuración → Comunicación → clic derecho → **Cargar parámetros** → `salida_lab\SIO_EGMsensor.cfg` (reemplazar duplicados).
5. **Módulo:** en `T_ROB1` y en `T_COM` borra el `MOD_CajaPinza` anterior y carga `salida_lab\MOD_CajaPinza.mod` en las dos. **Check Program** en las dos. Si no existe `T_COM`, hace falta la opción Multitasking y cargar `SYS.cfg` (manual_robotstudio, paso 4).
6. **App:** copia la carpeta `flexpendant\CajaPinza` a `HOME\WebApps\CajaPinza` del controlador (RobotStudio → Controlador → transferencia de archivos / File Transfer; si no la encuentras, pídele al técnico que la copie o usa el pendrive). La app aparece **al reiniciar**.
7. **Reinicia el controlador** (reinicio normal). La configuración de comunicación solo se aplica al reiniciar.

**2b. Medir la celda** (respecto a la **base del robot**, en mm). Con el robot en **manual**, la pinza hacia abajo sobre cada punto y **RAPID parado**, usa en la app el botón **Tomar posición del robot** de cada sección (lee el TCP y lo escribe tras confirmar). Antes, comprueba que **Largo de la pinza (TCP z)** (Parámetros → *Pinza y agarre*) es el real.

| Qué | Dónde en la app |
|---|---|
| Marca donde se pone la caja: X, Y y altura de la superficie | Parámetros → **Recogida** (Recogida X, Recogida Y, Altura de la cinta) |
| Esquina de la mesa y su altura, largo y ancho | Pestaña **Mesa de depósito** (la esquina es la de x e y menores; ver Prueba B) |
| Punto de espera (sobre la caja, sin tapar la cámara) | Parámetros → **Movimiento y seguridad** |
| Masa de la pinza y su centro de gravedad | Parámetros → **Carga de la pinza** (los valores de hoy son provisionales: 0,5 kg) |

Luego **Valores de la visita** y *Altura de agarre* = **Cuerda** (Prueba B, pasos 1 y 2). Si la mesa queda lejos del punto de espera, sube el **Límite del EGM** (pide confirmación). Comprueba el alcance **moviendo el TCP con el joystick** hasta los dos puntos (sin EGM). No ejecutes `prueba_alcance` ni `MOD_PruebaAlcance.mod`: llevan los puntos de la simulación.

**Seguir si:** el TCP llega a los dos puntos con la pinza vertical y el brazo en espera no tapa la caja a la cámara (la brida espera a 630–690 mm de la base).

## Etapa 3. La cámara (se puede hacer aunque no haya EGM)

1. Fija la webcam **cenital sobre la marca de recogida**, a altura conocida y sin que se mueva (después de calibrar no se toca). Cámara y soporte a ≥ 900 mm de la base o fuera del recorrido del brazo.
2. Doble clic en `robotica\scripts\app_camara.bat` (o el comando de la Prueba A). Arriba dice si la calibración es **APROXIMADA** o **MEDIDA**.
3. **Pestaña 3 Posición → «Con el robot»** (marca esa opción; la imagen rotula las esquinas **[1] [2] [3] [v]**). Con el tablero **A3 tendido en la superficie de recogida** y entero en la imagen:
   1. Mueve el robot en manual y despacio hasta que la **punta del TCP toque la esquina [1] «0,0 ORIGEN»** (la que rotula la imagen; con la hoja derecha, arriba a la izquierda). Lee en el FlexPendant la posición X, Y del TCP (en «Base») y escribe en el cuadro: `0,0:X,Y` (por ejemplo `0,0:612.5,-103.2`, con punto decimal).
   2. Lo mismo con la **[2]** (`8,0:X,Y`, arriba a la derecha) y la **[3]** (`0,5:X,Y`, abajo a la izquierda).
   3. La **[v]** (`v 8,5:X,Y`, abajo a la derecha) lleva una **v** delante: no entra en el cálculo, solo comprueba el resultado.
   4. **Altura z:** la z que lee el TCP cuando toca el tablero (la altura de la superficie sobre el plano de la base).
   5. «Calcular la posición de la cámara»: debe salir el error de validación **< 2 mm** (objetivo) o **< 5 mm** (aceptable). La calibración pasa a **MEDIDA**.
   Si una línea queda sin números (`0,0:`), la ventana avisa en vez de calcular. Si no se llega a tocar esquinas vale «En casa», pero queda APROXIMADA.
4. **Pestaña 4 Detección** con la caja y su cuerda sobre la marca y **luz del laboratorio** (madera, blanco, gris o tubo): ajusta el color hasta que la máscara sea una mancha limpia.
5. **Pestaña 5** con las medidas reales de la caja: error en verde (< 10 mm). Comprueba el centro con el flexómetro.
6. **Guardar todo.** Si avisa de que la superficie o el punto de recogida no son los de RAPID, pon los mismos en la app (Parámetros → Recogida) o corrígelos en la ventana.

**Seguir si:** el centro medido coincide con el real a 10 mm o menos.

## Etapa 4. La primera caja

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

   Al arrancar escribe avisos con `!!!` (por ejemplo calibración APROXIMADA o agarre que no es Cuerda): léelos.
3. **Robot:** **Reset** y **Play** en `T_ROB1` y `T_COM` (los dos en marcha). Abre la app y pulsa **INICIAR TANDA**; con la caja en la marca, **CAJA EN POSICIÓN**.
4. **Primer descenso a 30 mm/s, mano en el paro:** míralo hasta la cuerda **sin cerrar**. Si los dedos no pasan a ambos lados de la cuerda, corrige «Cuerda sobre la tapa» o el giro de la pinza.
5. **Cerrar, subir 10 cm y comprobar que la caja cuelga bien.** Llevarla a la mesa, soltar (a 10 mm de holgura) y volver a la espera.

**Parar:** **ABORTAR** en la app (no es un paro de emergencia) o `Ctrl+C` en cada ventana. Cada tanda nueva necesita **Reset** y **Play**.

---

# Parte 3. Si falla, y qué se anota

| Lo que sale | Qué hacer |
|---|---|
| `timed out` / `aun no llego al puente EGM` | El puente no está en marcha, o la IP no es la de `salida_lab` (repite `configurar_lab.ps1`) |
| `RAPID (T_COM) aun no contesta` | `T_ROB1` o `T_COM` en `stopped`: **Reset** y **Play**; o hay otro PC en marcha |
| `el EGM no ha arrancado en 30 s` | `T_ROB1` ya se había parado: **Reset** y **Play** |
| App en gris o la pestaña Mesa no sale | Versión vieja de la app: copia `flexpendant\CajaPinza` y reinicia el controlador |
| `no veo ninguna caja entera` | Caja entera en la imagen, color correcto, `alto_mm` = alto de la caja |
| `fuera de la zona permitida` | Acerca la caja a la marca o amplía la zona en la app |
| La pinza no cierra o RAPID para por `fallo_pinza` | Revisa los nombres de señal (2a, paso 2) o «Confirmación de la pinza» = No esperar |
| Mide mal | La cámara se ha movido: calibra otra vez |

Más casos: [comandos.md](comandos.md) apartado 10.

**Qué se anota al final** (para la memoria y la visita 2):

- RobotWare, opción EGM sí/no, IP del controlador y nombre de las señales de la pinza.
- Altura de la superficie de la caja y de la mesa, centro de recogida, esquina y medidas de la mesa, «Cuerda sobre la tapa» y masa de la pinza que quedaron.
- Error de la cámara de la Etapa 3 (APROXIMADA o MEDIDA) y el color o los parámetros de detección que quedaron.
- Lo que falló y en qué punto se paró.
