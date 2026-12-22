# Comandos de la celda

Copia y pega, de arriba abajo. Las explicaciones largas están en `manual_robotstudio_cajapinza.md` y `vision.md`.

## Qué quiero hacer

| Quiero | Ve a |
|---|---|
| Probar en simulación (lo normal) | **1 → 2 → 3** |
| Probar en simulación con ROS 2 | **1 → 2 → 4** |
| Modo Real con el **móvil** como cámara | **1 → 2 → 5 → 8** |
| Modo Real con la **webcam** | **1 → 2 → 6 → 8** |
| Modo Real con **fotos** de ejemplo (sin cámara) | **1 → 2 → 7 → 8** |
| Llenar la mesa hasta que no quepan más cajas | **11** |
| Ver la app sin RobotStudio | **9** |
| He reiniciado el PC y el puente falla | **0** |
| Estoy en el **laboratorio**, con el robot real (la IP del portátil es otra) | **0 bis** y `visita_1_cuerda.md` |
| Algo falla | **10** |

**Dónde se escribe cada comando:** **[Windows]** = PowerShell. **[Linux]** = terminal de Ubuntu (WSL2).

**Orden siempre:** puente → PC → RobotStudio (Reset y Play) → app.

**Un solo PC a la vez:** o `celda.ciclo` en Windows, o `ros2 launch`; nunca los dos (RAPID contestaría a uno lo que pregunta el otro). Con el móvil o la webcam, siempre Windows.

---

## 0. Después de reiniciar el PC (la IP cambia)

Hazlo si el puente se cierra con `La dirección solicitada no es válida en este contexto` (error 10049) o el PC da `timed out`. Con el puente parado, pega cada bloque **entero**.

**a. [Windows]** PowerShell normal. Pone la IP nueva en el puente y en el PC, y la enseña:

```powershell
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object InterfaceAlias -like '*WSL*').IPAddress
$puente = "C:\Users\Viktor\Desktop\TFM_RAPID\config.celda.json"
(Get-Content $puente -Raw) -replace '"ip_control": "[0-9.]+"', "`"ip_control`": `"$ip`"" | Set-Content $puente -NoNewline
foreach ($n in "windows","real_movil","real_webcam") { $f = "\\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica\celda\config_celda_$n.json"; (Get-Content $f -Raw) -replace '"host": "172\.[0-9.]+"', "`"host`": `"$ip`"" | Set-Content $f -NoNewline }
"IP nueva: $ip"
```

**b. [Windows]** PowerShell **como administrador** (cortafuegos; solo hace falta para ROS 2):

```powershell
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object InterfaceAlias -like '*WSL*').IPAddress
Remove-NetFirewallRule -DisplayName "PuenteEgm control desde WSL" -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "PuenteEgm control desde WSL" -Direction Inbound -Protocol TCP -LocalPort 7001 -LocalAddress $ip -RemoteAddress ($ip -replace '\.1$', '.0/20') -Profile Any -Action Allow
```

**c.** Lanza el puente (apartado 1).

---

## 0 bis. En el laboratorio: la IP del portátil es la que ve el robot · [Windows]

En el laboratorio el puente y `celda.ciclo` corren en Windows y el robot es otro equipo. La IP del portátil, vista desde el robot, tiene que estar en tres sitios: `ipPC` de `MOD_CajaPinza.mod`, la configuración del puente (`rapid.ip`) y el dispositivo UDP `EGMsensor` del controlador. **No uses el script de §0 en el laboratorio:** pone `ip_control` en la IP de WSL, y con el puente y el PC en Windows tiene que ser `127.0.0.1`.

`scripts\configurar_lab.ps1` lo deja todo listo con una sola IP. Escribe copias en `salida_lab\` (no se sube a git) y **no toca los originales** de la simulación ni carga nada en el robot.

**a.** Conecta el cable al controlador y mira qué adaptadores hay (sin parámetros los lista con su IPv4):

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
powershell -ExecutionPolicy Bypass -File .\scripts\configurar_lab.ps1
```

**b.** Genera los ficheros. `-Controlador` es la IP del controlador (la que te den en el laboratorio; `192.168.125.1` en el puerto de servicio): busca el adaptador del portátil que está en su red y usa su IP. Si no hay ninguno, dice qué revisar (cable, IP fija sin poner); si hay varios, pregunta cuál. Si prefieres decirle la IP del portátil, añade `-Ip <IP>`.

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
powershell -ExecutionPolicy Bypass -File .\scripts\configurar_lab.ps1 -Controlador 192.168.125.1
```

**c.** Las reglas del cortafuegos (entrada TCP 5010 y UDP 6511, solo desde el controlador) hacen falta una vez y se crean **como administrador**. Si no lo eres, el script lo avisa y sigue: repite el mismo comando en una PowerShell de administrador. Para borrarlas al terminar:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
powershell -ExecutionPolicy Bypass -File .\scripts\configurar_lab.ps1 -Quitar
```

**d.** Al final, el script imprime qué cargar en el robot y en qué orden. En resumen: (1) la configuración del dispositivo UDP, `salida_lab\SIO_EGMsensor.cfg` (RobotStudio, Controlador, Configuración, Comunicación, Cargar parámetros, reemplazando duplicados); (2) `salida_lab\MOD_CajaPinza.mod` en `T_ROB1` y `T_COM`; (3) **reiniciar el controlador**; (4) el puente con `salida_lab\config.celda.json`; (5) el PC con `celda\config_celda_lab.json`; (6) Reset, Play y la app.

**Ensayar en casa con el controlador virtual por red:** `-Casa` usa la IP real del portátil en lugar de `127.0.0.1` para comprobar que T_COM y el EGM conectan por red. Carga los mismos ficheros en el controlador virtual (con el `.cfg` y reinicio). El éxito es ver `primer datagrama` en el puente y a RAPID conectado.

**Volver a la simulación:** `-Local` deja todo en `127.0.0.1`. Carga ese `MOD_CajaPinza.mod` y ese `.cfg`, o los originales del repositorio.

---

## 1. Puente EGM (siempre) · [Windows]

En una PowerShell **solo para él**. No la cierres.

```powershell
cd C:\Users\Viktor\source\repos\TFM_Windows\robotica\puente_egm\PuenteEgm\bin\Release\net8.0
```

```powershell
.\PuenteEgm.exe "C:\Users\Viktor\Desktop\TFM_RAPID\config.celda.json"
```

**Debe decir:** `semantica=absoluta`, `control TCP <la IP>:7001` (la IP de WSL, que cambia al reiniciar el PC: apartado 0), `socket de RAPID TCP 127.0.0.1:5010` y `Puente en marcha`.

---

## 2. RobotStudio y la app (siempre)

1. Abre en **RobotStudio 2023** el proyecto **Proyecto_1mayo_RS2023** (no el antiguo TFM_3).
2. Lanza el PC (apartado 3, 4, 5, 6 o 7).
3. Espera unos 10 segundos. En RobotStudio: **Reset** y **Play** (una sola vez). Comprueba que `T_ROB1` y `T_COM` están en marcha, no en `stopped`.
4. Abre la app: pestaña **Controlador → FlexPendant** → menú de aplicaciones → **Celda de cajas**.

- Si la app no aparece: **Controlador → Reiniciar → Reinicio normal**.
- Solo si ha cambiado el módulo: carga `Desktop\TFM_RAPID\RAPID\MOD_CajaPinza.mod` en **`T_ROB1` y `T_COM`** (los ajustes vuelven a los de fábrica).
- **Cada tanda hay que darle Reset y Play.** Cuando T_ROB1 acaba o se para (error, ABORTAR, mesa llena) no se reanuda sola. Se ve en el Event log: `Programa detenido`.

---

## 3. Simulación (lo normal) · [Windows]

En **otra** PowerShell:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& "C:\Program Files\Python311\python.exe" -m celda.ciclo celda\config_celda_windows.json
```

**Debe decir:** `Esperando al socket de RAPID del puente (control en <la IP>:7001)...` sin `timed out`.

**En la app:**
1. Pestaña **Parámetros → Valores por defecto** (importante si antes usaste el modo Real).
2. Pestaña **Tanda**: modo **Simulación** y número de **Cajas**.
3. **INICIAR TANDA** y, en cada caja, **CAJA EN POSICIÓN**.

**Otra tanda:** vuelve a lanzar el comando del PC y da **Play** otra vez. El puente se queda abierto.

---

## 4. Simulación con ROS 2 · [Linux]

Vale para simulación y para las fotos de ejemplo (apartado 7). **No** para el móvil ni la webcam: esos van con PowerShell (apartados 5 y 6), y con `ros2 launch` cerrado.

Solo si ha cambiado algo de la carpeta `ros2/`, compila:

```bash
cd ~/ros2_ws && source /opt/ros/humble/setup.bash && colcon build --symlink-install --packages-select robotica_bimanual
```

Comprueba que Linux llega al puente (debe decir `conecta`):

```bash
HOST=$(ip route show default | awk '{print $3}'); timeout 5 bash -c "echo > /dev/tcp/$HOST/7001" && echo "conecta con $HOST" || echo "NO conecta con $HOST"
```

Lanza la celda:

```bash
cd ~/ros2_ws && source /opt/ros/humble/setup.bash && source install/setup.bash && export PYTHONPATH=$HOME/repos/tfm-robotica-bimanual/robotica:$PYTHONPATH && ros2 launch robotica_bimanual celda_real.launch.py config:=$HOME/repos/tfm-robotica-bimanual/robotica/celda/config_celda.json host:=$(ip route show default | awk '{print $3}')
```

(`celda_real.launch.py` vale también para simulación: manda el fichero `config`.)

**Debe decir:** `Esperando a RAPID por /rapid/estado (socket del puente)...`. Luego, **Reset** y **Play**, y la app como en el apartado 3.

Para ver lo que pasa, en otra terminal:

```bash
source /opt/ros/humble/setup.bash && ros2 topic echo /celda/estado
```

---

## 5. Modo Real con el móvil · [Windows]

### 5.1 Móvil

1. Abre `https://celda-camara.onrender.com/c/TU-CLAVE` (cambia `TU-CLAVE` por la `CLAVE` de Render).
2. Permite la cámara. Móvil **en horizontal, mirando recto hacia abajo** y fijo.

La primera vez puede tardar un minuto en abrir. Al acabar, cierra la página (el plan gratis de Render tiene 5 GB al mes).

### 5.2 Preparar la PowerShell (una vez por ventana)

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
```

```powershell
$py = "C:\Program Files\Python311\python.exe"
```

```powershell
$camara = 'https://celda-camara.onrender.com/c/TU-CLAVE'
```

Cambia `TU-CLAVE` por la `CLAVE` de Render y déjala entre **comillas simples** (si lleva `$`, PowerShell la rompería con comillas dobles). La clave no se escribe en ningún fichero del repositorio.

### 5.3 Calibrar (solo si has movido el móvil)

Caja **cerrada** en el centro de la imagen, sobre una superficie plana de otro color. Cambia los números por los tuyos (mm; los de abajo son los de la caja actual):

| Opción | Qué es |
|---|---|
| `--altura 710` | del móvil a la superficie donde se apoya la caja |
| `--alto 130` | alto de la caja |
| `--caja-real 370x235` | largo x ancho de la tapa |
| `--color negro` | solo si la caja es negra (si es marrón o roja, no lo pongas) |

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& $py -m vision.ver_camara --url $camara --altura 710 --alto 130 --caja-real 370x235 --guardar-calibracion celda\camara_webcam_cajaroja.json --z 220 --centro 700,0
```

**Debe decir:** `Calibrada con tu caja`. Cierra la ventana con `q`. El móvil guarda su calibración en `camara_webcam_cajaroja.json` (la que lee `config_celda_real_movil.json`); la webcam usa `camara_webcam.json`.

### 5.4 Comprobar

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& $py -m vision.ver_camara --url $camara --calibracion celda\camara_webcam_cajaroja.json --z 220 --alto 130
```

Gira y mueve la caja: debe seguir marcando casi **370 x 235**. Cierra con `q`.

### 5.5 Lanzar la celda

`celda\config_celda_real_movil.json` ya trae `alto_mm` 130, `color` marron y la calibración de 5.3: si cambias de caja, cambia ahí `alto_mm` y `color` (`negro` o `marron`). Con el puente en marcha:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& $py -m celda.ciclo celda\config_celda_real_movil.json --url $camara
```

**Orden que no falla** (si no, RAPID contesta tarde, con respuestas de la ejecución anterior):
1. **Un solo PC.** Cierra `ros2 launch` y cualquier otra ventana con `celda.ciclo`.
2. En RobotStudio: **Reset** y **Play**. Comprueba que `T_ROB1` y `T_COM` salen en marcha, no en `stopped`.
3. Lanza el comando de arriba (si RAPID aún no contesta, aguanta hasta 90 s y avisa).
4. En la app, apartado **8**: **INICIAR** y, con la caja puesta, **CAJA EN POSICIÓN**. Desde ese botón el PC tiene 185 s para decidir (`tMaxCamara` + `tMaxPc`), así que lanza el PC antes.

**Qué verás en el PC cuando llega la caja:**
- La ventana de la cámara marca la caja en **naranja** (la ve pero se mueve), **azul** (quieta: guarda datos para la mediana) y **verde** (medida fijada). La app dice «Midiendo la caja».
- Consola: `Celda: caja 1 de N (largo x ancho x alto mm, giro …) -> mesa (x, y)` y `'adelante' dado a los X s de dar RAPID la caja (ajustes …, medida …, reparto …)`. Ese X y sus fases son lo que le ha costado decidir. Después el robot se mueve.
- `Celda: tiro la respuesta atrasada …` es normal tras un Reset: es lo que RAPID contestó tarde a una pregunta anterior.
- `Celda: medida sin estabilizar …` : no ha podido juntar 3 medidas seguidas con la caja quieta en `tMaxCamara` y usa la mediana de las que tiene (fotos del móvil muy lentas o caja que se mueve).
- `fuera de la zona permitida … no me muevo`: el PC se para (por defecto desde el 22-dic-2026). Para que solo avise y vaya igualmente, `celda.recogida_estricta: false` en el JSON.

---

## 6. Modo Real con la webcam · [Windows]

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
```

```powershell
$py = "C:\Program Files\Python311\python.exe"
```

Saber qué número es cada cámara (normalmente `0` portátil, `1` webcam):

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& $py -m vision.ver_camara --listar --ver
```

Calibrar con tu caja (webcam **mirando recto hacia abajo**; mismos números que en 5.3). Cierra con `q`:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& $py -m vision.ver_camara --indice 1 --tam 1280x720 --altura 700 --alto 120 --caja-real 310x210 --color negro --guardar-calibracion celda\camara_webcam.json --z 220 --centro 700,0
```

O calibrar con el tablero impreso y ajustar la detección con la ventana (más preciso): **doble clic en `scripts\app_camara.bat`** (recuerda la cámara,
la resolución y lo de la última vez; «Guardar todo» deja `celda\camara_lab.json` y la sección `camara` de `celda\config_celda_lab.json`). Desde la terminal,
solo si quieres saltarte lo recordado:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& $py -m calibracion.app_camara --indice 1 --tam 1280x720
```

Lanzar la celda (antes, en `celda\config_celda_real_webcam.json`: `alto_mm` y, si la caja es negra, añade `"color": "negro",` dentro de `camara`):

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
& $py -m celda.ciclo celda\config_celda_real_webcam.json --indice 1
```

> La webcam guarda su calibración en `camara_webcam.json`; el móvil, en `camara_webcam_cajaroja.json`. No se pisan.

Sigue con **Reset**, **Play** y el apartado **8**. El orden y lo que verás en el PC son los de 5.5.

---

## 7. Modo Real con fotos de ejemplo (sin cámara) · [Linux]

Solo la primera vez, si no existe la carpeta `ejemplos_vision`:

```bash
cd ~/repos/tfm-robotica-bimanual/robotica && python3 -m vision.generar_ejemplos ejemplos_vision
```

Con el puente en marcha:

```bash
cd ~/ros2_ws && source /opt/ros/humble/setup.bash && source install/setup.bash && export PYTHONPATH=$HOME/repos/tfm-robotica-bimanual/robotica:$PYTHONPATH && ros2 launch robotica_bimanual celda_real.launch.py config:=$HOME/repos/tfm-robotica-bimanual/robotica/celda/config_celda_real_casa.json host:=$(ip route show default | awk '{print $3}')
```

**Reset** y **Play**. En la app: **Valores por defecto**, modo **Real**, **3** cajas, **INICIAR TANDA** y **CAJA EN POSICIÓN** en cada una. La carpeta de fotos se puede cambiar en **Parámetros → Cámara**.

---

## 8. La app en modo Real (móvil o webcam)

1. **Parámetros → Valores por defecto**.
2. **Parámetros → Recogida**: Posición de la caja = **Cámara**, X = **700**, Y = **0**, zona ± = **150** (calibrada con la caja) o **50** (con el tablero).
3. **Tanda**: modo **Real** y número de **Cajas**.
4. **INICIAR TANDA**. Pon la caja **entera** delante de la cámara y pulsa **CAJA EN POSICIÓN**.

El PC mide la caja (la app dice **Midiendo la caja**), le busca sitio en la mesa y arranca el robot, que va a donde la cámara ve la caja. En el 3D no aparece la caja: es normal.

La mesa (pestaña **Mesa de depósito**), la junta entre cajas y el hueco para las mordazas salen de la app, no del PC: si cambias la mesa de sitio en la estación, cámbialo ahí.

---

## 9. Ver la app sin RobotStudio · [Windows]

```powershell
Start-Process msedge "file:///C:/Users/Viktor/Desktop/TFM_RAPID/WebApps/CajaPinza/index.html?demo"
```

---

## Parar

| Qué | Cómo |
|---|---|
| Puente, celda o `ros2 launch` | `Ctrl+C` en su ventana |
| Ventana de la cámara | `q` |
| La tanda | **ABORTAR** en la app; después, relanzar el PC y **Play** |
| T_ROB1 parado (`Programa detenido`) | **Reset** y **Play**; el PC, si sigue en marcha, espera |

---

## 10. Si algo falla

| Lo que sale | Qué hacer |
|---|---|
| `timed out` / `aun no llego al puente EGM` | El puente no está en marcha (apartado 1), o ha cambiado la IP (apartado 0) |
| `.\PuenteEgm.exe` no se reconoce | Estás en otra carpeta: usa el `cd` del apartado 1 |
| `El PC no ha dirigido la caja N`, o la app en gris | Mira el error en la ventana del PC; **Reset** y **Play**, y relanza el PC |
| App: `El PC no ha contestado a la caja N` | El PC tardó más de 185 s en decidir o estaba parado. Mira en su ventana el `'adelante' dado a los X s…` o el error; **Reset** y **Play** |
| PC: `RAPID (T_COM) aun no contesta` / `RAPID no contesta a 'caja'` | `T_ROB1` o `T_COM` están en `stopped` (dales **Reset** y **Play**) o hay otro PC en marcha (`ros2 launch` u otra ventana): ciérralo |
| PC: `RAPID respondio 'X' a 'Y'` con X de otra pregunta | Había otro PC conectado o un programa parado. Ya tira las respuestas atrasadas; si sale, cierra el otro PC y repite el apartado 5.5 |
| PC: `el EGM no ha arrancado en 30 s` | `T_ROB1` ya se había parado y `adelante` llegó tarde: **Reset** y **Play** |
| PC: `medida inestable` | Con `camara.medida.estricta: true`. Fotos del móvil muy lentas o caja que se mueve: quita `estricta` (por defecto usa la mediana) |
| App: `Fase 13` / `Fase 12` «no conoce» | La copia de la app en `HOME\WebApps\CajaPinza` del controlador es anterior a esas fases (`MIDIENDO` y `MESA_LLENA` en `logica.js`). Cópiale el `logica.js` actual y recarga la app (o reinicia el controlador) |
| `--url necesita su valor` / `expected one argument` | Ventana nueva: repite el apartado 5.2 |
| `no reconoce ... CLAVE` | La dirección del PC y la del móvil no son iguales, o la clave no es la de Render |
| `el móvil no está enviando fotos` | Página delante, cámara encendida, móvil en horizontal y pantalla encendida |
| `no veo ninguna caja entera` | Caja entera en la imagen, `color` correcto y `--alto` = alto de la **caja** |
| `la imagen mide AxB y la calibracion ... CxD` | Calibra otra vez con esa cámara |
| `fuera de la zona permitida` | Acerca la caja al centro o sube la zona en la app |
| Mide mal | La cámara no mira recto o se ha movido: calibra otra vez |
| `La dirección solicitada no es válida` (10049) | Ha cambiado la IP: apartado 0 |
| `comando desconocido: rapid_estado` | El puente es antiguo: recompílalo (abajo) |

### Recompilar el puente (solo si cambia su código) · [Windows]

```powershell
foreach ($f in "RapidPuente","Config","Program","ServidorControl") { Copy-Item "\\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica\puente_egm\PuenteEgm\$f.cs" "C:\Users\Viktor\source\repos\TFM_Windows\robotica\puente_egm\PuenteEgm\" }
```

```powershell
cd C:\Users\Viktor\source\repos\TFM_Windows\robotica\puente_egm\PuenteEgm
```

```powershell
dotnet build -c Release
```

---

## 11. Llenar la mesa hasta que no quepan más · [Windows] · sin probar en RobotStudio

El PC mide cada caja y la coloca en la mesa como un tetris. Cuando una no cabe, dice `llena`: la última se queda en la cinta y la tanda acaba con «Mesa llena: N cajas». Todo el detalle está en `reparto_y_llenado.md`.

1. Con el programa parado, pon el dato `modoTanda` de `MOD_CajaPinza` a **1** (0 = número fijo de cajas). La app aún no tiene ese interruptor: es el `PERS num modoTanda` del módulo, en el editor RAPID de RobotStudio.
2. `seguirLlenando`: por defecto cada tanda empieza con la mesa vacía. Con `TRUE` sigue con las cajas que ya había (las recuerda `celda\estado_mesa.json`; si la mesa ha cambiado de sitio o tamaño, empieza de cero).
3. Lanza todo como en 5.5 y la app como en 8. Da **CAJA EN POSICIÓN** con cada caja hasta que salga «Mesa llena».
4. La mesa y el reparto salen de datos del módulo que el PC lee en cada tanda: `mesaX0`, `mesaY0`, `mesaLargo`, `mesaAncho`, `mesaJunta`, `mesaHueco`, `mesaGiro`, `anchoDedo` y `radioBase` (la zona que rodea la base y que el robot rodea).
