# Primer contacto sin cámara: la caja en un punto conocido

> **Para el día del laboratorio, el paso a paso está en [manual_hoy_22dic.md](manual_hoy_22dic.md).** Esta guía explica de dónde salen las posiciones y qué se aprendió el 21-dic.

**Para qué:** que el robot real coja una caja y la deje **sin cámara**. El 21-dic la cámara, calibrada «en casa», puso la caja a 640 mm de donde estaba y el robot fue **exactamente** a ese punto equivocado (el seguimiento del puente fue de 0,04 mm). Hasta calibrar la cámara tocando esquinas (Bloque 5 de [visita_1_lab.md](visita_1_lab.md)), la caja va en un punto que tú conoces.

## Las posiciones (sistema **Base** del robot, mm)

Salen del trabajo de Robótica Industrial (mismo robot y misma posición y orientación de la base, dicho por Víctor el 22-dic; la mesa es otra).

| Qué | Valor | De dónde sale |
|---|---|---|
| **Recogida**: centro de la caja | X **858**, Y **242** | Centro de los 4 puntos de la zona de recogida medidos con el robot el 8-may-2026: (771,9; 374,6), (933,0; 384,5), (969,5; 142,3), (756,4; 67,1). A 891 mm del eje de la base. |
| **Depósito**: zona | esquina (**−152,5; 357,5**), **460 × 330** | El palé 3×3 de aquel trabajo: celdas en x −102,5 / 57,5 / 217,5 e y 367,5 / 527,5 / 687,5. |
| Dónde deja el PC la primera caja | centro (**105,0; 527,5**): ocupa x de −82,5 a 292,5 e y de 407,5 a 647,5 | Calculado con el planificador del PC (hueco 40, junta 15, caja 375 × 240). |
| **Alturas** (`zCinta`, `mesaZ`) | **no están en el fichero: se miden** | Paso 4. En el trabajo antiguo: superficie de recogida ≈ −7 mm y palé ≈ +1 mm; el 21-dic la app tenía `zCinta` 100 y `mesaZ` 0; `PM_correcciones_22dic.csv` pone `zCinta` 0. |

**Que valgan X e Y no basta:** tiene que haber **mesa de verdad** debajo de las dos zonas (la caja ocupa 375 × 240 mm; el palé antiguo solo vale como zona) y las alturas pueden ser otras.

**Alcance.** En el trabajo antiguo la brida llegó a **1004 mm** de la base. Un GoFa de 0,95 m no llega a eso; el de 1,52 m sí. **Mira la etiqueta del robot** (`CRB 15000-10/1.52` o `CRB 15000-5/0.95`): si pone 0.95, **esto no vale**: deja `alcanceMax` en 790 (el PC rechaza entonces la recogida antes de mover nada) y acerca la recogida. Con 1.52 vale el `alcanceMax` de 1300 del fichero; si por alcance algo no llega, que pare ABB, no el PC.

## Antes de ir (portátil)

Nada que instalar. El PC ya trae `celda/config_celda_lab_fija.json` (como `config_celda_lab.json`, pero **sin sección de cámara** y con `percepcion.caja_fija` = 375 × 240 × 130 mm, giro 0). Al arrancar escribe en grande `!!! SIN CAMARA ... !!!`.

La app del FlexPendant cambió (el **alcance máximo** ahora se escribe): **vuelve a cargar la carpeta `CajaPinza`** como en el Bloque 3 (la app que sirve el controlador es una copia) y reinicia la app. Está lista en `Desktop\TFM_RAPID\lab_carga\CajaPinza`.

El fichero de parámetros, `primer_contacto_posiciones_fijas.csv`, va **dentro de la carpeta de la app** (`CajaPinza\datos\parametros`): al copiar la app al controlador ya está donde la app lo busca. Todo lo que la app guarda después (ficheros de ajustes, `ultimos_ajustes.csv`, historial de tandas) va a esa misma carpeta, `HOME\WebApps\CajaPinza\datos`, y se vuelve con ella.

## En el laboratorio

1. **Etiqueta del robot** (arriba): 1.52 → sigue; 0.95 → para y avísame.
2. **Parámetros.** En la app: **Parámetros → Cargar de fichero → primer_contacto_posiciones_fijas** y revisa lo que dice antes de aceptar. Pone: posición de la caja **Fija**, recogida (858, 242), **confirmación de la pinza «No esperar»**, pausas de 1,5 s al agarrar y al soltar, holgura 10 mm, **velocidad 30 mm/s**, **alcance 1300** y la zona de depósito. **No uses el botón «Valores de la visita»**: pone la posición en *Cámara*.
3. **Pon la caja.** Con su centro en (858, 242), el **lado largo (375 mm) en la dirección X de la base** (giro 0) y la cuerda en el centro de la tapa. Marca el punto en la mesa con cinta. Si los dedos no pasan a los dos lados de la cuerda, no muevas la caja: **Giro de la pinza** = 90 (Pinza y agarre).
4. **Mide las alturas** (robot en **Manual**, mano en el dispositivo de habilitación, antes de pulsar INICIAR TANDA: con la tanda en marcha la app no deja tomar posiciones):
   - **Recogida:** con el *jog* baja la punta de los dedos hasta **tocar la superficie donde apoya la caja**, junto a la marca. Botón **Tomar posición del robot → Recogida X, Y y altura de la cinta**. Apunta la z. **Vuelve a escribir Recogida X = 858 e Y = 242** (el botón las cambia por donde has tocado).
   - **Depósito:** toca con los dedos la superficie donde caerá la caja (x ≈ 105, y ≈ 528). Botón **Tomar posición del robot → esquina y altura de la mesa** y **vuelve a escribir** `mesaX0` = −152,5 e `mesaY0` = 357,5. Si ahí no hay mesa, mueve la zona a donde la haya: es lo único que hay que cambiar.
   - Comprueba que la **pinza** es la de 147 mm (`tcpZ`).
5. **Arranca, en este orden:** puente → PC → Reset y Play en `T_ROB1` y `T_COM` → app → **INICIAR TANDA** → **CAJA EN POSICIÓN**.

   ```powershell
   cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
   & "C:\Program Files\Python311\python.exe" -m celda.ciclo celda\config_celda_lab_fija.json
   ```

6. **Antes de que se mueva, lee la consola del PC.** Debe decir `SIN CAMARA` (tamaño y giro de la caja) y una línea `ALTURAS: z_cinta ..., z_mesa ...`: tienen que ser las que mediste en el paso 4. Si no, para.
7. **Qué debe pasar:** va al punto de espera, se coloca sobre la caja, **baja a z = zCinta + 130 + cuerda** (cuerda = 20 mm, como la dejó la app el 21-dic), cierra, espera 1,5 s, sube, cruza hasta (105; 527,5), baja y suelta a 10 mm de la mesa. **Primer descenso a 30 mm/s con la mano en el paro**, y mira los dedos hasta la cuerda **antes de cerrar**.

## Si algo falla

| Qué ves | Qué es |
|---|---|
| El PC dice `a 891 mm del eje del robot (alcance maximo 790)` | Falta cargar el fichero de parámetros (`alcanceMax`). |
| El PC dice `RAPID tiene la posicion de la caja en Camara` | La posición de la caja está en *Cámara*: ponla en **Fija** (Parámetros → Recogida). |
| Dice `fallo_pinza` | `confirmarPinza` sigue en *Esperar*: ponlo en **No esperar** (es un valor guardado en el robot: recargar el módulo no lo cambia). |
| La app dice «Caben 0 cajas» | Solo es una estimación (la app cuenta el hueco por los cuatro lados). Con este fichero dice 1; el PC es el que decide. |
| Se para el robot sin mensaje del PC | Lo para el controlador (alcance, ejes, singularidad, colisión): mira el *Event Log* y mueve el punto. |
| Los dedos bajan al lado de la caja | La caja no está donde la marca: vuelve a poner el centro en (858, 242) o toma la posición con los dedos sobre la cuerda. |

## Lo que se aprendió el 21-dic (para no repetirlo)

- **Red:** portátil con IP fija **192.168.125.6/24** en el adaptador del cable al controlador (192.168.125.1, puerto de gestión). Si Windows la deja en *Duplicate*: `Set-NetIPInterface -DadTransmits 0` en ese adaptador.
- **Cortafuegos del controlador:** `RapidSockets` estaba **cerrado en la red privada** y T_COM no podía conectar con el PC («El PC no está conectado a RAPID»). Se arregló con `FIREWALL_MANAGEMENT → RapidSockets → EnableOnPrivateNet = true`.
- **Valores guardados (PERS compartidos):** recargar el módulo **no cambia** los que ya existen (`ipPC`, `confirmarPinza`...): se cambian en la app o en *Program Data*, y no con «Reemplazar todo» en el editor.
- **Reloj:** el del controlador va unos **24 min por detrás** del portátil: al comparar el *Event Log* con la consola del PC, suma esos minutos.
- **Motores:** solo encendieron en **Manual**, con el dispositivo de habilitación **a medio recorrido**; en Auto el controlador de seguridad rechazó el modo.
- **Protecciones propias quitadas:** el 21-dic el puente paró por `desviacion_excesiva` (giro). Ahora el puente y el PC aceptan desviaciones de 2000 mm y 10 rad y un espacio de ±1500 mm: lo que no alcance o no pueda, lo para el controlador de ABB.
- **Pinza:** una sola salida (`Local_IO_0_DO1`), sin sensor de pinza cerrada → `confirmarPinza` en *No esperar* y pausas de 1,5 s.
- **Cámara:** la calibración «en casa» (tablero sin tocar esquinas) dio valores absurdos (`fx` ≈ 9100, cámara a 6,4 m) y el PC siguió con «Voy igualmente». Antes de volver al modo *Cámara*: calibración **medida** tocando esquinas, borrar las fotos malas y mirar que la focal y la altura de la cámara tengan sentido. Desde el 22-dic el PC, además, se niega por defecto a moverse si la cámara pone la caja fuera de la zona permitida (`recogida_estricta`).
