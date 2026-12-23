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

1. En **`T_ROB1`**: borra el `MOD_CajaPinza` que hay y carga `C:\Users\Viktor\Desktop\TFM_RAPID\lab_carga\MOD_CajaPinza.mod`. **Check Program** → sin errores.
2. Lo mismo en **`T_COM`**.
3. **No uses «Reemplazar todo»** ni edites nada: el fichero ya está listo. (Si quieres comprobarlo: buscar `Local_IO_0_DO1` debe dar **2** resultados y `IrAPunto` otros 2.)
4. **Si «Check Program» da error**, apunta el mensaje (línea incluida) y carga `MOD_CajaPinza.mod.21dic_cargado_en_el_robot`: con ese todo funciona menos el modo «Ir a punto».

Los valores que ya tenía el robot (alturas, posiciones, `confirmarPinza`...) **no cambian** al recargar: son valores guardados.

## 3. Copiar la app nueva y reiniciar (10 min)

1. RobotStudio → Controlador → **File Transfer** (o el pendrive). Copia `lab_carga\CajaPinza` a **`HOME\WebApps\CajaPinza`** del controlador, sustituyendo la que hay.
2. **Reinicia el controlador** (reinicio normal). La app sale de nuevo al arrancar.
3. En el FlexPendant, abre **Celda de cajas**. En la pestaña **Tanda**, en *Ajustes de la tanda*, la fila **Modo** debe tener **tres** botones: **Simulación · Real · Ir a punto**. Si solo ves dos, la app que sirve el controlador sigue siendo la vieja: no se copió bien (paso 3.1).

## 4. Poner y vigilar los parámetros (15 min)

**Cargar**

1. Pon **Play** en `T_ROB1` y `T_COM` (Manual, dispositivo de habilitación a medio recorrido). La app dice **«Listo para empezar»**.
2. Pestaña **Parámetros** → **Cargar de fichero** → toca `primer_contacto_posiciones_fijas` → **Cargar de fichero** → lee lo que dice y acepta.
3. **No pulses «Valores de la visita»**: pone la posición en *Cámara*.

> Todo cambio que hagas se guarda **solo** en `ultimos_ajustes.csv` (2 s después). Si algo se pierde, **Cargar de fichero → ultimos_ajustes**.

**Qué vigilar.** Ayer el robot fue a un punto equivocado sobre todo porque **la cámara dio una posición mala** (367, 40 en vez de 950, 300), pero **los parámetros no pararon nada**: la altura de la cinta estaba tecleada (100), el PC dejó ir al robot aunque la caja quedaba fuera de la zona, la velocidad estaba a 100 mm/s en vez de 30, las pausas al agarrar y soltar a 0 s y la confirmación de la pinza en *Esperar* (de ahí el `fallo_pinza`). Hoy cada uno de estos hay que **mirarlo con los ojos**. Los marcados con ★ mueven el robot a un **sitio**: si uno está mal, va a otro punto o se estrella. Se rellenan **tocando con la pinza** (botón **«Usar X / Y / Z del robot»** junto a cada campo, paso 6).

| # | Parámetro (dónde está) | Valor de hoy | Si está mal | Cómo se comprueba |
|---|---|---|---|---|
| 1 ★ | **Posición de la caja** (Parámetros → Recogida; solo se cambia en **modo Real**) | **Fija**: el robot va siempre a Recogida X, Y y **tú pones la caja ahí**. *Cámara* es dejar que la cámara diga dónde está: **hoy no** | En *Cámara* el PC se niega («RAPID tiene la posicion de la caja en Camara») | Consola: `caja FIJA en (…)` |
| 2 ★ | **Recogida X, Y** (Recogida) | **858, 242**, o lo que tomes con «Usar X / Y del robot» con los dedos sobre la marca | El robot baja donde no hay caja | Consola: `recoge en (858, 242)`; primer descenso mirando, sin cerrar |
| 3 ★ | **Altura de la cinta** (Recogida) | **La que midas tocando.** Ayer 100 (tecleada), otra fuente decía 0, el trabajo antiguo −7 | Muy baja: los dedos aplastan la caja o la mesa. Muy alta: cierran en el aire | Consola: `El TCP agarra a z = …` = esta altura + 150 |
| 4 ★ | **Altura de la mesa** (pestaña Mesa de depósito) | **La que midas tocando** | Suelta la caja desde demasiado alto, o la empuja contra la mesa | Consola: `suelta a z = …` |
| 5 ★ | **Esquina X, Y y tamaño** de la zona (Mesa de depósito) | **−152,5 · 357,5 · 460 × 330** | La caja se deja donde no hay mesa | **Mira que hay mesa** en x −82,5…292,5 e y 407,5…647,5; consola: `-> mesa (105, 528)` |
| 6 ★ | **Largo de la pinza**, `tcpZ` (Pinza y agarre) | **147** (de la brida a la punta de los dedos, con regla) | Todas las alturas se desplazan lo que falle. **No lo cambies después de medir las alturas** | Consola: `largo de la pinza 147 mm` |
| 7 | **Cuerda sobre la tapa** (Pinza y agarre, con el agarre en *Cuerda*) | **20 mm** | Los dedos cierran por encima o por debajo de la cuerda | Consola: `AGARRE: CUERDA +20 mm`; primer descenso |
| 8 | **Alto de la caja** (**no está en la app**: es `caja_fija` del JSON del PC) | **130 mm** | La z de agarre sale mal | Consola: `alto de la caja 130 mm`; mide la caja real |
| 9 ★ | **Punto de espera X, Y, Z** (Movimiento y seguridad) | **750 · 200 · 300** (de ayer) o uno despejado que tomes con «Usar … del robot» | Es el primer sitio al que va el robot: si hay algo en medio, choca | Llévalo allí a mano con *Ir a punto* antes del ciclo y mira que está libre |
| 10 | **Velocidad máxima** (Movimiento y seguridad) | **30 mm/s** | A 100 mm/s no da tiempo a parar | Consola: `velocidad 30 mm/s` |
| 11 | **Confirmación de la pinza** (Pinza y agarre) | **No esperar** | Con *Esperar* el ciclo para al cerrar: `fallo_pinza` | Se ve en el panel; si falla, sale `fallo_pinza` |
| 12 | **Pausa al agarrar y al soltar** (Tiempos) | **1,5 s** las dos | Con 0 s sube antes de que la pinza cierre y la caja se cae | Mira el cierre |
| 13 | **Holgura al soltar** (Pinza y agarre) | **10 mm** | A 0 suelta a ras de la mesa | Consola: `holgura al soltar 10 mm` |
| 14 | **Alcance máximo** (Movimiento y seguridad) | **1300** si el robot es el 1.52 (etiqueta); si es el 0.95, 790 | Con 790 el PC rechaza recoger a 891 mm | Consola: `alcance maximo 1300 mm` |

**La consola del PC los dice todos juntos** en una línea antes de mover nada: `PARAMETROS A VIGILAR: caja FIJA en (858, 242) | z_cinta … | z_mesa … | largo de la pinza 147 mm | cuerda +20 mm | holgura al soltar 10 mm | velocidad 30 mm/s | alcance maximo 1300 mm`. Compárala con esta tabla **antes de dar CAJA EN POSICIÓN**. Lo de la pinza (11 y 12) es de RAPID: se mira en la app.

## 5. Probar «Ir a punto» (10 min, sin tocar la mesa)

Con el programa esperando INICIAR TANDA:

1. En *Ajustes de la tanda → Modo* pulsa **Ir a punto** (el título pasa a «Ir a un punto», la cabecera sale en ámbar con «IR A PUNTO» y desaparecen INICIAR TANDA y lo de las cajas). Pulsa **Leer posición**. Sale algo como `X = 600 · Y = -6,5 · Z = 543,4 mm`: es **la punta de los dedos**, en el sistema Base.
2. **Primer movimiento de prueba:** escribe **solo la Z**, con **30 mm más** de la que pone en «Ahora». Deja X e Y **vacías** (se quedan como están). **IR AL PUNTO** → mira que la confirmación diga `X = … (como está), Y = … (como está)` → **OK**.
   - El robot sube 30 mm **en línea recta**, despacio. Debe salir «Ha llegado al punto».
3. Ahora a la marca de la caja: **X 858, Y 242, Z 300** → IR AL PUNTO → OK. La pinza queda **encima de donde va la caja**, a una altura segura.
4. Si dice **«No ha llegado: …»**: apunta el texto (suele ser alcance o límite de ejes: lo para el controlador, no el PC) y prueba **Por articulaciones**, o acércate por pasos.
5. Para parar un movimiento: **suelta el dispositivo de habilitación** o pulsa **ABORTAR**.
6. Para volver a la tanda, pulsa **Real** (o **Simulación**): no cambia nada en RAPID si ya estaba en ese modo.

## 6. Medir las alturas y las posiciones (15 min)

Junto a cada parámetro que se mide con la pinza (los ★ de la tabla: recogida X, Y y altura de la cinta; esquina X, Y y altura de la mesa; punto de espera X, Y, Z) hay un botón **«Usar X del robot»**, **«Usar Y del robot»** o **«Usar Z del robot»**. Lee la posición de **la punta de los dedos** (sistema Base) y la pone **solo en ese campo**, tras pedir confirmación con los números delante. Con la pinza en la posición, **no hace falta teclear nada** y no se toca ningún otro campo. (Los botones «Tomar posición del robot» de cada sección siguen estando y rellenan los tres a la vez.)

Hay que tener el largo de la pinza (`tcpZ`) en **147** antes de medir y **no cambiarlo después** (paso 4, fila 6). Todo en Manual, antes de pulsar INICIAR TANDA.

**a) Donde se recoge la caja**
1. Con **Ir a punto** ponte en X 858, Y 242, **Z 300** (encima de la marca). Si quieres que la X e Y sean exactamente las de la marca, baja un poco con el *jog* hasta que la punta de los dedos quede sobre el centro de la marca y, en **Parámetros → Recogida**, pulsa **«Usar X del robot»** junto a *Recogida X* y **«Usar Y del robot»** junto a *Recogida Y* (cada vez, OK).
2. Baja con el *jog* (despacio) hasta que las puntas **toquen la superficie donde apoya la caja** (junto a la marca, no encima de la caja). Pulsa **«Usar Z del robot»** junto a *Altura de la cinta* → OK. Apunta el valor.

**b) Donde se deja la caja**
1. **Ir a punto**: X 50, Y 528, Z 300. Baja con el *jog* hasta tocar la superficie donde caerá la caja.
2. Pestaña **Mesa de depósito** → **«Usar Z del robot»** junto a *Altura de la mesa* → OK. Apunta el valor.
3. La **esquina X, Y** (−152,5 · 357,5) déjala como está, o llévate la punta a la esquina de la zona que prefieras y usa **«Usar X / Y del robot»** junto a *Esquina X mínima* y *Esquina Y mínima*.
4. Mira que **de verdad hay mesa** debajo de toda la zona: la caja ocupa **x de −137,5 a 237,5 e y de 407,5 a 647,5**.

**c) El punto de espera** (donde empieza cada ciclo): si quieres uno despejado, llévate la pinza a un punto libre y alto sobre la caja y pulsa **«Usar X / Y / Z del robot»** en *Punto de espera X, Y y Z* (Parámetros → Movimiento y seguridad). Si no, se queda en 750 · 200 · 300.

Referencia (no son verdad aquí, solo orientan): trabajo antiguo, recogida ≈ **−7** y palé ≈ **+1**; ayer en la app `zCinta` 100 y `mesaZ` 0.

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
   - `PARAMETROS A VIGILAR: caja FIJA en (858, 242) | z_cinta … | z_mesa … | largo de la pinza 147 mm | … | velocidad 30 mm/s | …`: **compárala con la tabla del paso 4**.
   - al arrancar la caja: `caja 1 de 1 (375 x 240 x 130 mm, giro 0 grados, recoge en (858, 242), a 891 mm de la base) -> mesa (105, 528)`.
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

## 10. Si quieres usar la cámara hoy (después del primer ciclo en Fija)

**Respuesta corta: puede funcionar, pero no con la calibración de ayer.** Esa no tiene «un error de unos cm»: puso la caja a **64 cm** (367, 40 en vez de 950, 300) y la midió **1,44 veces más grande**, porque su focal (9102 px) y su distorsión (k2 = −765) son absurdas y se calculó en casa, sin tocar nada con el robot. Con ella el robot vuelve a ir a (367, 40). Lo que sí funciona hoy es **calibrar de nuevo en el laboratorio** (unos 45 min). Se recomienda hacer **antes un ciclo en Fija**: así sabes que robot, pinza y alturas están bien y, si falla la cámara, sabes que es de la cámara.

1. **Cámara fija** sobre la marca, mirando recto hacia abajo, y **no la muevas** hasta acabar. Abre la ventana: `cd C:\` y `\\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica\scripts\app_camara.bat`. Resolución **1280 × 720**, la misma con la que trabajará el PC.
2. **Lente nueva (pestaña 2, «Cámara»):** unas **15 fotos** del tablero A3 moviéndolo e inclinándolo → «Calcular los intrínsecos». **No uses «Usar los intrínsecos de un camara.json anterior» con el de ayer.** Tiene que salir un error **menor de 0,5 px** y una **focal razonable** (con 1280 × 720 suele estar entre 600 y 1200 px; si sale 9000, las fotos no valen: repítelas).
3. **Posición medida (pestaña 3, «Con el robot»):** con el A3 **plano** sobre la superficie de recogida, toca con la **punta de los dedos** las esquinas **[1], [2] y [3]** y escribe `0,0:X,Y`, `8,0:X,Y`, `0,5:X,Y` con la X, Y que lees (modo **Ir a punto → Leer posición**, o el FlexPendant, en Base). La **z** es la **altura de la cinta** del paso 6. «Calcular la posición de la cámara»: error de validación **< 2 mm** (aceptable < 5 mm) y la calibración pasa a **MEDIDA**.
   **Nada más «Guardar todo», comprueba lo guardado (5 s, sin ventana):** en una PowerShell, `cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica` y `& "C:\Program Files\Python311\python.exe" -m celda.comprobar_camara celda\config_celda_lab.json`. Tiene que acabar en **`RESULTADO: creible y MEDIDA`**. Si dice **NO CREIBLE**, la lente (paso 2) está mal: repite las fotos. Si dice **APROXIMADA**, falta tocar las esquinas (paso 3). El PC **ya no arranca** en modo cámara con una calibración no creíble (la de ayer da «la calibracion de la camara … no es creible»).
4. **Comprobar (pestañas 4 y 5):** quita el tablero y pon la caja con la cuerda **sobre la marca**: el error de tamaño en verde (< 10 mm) y el **centro** que da la ventana tiene que coincidir con **(858, 242) a 10 mm o menos** (compruébalo con el flexómetro desde la base). **Si no coincide, no sigas.**
5. **En la app:** *Posición de la caja* = **Cámara**; *Recogida X, Y* = **858, 242** (el sitio donde esperas la caja); *Zona permitida ± X, Y* = **50 mm** (si aceptas más error, **80 como mucho**).
6. **PC** (el de cámara, no el `_fija`): `& "C:\Program Files\Python311\python.exe" -m celda.ciclo celda\config_celda_lab.json`. La consola tiene que decir `caja por CAMARA, esperada en (858, 242) +-(50, 50) mm, si queda fuera NO me muevo` y, al medir, `recoge en (x, y)` con **x e y casi 858 y 242**.

**Si la cámara se equivoca unos cm**
- **Un desplazamiento fijo** (siempre 2 cm a la izquierda): se corrige con *Corrección cámara X, Y* (Parámetros → Recogida). Pon los dedos sobre el centro real de la cuerda, lee la posición (modo **Ir a punto → Leer posición**), compárala con el `recoge en` de la consola y escribe la diferencia.
- **Un error que cambia según dónde pongas la caja:** no se corrige: hay que recalibrar (pasos 2 y 3).
- **La cuerda es fina:** con más de 1 o 2 cm de error los dedos no pasan a los dos lados.
- **«fuera de la zona permitida … no me muevo»:** la cámara o la calibración están mal. **No subas la zona para que pase**: vuelve al paso 3.

*(Desde el 22-dic el PC se niega por defecto a moverse si la caja queda fuera de la zona permitida; antes solo avisaba y por eso ayer fue a (367, 40).)*

---

## Lo que NO se hace hoy

- No se usa la cámara con el `camara_lab.json` de ayer ni sin recalibrarla tocando esquinas (sección 10).
- No «Valores de la visita» ni «Reemplazar todo» en el editor de RAPID.
- No se sube la velocidad de 30 mm/s hasta tener un ciclo entero bien.

## Para la memoria (todo el día)

Lo de hoy es material de la memoria y **no se puede repetir**: ve guardando. La lista completa, con dónde y cómo, está en `memoria/evidencias_robotica/LEEME.md`; lo imprescindible:

- [ ] **Foto de la etiqueta del robot** (modelo y número de serie).
- [ ] **Fotos de la celda** entera, de las dos superficies con la pinza o la cinta métrica tocándolas y de la caja con la cuerda en la marca.
- [ ] **Capturas o fotos de la app**: modo *Ir a punto*, Parámetros (con la tabla del paso 4 cumplida) y Mesa.
- [ ] **Vídeo del primer ciclo** (30-60 s). Va **fuera del repositorio**: anota el nombre y dónde lo guardas.
- [ ] El **texto de la consola del PC** de cada intento y `registros\puente.csv`.
- [ ] El **Event Log** (foto) si sale algún error.
- [ ] Las **medidas** que apuntes: alturas, posición real de la caja, tiempos.
- [ ] Anota la **hora** de cada cosa (la del portátil); el Event Log del controlador va ~24 min por detrás.

Al volver, di «documenta lo de hoy» y Claude lo añade a `memoria/TFM_robotica_diario.md` con lo que cuentes y lo que haya en las carpetas.
