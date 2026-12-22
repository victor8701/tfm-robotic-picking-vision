# Manual de hoy (22-dic-2026): primer ciclo sin cámara

**Objetivo de hoy:** que el robot coja **una caja** de un punto conocido (858, 242) y la deje en el palé antiguo (≈ 50; 527,5), **sin cámara**, y que te traigas de vuelta todo lo que guardes. Nada de cámara hoy.

Las posiciones, de dónde salen y lo que se aprendió ayer están en [primer_contacto_posiciones_fijas.md](primer_contacto_posiciones_fijas.md). Aquí solo **qué hacer, en orden**.

**Reglas:** robot en **Manual**, **mano en el paro**, primer ciclo a **30 mm/s**. Si algo no cuadra, **para y apunta el mensaje exacto**: no sigas al paso siguiente.

---

## Lo que llevas

En `C:\Users\Viktor\Desktop\TFM_RAPID\lab_carga\` está todo preparado (no hace falta editar nada dentro):

| Fichero | Para qué |
|---|---|
| `MOD_CajaPinza.mod` | El programa del robot, **nuevo** (trae «Ir a punto») y con tus tres cambios de ayer ya hechos: `ipPC` = 192.168.125.6, `confirmarPinza` = FALSE, `Local_IO_0_DO1` en lugar de `PinzaCerrar`. |
| `MOD_CajaPinza.mod.21dic_cargado_en_el_robot` | El de ayer, **por si el nuevo da problemas**. |
| `CajaPinza\` | La app del FlexPendant, **nueva**: tercer modo «Ir a punto» y todo lo que guarda va en `CajaPinza\datos\`. Lleva ya dentro `datos\parametros\primer_contacto_posiciones_fijas.csv` y `PM_2026_12_21.csv` (los valores de ayer). |

Lleva también un **pendrive** y mira la **etiqueta del robot** (`CRB 15000-10/1.52` o `CRB 15000-5/0.95`; si pone 0.95, avísame antes de nada: esto no vale).

El PC no necesita nada: ya está subido y el ciclo corre desde el repositorio.

---

## Antes de ir: ensayo en RobotStudio (10 min, opcional)

La app que ve el controlador virtual de RobotStudio es **otra copia**, la de `...\Virtual Controllers\ControllerTFG_EGM\HOME\WebApps\CajaPinza`. Ya está actualizada (las versiones viejas quedaron como `*.antes_irapunto`). Para verla:

1. En el controlador virtual, carga `C:\Users\Viktor\Desktop\TFM_RAPID\RAPID\MOD_CajaPinza.mod` (la versión del simulador, **sin** los cambios del laboratorio) en `T_ROB1` y en `T_COM` (borra antes el anterior) y **Check Program**.
2. **Reinicia el controlador virtual** (reinicio normal) para que sirva la app nueva.
3. Abre la app: en *Ajustes de la tanda*, la fila **Modo** tiene tres botones. Pulsa **Ir a punto** → **Leer posición**, escribe solo la Z (30 más) y **IR AL PUNTO**.

En el simulador el robot es el de 0,95 m: no pruebes (858, 242); con movimientos pequeños basta. Si quieres ensayar la carga de parámetros, `Cargar de fichero → primer_contacto_posiciones_fijas` está también ahí; al acabar, pulsa **Valores por defecto**.

---

## 1. Red y permisos (5 min)

1. Portátil con IP **192.168.125.6** en el adaptador del cable; `ping 192.168.125.1` tiene que contestar. (Si sale «Duplicate»: `Set-NetIPInterface -DadTransmits 0` en ese adaptador.)
2. RobotStudio → Controlador → **Request Write Access** y acepta en el FlexPendant.
3. Robot en **Manual**.

## 2. Cargar el programa nuevo (10 min)

1. En **`T_ROB1`**: borra el `MOD_CajaPinza` que hay y carga `lab_carga\MOD_CajaPinza.mod`. **Check Program** → sin errores.
2. Lo mismo en **`T_COM`**.
3. **No uses «Reemplazar todo»** ni edites nada: el fichero ya está listo. (Si quieres comprobarlo: buscar `Local_IO_0_DO1` debe dar **2** resultados y `IrAPunto` otros 2.)
4. **Si «Check Program» da error**, apunta el mensaje (línea incluida) y carga `MOD_CajaPinza.mod.21dic_cargado_en_el_robot`: con ese todo funciona menos el modo «Ir a punto».

Los valores que ya tenía el robot (alturas, posiciones, `confirmarPinza`...) **no cambian** al recargar: son valores guardados.

## 3. Copiar la app nueva y reiniciar (10 min)

1. RobotStudio → Controlador → **File Transfer** (o el pendrive). Copia `lab_carga\CajaPinza` a **`HOME\WebApps\CajaPinza`** del controlador, sustituyendo la que hay.
2. **Reinicia el controlador** (reinicio normal). La app sale de nuevo al arrancar.
3. En el FlexPendant, abre **Celda de cajas**. En la pestaña **Tanda**, en *Ajustes de la tanda*, la fila **Modo** debe tener **tres** botones: **Simulación · Real · Ir a punto**. Si solo ves dos, la app que sirve el controlador sigue siendo la vieja: no se copió bien (paso 3.1).

## 4. Poner los parámetros (5 min)

1. Pon **Play** en `T_ROB1` y `T_COM` (Manual, dispositivo de habilitación a medio recorrido). La app dice **«Listo para empezar»**.
2. Pestaña **Parámetros** → **Cargar de fichero** → toca `primer_contacto_posiciones_fijas` → **Cargar de fichero** → lee lo que dice y acepta.
3. Comprueba (Parámetros):

| Dónde | Debe poner |
|---|---|
| Recogida | Posición de la caja **Fija**; Recogida X **858**, Y **242** |
| Pinza y agarre | Confirmación de la pinza **No esperar**; pausas **1,5 s** (agarrar y soltar); holgura al soltar **10**; Altura de agarre **Cuerda**, «Cuerda sobre la tapa» **20** |
| Movimiento y seguridad | Velocidad máxima **30**; **Alcance máximo 1300** |
| Mesa de depósito | Esquina **−152,5 / 357,5**; largo **460**, ancho **330** |

4. **Ahora mismo no hay que tocar las alturas** (Altura de la cinta y Altura de la mesa): se miden en el paso 6.
5. **No pulses «Valores de la visita»**: pone la posición en *Cámara*.

> Todo cambio que hagas se guarda **solo** en `ultimos_ajustes.csv` (2 s después). Si algo se pierde, **Cargar de fichero → ultimos_ajustes**.

## 5. Probar «Ir a punto» (10 min, sin tocar la mesa)

Con el programa esperando INICIAR TANDA:

1. En *Ajustes de la tanda → Modo* pulsa **Ir a punto** (el título pasa a «Ir a un punto», la cabecera sale en ámbar con «IR A PUNTO» y desaparecen INICIAR TANDA y lo de las cajas). Pulsa **Leer posición**. Sale algo como `X = 600 · Y = -6,5 · Z = 543,4 mm`: es **la punta de los dedos**, en el sistema Base.
2. **Primer movimiento de prueba:** escribe **solo la Z**, con **30 mm más** de la que pone en «Ahora». Deja X e Y **vacías** (se quedan como están). **IR AL PUNTO** → mira que la confirmación diga `X = … (como está), Y = … (como está)` → **OK**.
   - El robot sube 30 mm **en línea recta**, despacio. Debe salir «Ha llegado al punto».
3. Ahora a la marca de la caja: **X 858, Y 242, Z 300** → IR AL PUNTO → OK. La pinza queda **encima de donde va la caja**, a una altura segura.
4. Si dice **«No ha llegado: …»**: apunta el texto (suele ser alcance o límite de ejes: lo para el controlador, no el PC) y prueba **Por articulaciones**, o acércate por pasos.
5. Para parar un movimiento: **suelta el dispositivo de habilitación** o pulsa **ABORTAR**.
6. Para volver a la tanda, pulsa **Real** (o **Simulación**): no cambia nada en RAPID si ya estaba en ese modo.

## 6. Medir las alturas (15 min)

Hay que **tocar las superficies** con las puntas de los dedos y que la app lo anote. Todo en Manual.

**a) Donde se recoge la caja**
1. Con **Ir a punto** ponte en X 858, Y 242, **Z 300**. Baja con el *jog* (despacio) hasta que las puntas **toquen la superficie donde apoya la caja** (junto a la marca, no encima de la caja).
2. En **Parámetros → Recogida**: **Tomar posición del robot → Recogida X, Y y altura de la cinta** → OK. Apunta la z que sale: es la **Altura de la cinta**.
3. El botón también cambia X e Y a donde has tocado. **Vuelve a escribir Recogida X = 858 e Y = 242** (o deja lo que has tocado y pon la caja ahí: marca el punto con cinta).

**b) Donde se deja la caja**
1. **Ir a punto**: X 50, Y 528, Z 300. Baja con el *jog* hasta tocar la superficie donde caerá la caja.
2. Pestaña **Mesa de depósito** → **Tomar posición del robot → esquina y altura de la mesa** → OK. Apunta la z (**Altura de la mesa**).
3. **Vuelve a escribir** `Esquina X = −152,5` y `Esquina Y = 357,5` (el botón las cambia).
4. Mira que **de verdad hay mesa** debajo de toda la zona: la caja ocupa **x de −137,5 a 237,5 e y de 407,5 a 647,5**.

Referencia (no son verdad aquí, solo orientan): trabajo antiguo, recogida ≈ **−7** y palé ≈ **+1**; ayer en la app `zCinta` 100 y `mesaZ` 0.

**c)** Comprueba el **largo de la pinza** (`tcpZ` = 147) y vuelve a **Pinza y agarre**: Cuerda sobre la tapa = **20**.

## 7. Primer ciclo (30 min)

1. Pon la caja: **centro en (858, 242)**, lado largo (375 mm) en la dirección **X** de la base, la cuerda en el centro de la tapa. Si los dedos no pasan a los dos lados de la cuerda, **no muevas la caja**: pon *Giro de la pinza* = 90.
2. Orden de arranque (**no lo cambies**): **puente → PC → Reset y Play → app**.
   - Puente (una PowerShell):
     ```powershell
     cd C:\Users\Viktor\source\repos\TFM_Windows\robotica\puente_egm\PuenteEgm\bin\Release\net8.0
     .\PuenteEgm.exe "\\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica\salida_lab\config.celda.json"
     ```
   - PC (otra PowerShell):
     ```powershell
     cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
     & "C:\Program Files\Python311\python.exe" -m celda.ciclo celda\config_celda_lab_fija.json
     ```
   - Robot: **Reset y Play** en `T_ROB1` y `T_COM`; en la app, pon **Modo → Real** (si estabas en *Ir a punto*, INICIAR TANDA no se ve) y pulsa **INICIAR TANDA**.
3. **Antes de dar CAJA EN POSICIÓN, lee la consola del PC.** Tiene que decir:
   - `!!! SIN CAMARA: la caja es la fija del JSON (375 x 240 x 130 mm ...)`
   - `ALTURAS: z_cinta … mm, z_mesa … mm … El TCP agarra a z = …`: **tienen que ser las que mediste en el paso 6**.
   - al arrancar la caja: `caja 1 de 1 (375 x 240 x 130 mm, giro 0 grados, recoge en (858, 242), a 891 mm de la base) -> mesa (50, 528)`.
   - Si algo no es lo que esperas, **para**.
4. **CAJA EN POSICIÓN.** Primer descenso a 30 mm/s, **mano en el paro**: mira los dedos hasta la cuerda **sin que cierren**. Si bajan a un lado, ajusta la posición; si no llegan o se pasan, ajusta *Cuerda sobre la tapa* (1 mm de cuerda = 1 mm de z).
5. Cierra, sube 10 cm y comprueba que la caja **cuelga bien**. Cruza, suelta a 10 mm de la mesa y vuelve a la espera.

## 8. Si algo falla

| Qué ves | Qué hacer |
|---|---|
| El modo **Ir a punto** dice «es el antiguo» | El módulo nuevo no está cargado en `T_ROB1` y `T_COM`: paso 2. |
| «RAPID está parado» / «todavía no espera INICIAR TANDA» | Play (Manual, habilitación) y espera «Listo para empezar». |
| «No ha llegado: Error NNNN…» | Mira el **Event Log** del controlador, apunta el número; prueba *Por articulaciones*. |
| El PC dice `alcance maximo 790` | Falta `alcanceMax` 1300: paso 4. |
| El PC dice `RAPID tiene la posicion de la caja en Camara` | Pon *Posición de la caja* = **Fija**. |
| `fallo_pinza` | *Confirmación de la pinza* = **No esperar**. |
| «El PC no está conectado a RAPID (T_COM)» | Orden de arranque (puente → PC → Play) y cortafuegos `RapidSockets` (ver la guía de ayer). |
| El robot no se mueve en Manual | Dispositivo de habilitación a **medio recorrido** y motores en ON. |
| La app dice «Caben 0 cajas» | Solo es una estimación (con esta zona dice 1); manda el PC. |

## 9. Antes de irte: llévate todo (10 min)

1. **La carpeta de la app, entera.** RobotStudio → File Transfer: copia **`HOME\WebApps\CajaPinza`** a `Desktop\TFM_RAPID\vuelta_22dic\CajaPinza` (o al pendrive). Dentro, en `datos\`, vienen:
   - `parametros\ultimos_ajustes.csv` (lo último que usaste), y los ficheros que hayas guardado con «Guardar en fichero»;
   - `tandas\historial.csv` (una línea por tanda).
2. **Guarda con nombre** lo que ha funcionado: Parámetros → nombre `lab_22dic` → **Guardar en fichero** (queda en `datos\parametros`, junto a lo demás).
3. **Backup del controlador:** RobotStudio → Controlador → **Backup** → *Create Backup* a una carpeta del portátil. Incluye los programas y los valores guardados.
4. Del PC: copia `registros\puente.csv` (carpeta `net8.0\registros` del puente) y **pega la consola** del PC en un fichero de texto.
5. Si lo vas a **volver a copiar la app** al controlador otro día, **trae antes esta carpeta**: sustituirla sin traerla borra lo guardado.

## Lo que NO se hace hoy

- No se usa la cámara ni se recalibra.
- No «Valores de la visita» ni «Reemplazar todo» en el editor de RAPID.
- No se sube la velocidad de 30 mm/s hasta tener un ciclo entero bien.
