# Visita 1. Antes de ir: lo que se prepara y se prueba en casa

**Único objetivo de la visita:** el robot real detecta una caja con la webcam USB, la coge por la **cuerda** del centro de la tapa y la deja en la mesa. Un brazo, una caja, solo el Modo 1.

Este documento es **solo lo de casa**. Lo del laboratorio, paso a paso, está en [visita_1_lab.md](visita_1_lab.md) (empieza por lo que solo necesita la cámara). Más detalle: [visita_1_cuerda.md](visita_1_cuerda.md) (lista corta), [comandos.md](comandos.md), [vision.md](vision.md) y [manual_robotstudio_cajapinza.md](manual_robotstudio_cajapinza.md).

Los comandos de PowerShell se copian **enteros** (el `cd` va dentro de cada bloque).

## Lo que está probado y lo que no

| Probado (simulación y tests) | Sin probar: el laboratorio es la primera vez |
|---|---|
| El ciclo completo con el controlador virtual de RobotStudio | **La webcam real** y la luz del laboratorio |
| La app «Celda de cajas» en el controlador virtual y en los tests | La app en un **FlexPendant real** y con la **pinza real** |
| La ventana de la cámara con una cámara falsa | Que el EGM conecte con el **OmniCore real** y por la red del laboratorio |
| El script de red `configurar_lab.ps1` (genera los ficheros) | El paso del cortafuegos del script (pide administrador) |
| El agarre por cuerda en el PC (la geometría) | Cómo se cierra la pinza real y qué señal la confirma |

Por eso la Prueba A (la cámara con tu webcam) es la que más aporta.

---

## Qué puedes probar en casa

| Prueba | Qué demuestra | Necesitas | Tiempo | Merece la pena |
|---|---|---|---|---|
| **A.** Ventana de la cámara con tu webcam y la caja con cuerda | Que calibras y detectas la caja de verdad, y qué error mide | Webcam, caja con cuerda, tablero impreso, regla | 30–45 min | **Sí, la primera** |
| **B.** La app en el controlador virtual | Que sabes moverte por la app y rellenar los valores de la visita | RobotStudio con el controlador en marcha | 20 min | **Sí** |
| **C.** Ensayo general: webcam + puente + controlador virtual | El mismo camino del laboratorio, con el robot de mentira | A + B hechas | 40 min | Sí, si te sobra tiempo |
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

4. **Pestañas 1 a 3 (calibrar «en casa»):** tablero (**Columnas 9, Filas 6**: son las esquinas interiores, no los cuadros), fotos del tablero (unas 15, en distintas posiciones) y posición (centro del tablero = 700, 0). Arriba pondrá **APROXIMADA**: es lo normal en casa. **Si dudas de qué escribir en una casilla, pulsa «¿Qué escribo en esta pestaña?» (arriba a la derecha):** lo explica todo, con el dibujo del tablero. La lista de casillas está también en la [referencia de visita_1_lab.md](visita_1_lab.md#referencia-qué-escribo-en-cada-casilla-de-la-ventana-de-la-cámara).
   - En la imagen en vivo, cuando el programa ve el tablero, lo marca: **flecha naranja = COLUMNAS** (0 a 8, a lo largo del lado largo), **flecha magenta = FILAS** (0 a 5, a lo largo del lado corto) y **«0,0 ORIGEN» = la esquina junto al cuadrado negro de la esquina de la hoja** (arriba a la izquierda con la hoja derecha; si giras el tablero, la 0,0 se va con él).
   - Debajo del aviso de «tablero detectado» dice el tamaño de los cuadros en píxeles: **verde** (20 px o más) bien, **naranja** (12 a 20) justo, **rojo** (menos de 12) demasiado lejos. Si sale rojo: acerca el tablero, usa el A3 o sube la resolución a 1920x1080.
5. **Pestaña 4 Detección:** pon la caja con su cuerda sobre la mesa. Ajusta el color (marrón, negro o cuentagotas) hasta que la máscara sea una **mancha blanca limpia**. La cuerda **no** debe cambiar el contorno ni el centro.
6. **Pestaña 5:** teclea el largo y el ancho reales de la caja. El error tiene que salir **en verde (< 10 mm)**. Mueve y gira la caja en 3 sitios y mira que se mantiene.
7. **Guardar todo.** Deja `celda\camara_lab.json` y la sección `camara` de `celda\config_celda_lab.json` (con copia de lo anterior). La ventana recuerda la cámara y la resolución para el laboratorio.

**Debe salir:** error < 10 mm y centro estable. **Si no:** luz difusa, caja sobre una cartulina lisa de otro color, webcam sin moverse; anota qué pasa.

**Si la cámara es un móvil con gran angular** (100–120° en vez de los ~62° de una webcam) y no haces las fotos: en la pestaña 2, escribe en **Altura de la cámara** los mm de la lente al tablero y pulsa **Calcular el °**. Con un campo de visión equivocado la caja sale un 8 % más grande o más pequeña.

Si la ventana no abre, pega lo que escriba la consola.

## Prueba B. La app «Celda de cajas» en el controlador virtual

Con el controlador virtual en marcha (RobotStudio → Controlador → FlexPendant → menú de aplicaciones → **Celda de cajas**). Arriba deben salir tres pestañas: **Tanda**, **Mesa de depósito** y **Parámetros**. Si no, el controlador sirve la versión vieja: reinícialo.

1. **Parámetros → «Valores de la visita»** (confirma). Pone solo cinco ajustes: modo Real, 1 caja, velocidad 30 mm/s, posición de la caja por cámara y holgura al soltar 10 mm.
2. **Parámetros → Pinza y agarre → «Altura de agarre» = Cuerda** y «Cuerda sobre la tapa» = lo que midas (40 mm es solo un valor provisional; **0 deja los dedos a ras de la tapa**, no en la cuerda).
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

**Orden que evita un cruce:** si RAPID quedó parado esperando al PC en una ejecución anterior, su indicador `cajaLista` puede seguir en TRUE y T_COM contesta «caja sí» antes de tiempo; el PC dice `adelante` y T_ROB1 lo pierde (el PC acaba con «el EGM no ha arrancado en 30 s»). Si pasa: **Reset y Play**, pulsa **INICIAR TANDA** (limpia los indicadores) y **solo entonces** lanza el PC.

**Debe salir:** en la consola del PC `Celda: caja 1 de N (...)` con las medidas, y el robot virtual coge la caja y la deja en la mesa. **Parar:** `Ctrl+C` en cada ventana.

**Puente y PC en el mismo Windows:** en el puente, `ip_control` tiene que ser `0.0.0.0` o `127.0.0.1` (el PC lo busca en `127.0.0.1:7001` en `config_celda_lab.json`). El apartado 0 de `comandos.md` lo reescribe con la IP de WSL: no lo ejecutes si el PC corre en Windows.

## Prueba D. Ensayo de red con la configuración del laboratorio (opcional)

Es el ensayo más parecido al laboratorio, pero **cambia la configuración del controlador virtual** (la IP del PC y el dispositivo UDP) hasta que vuelvas con `-Local`. Haz antes una copia: RobotStudio → Controlador → Backup → Create Backup (en español, «Copia de seguridad»).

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

## Prueba E. Preparativos (imprescindible)

No es una prueba del programa: son las cosas que preparas con las manos (imprimir, medir, escribir, hacer la maleta). **En el laboratorio sí usarás tu portátil** para el puente, el PC y la ventana de la cámara; la maleta lo incluye.

- [ ] **Tablero impreso** al 100 % y pegado en rígido (Prueba A, paso 1): **uno A4 (`tablero_A4.pdf`) y uno A3 (`tablero_A3.pdf`)**, mejor dos copias del A3. Mide un cuadro de cada uno con la regla y apúntalo.
- [ ] **Medir la caja:** largo, ancho y alto reales (mm).
- [ ] **Medir la cuerda:** cuántos mm sobresale por encima de la tapa y de qué color es (si es como el cartón, la máscara la confunde). Que se mantenga de pie (≥ 40 mm).
- [ ] **Preguntas al laboratorio** (mándalas antes): RobotWare (≥ 7.12) y opciones **EGM** y **Multitasking** (sin Multitasking no hay `T_COM`); permisos para cargar módulos, configuración y reiniciar; red (¿puerto de servicio `192.168.125.1` o red del laboratorio? ¿IP fija para tu portátil?); cómo se abre y cierra la pinza (salidas, entrada de confirmación, masa y TCP); fotos con cinta de las dos mesas (**altura sobre el plano de la base** y hacia dónde apunta X); dónde fijar la cámara; horario y normas.
- [ ] **Pendrive (plan B)** con: `MOD_CajaPinza.mod`, `SYS.cfg`, `EIO.cfg`, la carpeta `flexpendant\CajaPinza` y la carpeta `salida_lab` cuando la generes. Si no dejan conectar el portátil, el FlexPendant carga módulo y configuración desde USB.
- [ ] **Maleta:** portátil y cargador · webcam, trípode y USB largo activo · adaptador USB-Ethernet y cable de red · tablero impreso · flexómetro y cinta · cartulina lisa · caja y cuerda de repuesto · una punta para tocar esquinas · bandeja de ~50×40 cm por si no hay mesa de depósito · pendrive.
- [ ] **`git pull`** en `TFM_Windows` (para tener el puente al día; si no has cambiado su código, no hace falta recompilarlo: comandos.md apartado 10, «Recompilar el puente»).
- [ ] **Guarda tus parámetros de casa** (Parámetros → Guardar en fichero) y copia el `.csv` al pendrive. En el laboratorio, la lista de qué cambiar está en [visita_1_lab.md](visita_1_lab.md#parámetros-qué-cambiar-en-el-laboratorio).
