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
| Ver la app sin RobotStudio | **9** |
| He reiniciado el PC y el puente falla | **0** |
| Algo falla | **10** |

**Dónde se escribe cada comando:** **[Windows]** = PowerShell. **[Linux]** = terminal de Ubuntu (WSL2).

**Orden siempre:** puente → PC → RobotStudio (Reset y Play) → app.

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

## 1. Puente EGM (siempre) · [Windows]

En una PowerShell **solo para él**. No la cierres.

```powershell
cd C:\Users\Viktor\source\repos\TFM_Windows\robotica\puente_egm\PuenteEgm\bin\Release\net8.0
```

```powershell
.\PuenteEgm.exe "C:\Users\Viktor\Desktop\TFM_RAPID\config.celda.json"
```

**Debe decir:** `semantica=absoluta`, `control TCP <la IP>:7001` (hoy `172.25.240.1`), `socket de RAPID TCP 127.0.0.1:5010` y `Puente en marcha`.

---

## 2. RobotStudio y la app (siempre)

1. Abre el proyecto **TFM_3** (estación `Proyecto_1mayo`).
2. Lanza el PC (apartado 3, 4, 5, 6 o 7).
3. Espera unos 10 segundos. En RobotStudio: **Reset** y **Play** (una sola vez).
4. Abre la app: pestaña **Controlador → FlexPendant** → menú de aplicaciones → **Celda de cajas**.

- Si la app no aparece: **Controlador → Reiniciar → Reinicio normal**.
- Solo si ha cambiado el módulo: carga `Desktop\TFM_RAPID\RAPID\MOD_CajaPinza.mod` en **`T_ROB1` y `T_COM`** (los ajustes vuelven a los de fábrica).

---

## 3. Simulación (lo normal) · [Windows]

En **otra** PowerShell:

```powershell
cd \\wsl.localhost\Ubuntu-22.04\home\ubuntu22\repos\tfm-robotica-bimanual\robotica
```

```powershell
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

### 5.3 Calibrar (solo si has movido el móvil)

Caja **cerrada** en el centro de la imagen, sobre una superficie plana de otro color. Cambia los números por los tuyos (mm):

| Opción | Qué es |
|---|---|
| `--altura 800` | del móvil a la superficie donde se apoya la caja |
| `--alto 120` | alto de la caja |
| `--caja-real 310x210` | largo x ancho de la tapa |
| `--color negro` | color de la caja (si es marrón, quítalo) |

```powershell
& $py -m vision.ver_camara --url $camara --altura 800 --alto 120 --caja-real 310x210 --color negro --guardar-calibracion celda\camara_webcam.json --z 220 --centro 700,0
```

**Debe decir:** `Calibrada con tu caja`. Cierra la ventana con `q`.

### 5.4 Comprobar

```powershell
& $py -m vision.ver_camara --url $camara --calibracion celda\camara_webcam.json --z 220 --alto 120 --color negro
```

Gira y mueve la caja: debe seguir marcando casi **310 x 210**. Cierra con `q`.

### 5.5 Lanzar la celda

Antes, en `celda\config_celda_real_movil.json` pon `alto_mm` (alto de tu caja) y `color` (`negro` o `marron`). Con el puente en marcha:

```powershell
& $py -m celda.ciclo celda\config_celda_real_movil.json --url $camara
```

Sigue con **Reset**, **Play** y el apartado **8**.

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
& $py -m vision.ver_camara --listar --ver
```

Calibrar con tu caja (webcam **mirando recto hacia abajo**; mismos números que en 5.3). Cierra con `q`:

```powershell
& $py -m vision.ver_camara --indice 1 --tam 1280x720 --altura 700 --alto 120 --caja-real 310x210 --color negro --guardar-calibracion celda\camara_webcam.json --z 220 --centro 700,0
```

O calibrar con el tablero impreso (más preciso):

```powershell
& $py -m calibracion.app_camara --indice 1 --tam 1280x720 --salida celda\camara_webcam.json
```

Lanzar la celda (antes, en `celda\config_celda_real_webcam.json`: `alto_mm` y, si la caja es negra, añade `"color": "negro",` dentro de `camara`):

```powershell
& $py -m celda.ciclo celda\config_celda_real_webcam.json --indice 1
```

> El móvil y la webcam guardan la calibración en el **mismo fichero** (`camara_webcam.json`): al cambiar de uno a otro, **calibra otra vez**.

Sigue con **Reset**, **Play** y el apartado **8**.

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

El robot de RobotStudio va a donde la cámara ve la caja. En el 3D no aparece la caja: es normal.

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

---

## 10. Si algo falla

| Lo que sale | Qué hacer |
|---|---|
| `timed out` / `aun no llego al puente EGM` | El puente no está en marcha (apartado 1), o ha cambiado la IP (apartado 0) |
| `.\PuenteEgm.exe` no se reconoce | Estás en otra carpeta: usa el `cd` del apartado 1 |
| `El PC no ha dirigido la caja N`, o la app en gris | Mira el error en la ventana del PC; **Reset** y **Play**, y relanza el PC |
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
