<#
.SYNOPSIS
Deja listas las direcciones IP de la celda con UNA sola entrada: la IP del portatil vista desde el robot.

.DESCRIPTION
La IP del portatil, vista desde el robot, va en tres sitios que en la simulacion apuntan a 127.0.0.1:
  1. ipPC en MOD_CajaPinza.mod (a donde se conecta T_COM, puerto 5010).
  2. La configuracion del puente EGM: rapid.ip (donde escucha a T_COM), ip_control e ip_controlador.
  3. El dispositivo UDP EGMsensor del controlador (direccion remota = el portatil, puerto remoto 6511).

El script escribe copias con esos valores en la carpeta salida_lab (junto a robotica; esta en .gitignore). Nunca toca los
originales de la simulacion. No carga nada en el robot: al final dice que cargar y en que orden.

Las reglas del cortafuegos (entrada TCP 5010 y UDP 6511, solo desde la IP del controlador) hace falta crearlas como
administrador; si no lo eres, el script lo dice y sigue con lo demas.

.PARAMETER Controlador
IP del controlador (por ejemplo 192.168.125.1). Busca el adaptador del portatil cuya subred la contiene y usa su IPv4.

.PARAMETER Ip
IP del portatil, explicita (en lugar de buscarla con -Controlador).

.PARAMETER Casa
Ensayo en casa: usa la IP real del portatil (Wi-Fi o Ethernet) en lugar de 127.0.0.1, para probar con el controlador
virtual de RobotStudio que T_COM y el EGM conectan por red.

.PARAMETER Local
Vuelve a la configuracion de simulacion: todo en 127.0.0.1 y sin filtro de IP del controlador.

.PARAMETER Quitar
Borra las reglas del cortafuegos que crea este script (pide administrador) y termina.

.PARAMETER SinCortafuegos
No crea ni mira las reglas del cortafuegos (para probar el resto sin ser administrador).

.PARAMETER ConfigPuente
Configuracion del puente de la que partir. Por defecto, la que usa el puente en Windows (TFM_RAPID\config.celda.json del
escritorio) y, si no existe, la del repositorio (puente_egm\config.celda.json).

.PARAMETER Modulo
MOD_CajaPinza.mod del que partir. Por defecto, el del repositorio (rapid\MOD_CajaPinza.mod).

.PARAMETER Salida
Carpeta de salida. Por defecto, robotica\salida_lab.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\configurar_lab.ps1
Sin parametros: lista los adaptadores del portatil con su IPv4.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\configurar_lab.ps1 -Controlador 192.168.125.1
Laboratorio: busca el adaptador que esta en la red del controlador y deja todo listo con su IP.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\configurar_lab.ps1 -Casa
Ensayo en casa con el controlador virtual por red.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\configurar_lab.ps1 -Local
Vuelve a la configuracion de simulacion.
#>
[CmdletBinding()]
param(
    [string]$Controlador,
    [string]$Ip,
    [switch]$Casa,
    [switch]$Local,
    [switch]$Quitar,
    [switch]$SinCortafuegos,
    [string]$ConfigPuente,
    [string]$Modulo,
    [string]$Salida
)

$ErrorActionPreference = 'Stop'

$PuertoRapid = 5010
$PuertoEgm = 6511
$NombreUdp = 'EGMsensor'
$ReglaTcp = 'CajaPinza lab - RAPID (T_COM) al PC, TCP 5010'
$ReglaUdp = 'CajaPinza lab - EGM al PC, UDP 6511'
$Raiz = Split-Path -Parent $PSScriptRoot            # robotica\

# ---------------------------------------------------------------- utilidades
function Escribe([string]$estado, [string]$texto) {
    $color = 'Gray'
    if ($estado -eq 'OK') { $color = 'Green' } elseif ($estado -eq 'AVISO') { $color = 'Yellow' } elseif ($estado -eq 'FALLO') { $color = 'Red' }
    Write-Host ('[{0}] {1}' -f $estado.PadRight(5), $texto) -ForegroundColor $color
}

function Test-Ipv4([string]$texto) {
    if ($texto -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { return $false }
    foreach ($parte in $texto.Split('.')) { if ([int]$parte -gt 255) { return $false } }
    return $true
}

function Test-MismaSubred([string]$a, [string]$b, [int]$prefijo) {
    $x = [System.Net.IPAddress]::Parse($a).GetAddressBytes()
    $y = [System.Net.IPAddress]::Parse($b).GetAddressBytes()
    for ($i = 0; $i -lt 4; $i++) {
        $bits = [Math]::Min(8, [Math]::Max(0, $prefijo - 8 * $i))
        $mascara = (255 -shl (8 - $bits)) -band 255
        if (($x[$i] -band $mascara) -ne ($y[$i] -band $mascara)) { return $false }
    }
    return $true
}

function Test-Administrador {
    $actual = [Security.Principal.WindowsIdentity]::GetCurrent()
    return (New-Object Security.Principal.WindowsPrincipal $actual).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-Ipv4Locales {
    # Las IPv4 de este portatil (sin 127.x), con su adaptador. 169.254.x.x es "sin IP asignada" (APIPA).
    $lista = @()
    foreach ($a in @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue)) {
        if ($a.IPAddress -like '127.*') { continue }
        $estado = '?'
        try { $estado = [string](Get-NetAdapter -InterfaceIndex $a.InterfaceIndex -ErrorAction Stop).Status } catch { }
        $lista += [pscustomobject]@{
            Alias = [string]$a.InterfaceAlias; Ip = [string]$a.IPAddress; Prefijo = [int]$a.PrefixLength; Estado = $estado
            Valida = (($a.AddressState -eq 'Preferred') -and ($a.IPAddress -notlike '169.254.*')); Indice = $a.InterfaceIndex
        }
    }
    return $lista
}

function Show-Adaptadores($lista) {
    foreach ($a in @($lista)) {
        $nota = ''
        if ($a.Ip -like '169.254.*') { $nota = '  (sin IP asignada)' } elseif (-not $a.Valida) { $nota = '  (no esta lista)' }
        Write-Host ('  {0,-34} {1,-16} /{2,-3} {3}{4}' -f $a.Alias, $a.Ip, $a.Prefijo, $a.Estado, $nota)
    }
}

function Select-Adaptador($candidatos, [string]$titulo) {
    $candidatos = @($candidatos)
    if ($candidatos.Count -eq 1) { return $candidatos[0] }
    Write-Host $titulo
    for ($i = 0; $i -lt $candidatos.Count; $i++) {
        Write-Host ('  {0}) {1}/{2}  ({3})' -f ($i + 1), $candidatos[$i].Ip, $candidatos[$i].Prefijo, $candidatos[$i].Alias)
    }
    $interactivo = $true
    try { if ([Console]::IsInputRedirected) { $interactivo = $false } } catch { }
    if (-not $interactivo) { throw 'Hay varias opciones y no puedo preguntar (entrada redirigida): repite el comando con -Ip <IP del portatil>.' }
    $n = Read-Host ('Numero (1-{0})' -f $candidatos.Count)
    if ($n -notmatch '^\d+$' -or [int]$n -lt 1 -or [int]$n -gt $candidatos.Count) { throw "Opcion no valida: '$n'." }
    return $candidatos[[int]$n - 1]
}

function Set-UnaVez([string]$texto, [string]$patron, [string]$reemplazo, [string]$que, [string]$fichero) {
    # Sustituye lo que encaja con el patron, que tiene que aparecer exactamente una vez (si no, el fichero no es el que se esperaba).
    $n = [regex]::Matches($texto, $patron).Count
    if ($n -ne 1) { throw "No encuentro $que exactamente una vez en $fichero (la encuentro $n veces): ha cambiado el fichero y hay que revisar este script." }
    return [regex]::Replace($texto, $patron, $reemplazo)
}

function Write-TextoUtf8([string]$ruta, [string]$texto) {
    [System.IO.File]::WriteAllText($ruta, $texto, (New-Object System.Text.UTF8Encoding $false))
}

function Remove-Reglas {
    $quitadas = 0
    foreach ($nombre in @($ReglaTcp, $ReglaUdp)) {
        $reglas = @(Get-NetFirewallRule -DisplayName $nombre -ErrorAction SilentlyContinue)
        if ($reglas.Count -gt 0) { $reglas | Remove-NetFirewallRule; $quitadas += $reglas.Count }
    }
    return $quitadas
}

# ---------------------------------------------------------------- programa
function Principal {
    if ($Casa -and $Local) { throw '-Casa y -Local no se pueden combinar.' }
    if ($Local -and ($Ip -or $Controlador)) { throw '-Local deja todo en 127.0.0.1: no lleva -Ip ni -Controlador.' }
    if ($Controlador -and -not (Test-Ipv4 $Controlador)) { throw "-Controlador '$Controlador' no es una IPv4 (por ejemplo 192.168.125.1)." }
    if ($Ip -and -not (Test-Ipv4 $Ip)) { throw "-Ip '$Ip' no es una IPv4 (por ejemplo 192.168.125.2)." }

    # -Quitar: solo borra las reglas
    if ($Quitar) {
        if (-not (Test-Administrador)) {
            Escribe 'FALLO' 'Para borrar las reglas del cortafuegos hace falta PowerShell como administrador (clic derecho > Ejecutar como administrador).'
            return 1
        }
        $n = Remove-Reglas
        if ($n -gt 0) { Escribe 'OK' "Borradas $n reglas del cortafuegos de este script." } else { Escribe 'OK' 'No habia reglas de este script que borrar.' }
        return 0
    }

    $locales = @(Get-Ipv4Locales)

    # sin parametros: lista los adaptadores
    if (-not ($Controlador -or $Ip -or $Casa -or $Local)) {
        Write-Host 'Adaptadores de este portatil con IPv4 (adaptador, IP, mascara, estado):'
        Show-Adaptadores $locales
        Write-Host ''
        Write-Host 'Uso:'
        Write-Host '  .\configurar_lab.ps1 -Controlador 192.168.125.1   laboratorio: busca el adaptador que esta en la red del controlador'
        Write-Host '  .\configurar_lab.ps1 -Ip 192.168.125.2 [-Controlador 192.168.125.1]   con la IP del portatil explicita'
        Write-Host '  .\configurar_lab.ps1 -Casa                        ensayo en casa con el controlador virtual por red'
        Write-Host '  .\configurar_lab.ps1 -Local                       vuelve a la simulacion (todo en 127.0.0.1)'
        Write-Host '  .\configurar_lab.ps1 -Quitar                      borra las reglas del cortafuegos (administrador)'
        Write-Host 'Si no te deja ejecutar scripts: powershell -ExecutionPolicy Bypass -File .\configurar_lab.ps1 <opciones>'
        return 0
    }

    # ---- la IP del portatil
    $modo = ''
    $adaptador = $null
    if ($Local) {
        $ipPc = '127.0.0.1'
        $modo = 'SIMULACION (todo en 127.0.0.1)'
    } elseif ($Ip) {
        $ipPc = $Ip
        $modo = if ($Casa) { 'CASA (controlador virtual por red)' } else { 'LABORATORIO' }
        $adaptador = @($locales | Where-Object { $_.Ip -eq $Ip }) | Select-Object -First 1
        if ($null -eq $adaptador) { Escribe 'AVISO' "La IP $Ip no esta en ningun adaptador de este portatil. Si es la que tendra en el laboratorio, vale; si no, pon esa IP al adaptador." }
    } elseif ($Casa) {
        $modo = 'CASA (controlador virtual por red)'
        $conPuerta = @()
        foreach ($c in @(Get-NetIPConfiguration -ErrorAction SilentlyContinue)) {
            if ($null -ne $c.IPv4DefaultGateway) {
                foreach ($d in @($locales | Where-Object { $_.Indice -eq $c.InterfaceIndex -and $_.Valida })) { $conPuerta += $d }
            }
        }
        if ($conPuerta.Count -eq 0) { throw 'No encuentro un adaptador con red (puerta de enlace) para usar en casa. Mira la lista con .\configurar_lab.ps1 y usa -Casa -Ip <IP>.' }
        $adaptador = Select-Adaptador $conPuerta 'Hay varios adaptadores con red. Cual usas?'
        $ipPc = $adaptador.Ip
    } else {
        $modo = 'LABORATORIO'
        $enRed = @($locales | Where-Object { $_.Valida -and (Test-MismaSubred $_.Ip $Controlador $_.Prefijo) })
        if ($enRed.Count -eq 0) {
            Escribe 'FALLO' "Ningun adaptador de este portatil esta en la misma red que el controlador ($Controlador)."
            Write-Host 'Revisa:'
            Write-Host '  1. El cable entre el portatil y el controlador (puerto de servicio) y que el adaptador figure como conectado.'
            Write-Host '  2. Que el adaptador tenga IP fija en esa red (por ejemplo 192.168.125.2 con mascara 255.255.255.0), o que el DHCP del controlador le haya dado una.'
            Write-Host '  3. Que su IP no sea 169.254.x.x (significa que no se le ha asignado ninguna).'
            Write-Host 'Adaptadores de este portatil:'
            Show-Adaptadores $locales
            return 1
        }
        $adaptador = Select-Adaptador $enRed "Hay varios adaptadores en la red de $Controlador. Cual es el que va al robot?"
        $ipPc = $adaptador.Ip
    }
    if ($Controlador -and $Ip -and $null -ne $adaptador -and -not (Test-MismaSubred $Ip $Controlador $adaptador.Prefijo)) {
        Escribe 'AVISO' "El controlador ($Controlador) no esta en la subred de $Ip/$($adaptador.Prefijo): el robot no veria al portatil."
    }
    $ipControlador = $null
    if ($Controlador -and -not $Local) { $ipControlador = $Controlador }

    # ---- originales (no se tocan) y salida
    if ($Modulo) { $rutaModulo = $Modulo } else { $rutaModulo = Join-Path $Raiz 'rapid\MOD_CajaPinza.mod' }
    $escritorio = Join-Path ([Environment]::GetFolderPath('Desktop')) 'TFM_RAPID\config.celda.json'
    if ($ConfigPuente) { $rutaConfig = $ConfigPuente }
    elseif (Test-Path -LiteralPath $escritorio) { $rutaConfig = $escritorio }
    else { $rutaConfig = Join-Path $Raiz 'puente_egm\config.celda.json' }
    foreach ($f in @($rutaModulo, $rutaConfig)) { if (-not (Test-Path -LiteralPath $f)) { throw "No encuentro $f" } }
    if ($Salida) { $dirSalida = $Salida } else { $dirSalida = Join-Path $Raiz 'salida_lab' }
    New-Item -ItemType Directory -Force -Path $dirSalida | Out-Null
    $dirSalida = (Resolve-Path -LiteralPath $dirSalida).ProviderPath
    $salModulo = Join-Path $dirSalida 'MOD_CajaPinza.mod'
    $salConfig = Join-Path $dirSalida 'config.celda.json'
    $salCfg = Join-Path $dirSalida ('SIO_{0}.cfg' -f $NombreUdp)
    foreach ($par in @(@($rutaModulo, $salModulo), @($rutaConfig, $salConfig))) {
        if ((Test-Path -LiteralPath $par[1]) -and ((Resolve-Path -LiteralPath $par[0]).ProviderPath -eq (Resolve-Path -LiteralPath $par[1]).ProviderPath)) {
            throw "La carpeta de salida no puede ser la de los originales ($($par[0]))."
        }
    }

    Write-Host ''
    Write-Host ('=== {0} ===' -f $modo) -ForegroundColor Cyan
    Write-Host ('IP del portatil vista desde el robot: {0}' -f $ipPc)
    if ($null -ne $adaptador) { Write-Host ('  adaptador: {0} ({1}/{2})' -f $adaptador.Alias, $adaptador.Ip, $adaptador.Prefijo) }
    if ($ipControlador) { Write-Host ('IP del controlador: {0}' -f $ipControlador) }
    Write-Host ('Parto de: {0}' -f $rutaModulo)
    Write-Host ('          {0}' -f $rutaConfig)
    Write-Host ''

    # 1. MOD_CajaPinza.mod con ipPC
    $texto = [System.IO.File]::ReadAllText($rutaModulo)
    $texto = Set-UnaVez $texto '(PERS string ipPC := )"[^"]*"(;)' ('${1}"' + $ipPc + '"${2}') 'la declaracion PERS string ipPC' $rutaModulo
    [System.IO.File]::WriteAllText($salModulo, $texto, (New-Object System.Text.UTF8Encoding $false))

    # 2. configuracion del puente: rapid.ip, ip_control, ip_controlador
    $json = [System.IO.File]::ReadAllText($rutaConfig)
    $json = Set-UnaVez $json '("rapid"\s*:\s*\{\s*"ip"\s*:\s*)"[^"]*"' ('${1}"' + $ipPc + '"') 'rapid.ip' $rutaConfig
    $json = Set-UnaVez $json '("ip_control"\s*:\s*)"[^"]*"' '${1}"127.0.0.1"' 'ip_control' $rutaConfig
    if ($ipControlador) { $valor = '"' + $ipControlador + '"' } else { $valor = 'null' }
    $json = Set-UnaVez $json '("ip_controlador"\s*:\s*)(null|"[^"]*")' ('${1}' + $valor) 'ip_controlador' $rutaConfig
    $sesion = (ConvertFrom-Json $json).sesiones[0]                      # que sigue siendo un JSON valido y dice lo que debe
    if ($sesion.rapid.ip -ne $ipPc -or $sesion.ip_control -ne '127.0.0.1' -or $sesion.puerto_egm -ne $PuertoEgm -or $sesion.rapid.puerto -ne $PuertoRapid) {
        throw "La configuracion del puente generada no tiene lo esperado (rapid.ip=$($sesion.rapid.ip), ip_control=$($sesion.ip_control), puerto_egm=$($sesion.puerto_egm), rapid.puerto=$($sesion.rapid.puerto))."
    }
    if ($sesion.semantica -ne 'absoluta') { Escribe 'AVISO' "La semantica del puente es '$($sesion.semantica)': tiene que ser 'absoluta' (con 'desplazamiento' el robot va al origen de la base)." }
    Write-TextoUtf8 $salConfig $json

    # 3. dispositivo UDP del controlador (SIO.cfg, seccion UDPUC_HOST), con el formato de las copias de seguridad del controlador
    $lineas = @('SIO:CFG_1.0:7:0::', '#', 'UDPUC_HOST:', '',
                ('      -Name "{0}" -Type "UDPUC" -RemoteAddress "{1}"\' -f $NombreUdp, $ipPc),
                ('      -RemotePortNumber {0}' -f $PuertoEgm), '')
    [System.IO.File]::WriteAllText($salCfg, ($lineas -join "`r`n"), (New-Object System.Text.UTF8Encoding $false))

    # 4. config_celda_lab.json: el PC y el puente corren en Windows
    $lab = Join-Path $Raiz 'celda\config_celda_lab.json'
    if (Test-Path -LiteralPath $lab) {
        $celda = ConvertFrom-Json ([System.IO.File]::ReadAllText($lab))
        if ($celda.puente.host -eq '127.0.0.1') { Escribe 'OK' 'config_celda_lab.json: puente.host = 127.0.0.1 (el PC y el puente corren en Windows).' }
        else { Escribe 'AVISO' "config_celda_lab.json: puente.host = $($celda.puente.host); tiene que ser 127.0.0.1 porque el puente y celda.ciclo corren en el mismo Windows." }
        if ($celda.socket_rapid.via -ne 'puente') { Escribe 'AVISO' "config_celda_lab.json: socket_rapid.via = $($celda.socket_rapid.via); tiene que ser 'puente' (T_COM se conecta al puente)." }
    } else {
        Escribe 'AVISO' "No encuentro $lab para comprobar puente.host."
    }

    Write-Host ''
    Write-Host ('Escrito en {0}:' -f $dirSalida) -ForegroundColor Cyan
    Write-Host ('  MOD_CajaPinza.mod      ipPC = "{0}"' -f $ipPc)
    Write-Host ('  config.celda.json      rapid.ip = {0}, ip_control = 127.0.0.1, ip_controlador = {1}' -f $ipPc, $(if ($ipControlador) { $ipControlador } else { 'null (sin filtro)' }))
    Write-Host ('  {0,-22} dispositivo UDP {1} -> {2}:{3}' -f (Split-Path -Leaf $salCfg), $NombreUdp, $ipPc, $PuertoEgm)
    Write-Host ''

    # ---- cortafuegos
    $remota = $ipControlador
    if ($Local -or ($Casa -and -not $ipControlador)) { $remota = $null }
    if ($SinCortafuegos) {
        Escribe 'INFO' 'Cortafuegos: no lo toco (-SinCortafuegos).'
    } elseif ($Local) {
        if (Test-Administrador) { $n = Remove-Reglas; if ($n -gt 0) { Escribe 'OK' "Cortafuegos: borradas $n reglas del laboratorio." } }
        else { Escribe 'INFO' 'Cortafuegos: si quedaron reglas del laboratorio, borralas con -Quitar (como administrador).' }
    } elseif (-not $remota) {
        Escribe 'INFO' 'Cortafuegos: sin -Controlador no se desde que IP permitir la entrada, asi que no creo reglas. Si el puente no recibe nada, repite con -Controlador <IP>.'
    } elseif (-not (Test-Administrador)) {
        Escribe 'AVISO' 'Cortafuegos: no soy administrador y no puedo crear las reglas (TCP 5010 y UDP 6511 desde el controlador). Abre PowerShell como administrador y repite el mismo comando.'
    } else {
        [void](Remove-Reglas)
        New-NetFirewallRule -DisplayName $ReglaTcp -Direction Inbound -Protocol TCP -LocalPort $PuertoRapid -RemoteAddress $remota -Action Allow -Profile Any | Out-Null
        New-NetFirewallRule -DisplayName $ReglaUdp -Direction Inbound -Protocol UDP -LocalPort $PuertoEgm -RemoteAddress $remota -Action Allow -Profile Any | Out-Null
        Escribe 'OK' "Cortafuegos: reglas de entrada creadas (TCP $PuertoRapid y UDP $PuertoEgm, solo desde $remota)."
    }

    # ---- comprobaciones
    Write-Host ''
    Write-Host 'Comprobaciones:' -ForegroundColor Cyan
    if ($Controlador -and -not $Local) {
        if (Test-Connection -ComputerName $Controlador -Count 2 -Quiet -ErrorAction SilentlyContinue) { Escribe 'OK' "Ping al controlador ($Controlador): responde." }
        else { Escribe 'AVISO' "Ping al controlador ($Controlador): no responde (cable, IP del adaptador o el controlador apagado; algunos controladores no contestan al ping)." }
    }
    $tcp = @(Get-NetTCPConnection -LocalPort $PuertoRapid -State Listen -ErrorAction SilentlyContinue)
    if ($tcp.Count -eq 0) { Escribe 'OK' "Puerto TCP $PuertoRapid libre." }
    else { Escribe 'AVISO' "Puerto TCP $PuertoRapid ocupado por $((Get-Process -Id $tcp[0].OwningProcess -ErrorAction SilentlyContinue).ProcessName) (PID $($tcp[0].OwningProcess)): si es el puente de antes, cierralo antes de arrancar el nuevo." }
    $udp = @(Get-NetUDPEndpoint -LocalPort $PuertoEgm -ErrorAction SilentlyContinue)
    if ($udp.Count -eq 0) { Escribe 'OK' "Puerto UDP $PuertoEgm libre." }
    else { Escribe 'AVISO' "Puerto UDP $PuertoEgm ocupado por $((Get-Process -Id $udp[0].OwningProcess -ErrorAction SilentlyContinue).ProcessName) (PID $($udp[0].OwningProcess)): si es el puente de antes, cierralo antes de arrancar el nuevo." }
    if (-not $SinCortafuegos) {
        foreach ($nombre in @($ReglaTcp, $ReglaUdp)) {
            $r = @(Get-NetFirewallRule -DisplayName $nombre -ErrorAction SilentlyContinue)
            if ($r.Count -gt 0) {
                $desde = (($r[0] | Get-NetFirewallAddressFilter).RemoteAddress) -join ', '
                Escribe 'OK' "Regla '$nombre' ($($r[0].Enabled)), desde $desde."
            } else {
                Escribe 'INFO' "Regla '$nombre': no existe."
            }
        }
    }

    # ---- que cargar y en que orden
    Write-Host ''
    Write-Host 'Que cargar en el robot, en este orden (este script no carga nada):' -ForegroundColor Cyan
    Write-Host ('  1. Configuracion del dispositivo UDP: RobotStudio > Controlador > Configuracion > Comunicacion > clic derecho > Cargar parametros > {0}' -f $salCfg)
    Write-Host '     (elige reemplazar los duplicados). O teclea los valores: Comunicacion > UDP Unicast Device > EGMsensor:'
    Write-Host ('       Remote Address = {0}   Remote Port Number = {1}' -f $ipPc, $PuertoEgm)
    Write-Host ('  2. Modulo RAPID: carga {0} en T_ROB1 y en T_COM (el de antes, con ipPC = 127.0.0.1, no vale).' -f $salModulo)
    Write-Host '  3. REINICIA EL CONTROLADOR (reinicio en caliente): la configuracion de comunicacion solo se aplica al reiniciar.'
    Write-Host '  4. Arranca el puente en este portatil con la configuracion nueva:'
    Write-Host ('       .\PuenteEgm.exe "{0}"' -f $salConfig)
    Write-Host '  5. Arranca el PC: python -m celda.ciclo celda\config_celda_lab.json'
    Write-Host '  6. En el robot: Reset del programa y Play (T_ROB1 y T_COM), y abre la app.'
    if (-not $Local) {
        Write-Host '  Nota: si el portatil va al puerto WAN del controlador y no al de servicio, puede hacer falta permitir RapidSockets y UDPUC en el'
        Write-Host '  cortafuegos del propio controlador (FIREWALL_MANAGEMENT en su configuracion): preguntalo en el laboratorio.'
    }
    return 0
}

try {
    $resultado = @(Principal)
    exit ([int]$resultado[-1])          # lo ultimo que devuelve Principal es el codigo de salida
} catch {
    Escribe 'FALLO' $_.Exception.Message
    exit 1
}
