"""scripts/configurar_lab.ps1: deja las IP del laboratorio en copias (salida_lab) sin tocar los originales de la simulacion.

Las pruebas que ejecutan el script usan el PowerShell de Windows desde WSL (powershell.exe) y se omiten donde no hay. Las comprobaciones
estaticas (que el script se pueda leer en PowerShell 5.1, que los patrones que sustituye existan una sola vez) no dependen de Windows.
No se prueba la creacion de las reglas del cortafuegos: pide administrador.
"""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "configurar_lab.ps1"
MODULO = RAIZ / "rapid" / "MOD_CajaPinza.mod"
CONFIG_PUENTE = RAIZ / "puente_egm" / "config.celda.json"

hay_windows = pytest.mark.skipif(shutil.which("powershell.exe") is None or shutil.which("wslpath") is None,
                                 reason="necesita el PowerShell de Windows desde WSL")


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _win(ruta: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(ruta)], capture_output=True, text=True, check=True).stdout.strip()


def _ps(*args: str) -> tuple[int, str]:
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", _win(SCRIPT), *args],
                       capture_output=True, timeout=180)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", errors="replace")


def _generar(salida: Path, *args: str) -> tuple[int, str]:
    # la base, la del repositorio: la del escritorio puede no existir (o ser distinta) en otro PC
    return _ps(*args, "-SinCortafuegos", "-ConfigPuente", _win(CONFIG_PUENTE), "-Modulo", _win(MODULO), "-Salida", _win(salida))


# ---------------------------------------------------------------- estaticas
def test_el_script_es_ascii_porque_powershell_51_lee_como_ansi_lo_que_no_tiene_bom():
    SCRIPT.read_bytes().decode("ascii")


def test_los_patrones_que_sustituye_el_script_existen_una_sola_vez_en_los_originales():
    modulo = MODULO.read_text(encoding="utf-8")
    assert len(re.findall(r'PERS string ipPC := "[^"]*";', modulo)) == 1
    texto = CONFIG_PUENTE.read_text(encoding="utf-8")
    assert len(re.findall(r'"rapid"\s*:\s*\{\s*"ip"\s*:\s*"[^"]*"', texto)) == 1
    assert len(re.findall(r'"ip_control"\s*:\s*"[^"]*"', texto)) == 1
    assert len(re.findall(r'"ip_controlador"\s*:\s*(null|"[^"]*")', texto)) == 1


def test_los_valores_fijos_del_script_son_los_del_puente_y_de_rapid():
    texto = SCRIPT.read_text(encoding="ascii")
    (sesion,) = json.loads(CONFIG_PUENTE.read_text(encoding="utf-8"))["sesiones"]
    assert f"$PuertoRapid = {sesion['rapid']['puerto']}" in texto and f"$PuertoEgm = {sesion['puerto_egm']}" in texto
    modulo = MODULO.read_text(encoding="utf-8")
    nombre = re.search(r'CONST string nombreUdp := "([^"]+)";', modulo).group(1)
    assert f"$NombreUdp = '{nombre}'" in texto
    assert re.search(r"CONST num puertoPC := 5010;", modulo)


def test_salida_lab_no_se_sube_a_git():
    r = subprocess.run(["git", "check-ignore", "-q", "robotica/salida_lab/MOD_CajaPinza.mod"], cwd=RAIZ.parent)
    assert r.returncode == 0


# ---------------------------------------------------------------- ejecutando el script
@hay_windows
def test_sin_parametros_lista_los_adaptadores_y_no_escribe_nada():
    codigo, salida = _ps()
    assert codigo == 0 and "Adaptadores de este portatil con IPv4" in salida and "-Controlador" in salida


@hay_windows
def test_laboratorio_con_la_ip_explicita_cambia_solo_las_tres_ip(tmp_path):
    antes = (_sha(MODULO), _sha(CONFIG_PUENTE))
    codigo, salida = _generar(tmp_path, "-Ip", "192.168.125.2", "-Controlador", "192.168.125.1")
    assert codigo == 0, salida
    # 1. el modulo: solo cambia la linea de ipPC
    original = MODULO.read_text(encoding="utf-8").splitlines()
    nuevo = (tmp_path / "MOD_CajaPinza.mod").read_text(encoding="utf-8").splitlines()
    cambiadas = [(a, b) for a, b in zip(original, nuevo) if a != b]
    assert len(original) == len(nuevo) and cambiadas == [('    PERS string ipPC := "127.0.0.1";', '    PERS string ipPC := "192.168.125.2";')]
    # 2. la configuracion del puente: solo rapid.ip, ip_control (127.0.0.1: puente y PC corren en Windows) e ip_controlador
    base = json.loads(CONFIG_PUENTE.read_text(encoding="utf-8"))
    hecha = json.loads((tmp_path / "config.celda.json").read_text(encoding="utf-8"))
    base["sesiones"][0].update(ip_control="127.0.0.1", ip_controlador="192.168.125.1")
    base["sesiones"][0]["rapid"]["ip"] = "192.168.125.2"
    assert hecha == base and hecha["sesiones"][0]["semantica"] == "absoluta"
    # 3. el dispositivo UDP, con el formato del controlador (SIO.cfg, UDPUC_HOST) y fines de linea de Windows
    cfg = (tmp_path / "SIO_EGMsensor.cfg").read_bytes()
    assert cfg == (b'SIO:CFG_1.0:7:0::\r\n#\r\nUDPUC_HOST:\r\n\r\n'
                   b'      -Name "EGMsensor" -Type "UDPUC" -RemoteAddress "192.168.125.2"\\\r\n      -RemotePortNumber 6511\r\n')
    # lo que dice al final: que cargar y en que orden, y que hay que reiniciar
    assert salida.index("SIO_EGMsensor.cfg") < salida.index("T_ROB1") < salida.index("REINICIA EL CONTROLADOR") < salida.index("PuenteEgm.exe")
    # los originales no se tocan
    assert (_sha(MODULO), _sha(CONFIG_PUENTE)) == antes


@hay_windows
def test_local_vuelve_a_la_simulacion(tmp_path):
    codigo, salida = _generar(tmp_path, "-Local")
    assert codigo == 0, salida
    assert (tmp_path / "MOD_CajaPinza.mod").read_bytes() == MODULO.read_bytes()     # los originales ya son los de la simulacion
    sesion = json.loads((tmp_path / "config.celda.json").read_text(encoding="utf-8"))["sesiones"][0]
    assert (sesion["rapid"]["ip"], sesion["ip_control"], sesion["ip_controlador"]) == ("127.0.0.1", "127.0.0.1", None)
    assert b'-RemoteAddress "127.0.0.1"' in (tmp_path / "SIO_EGMsensor.cfg").read_bytes()


@hay_windows
def test_con_controlador_sin_adaptador_en_su_red_falla_y_dice_que_revisar(tmp_path):
    # 192.0.2.0/24 (TEST-NET-1, documentacion): ningun portatil tiene un adaptador ahi
    codigo, salida = _generar(tmp_path, "-Controlador", "192.0.2.1")
    assert codigo == 1
    assert "Ningun adaptador de este portatil esta en la misma red que el controlador (192.0.2.1)" in salida
    assert "cable" in salida and "IP fija" in salida and "169.254" in salida
    assert not list(tmp_path.iterdir())                                   # y no escribe nada


@hay_windows
@pytest.mark.parametrize("argumentos, texto", [
    (["-Casa", "-Local"], "no se pueden combinar"),
    (["-Local", "-Ip", "192.168.125.2"], "no lleva -Ip ni -Controlador"),
    (["-Ip", "192.168.125"], "no es una IPv4"),
    (["-Controlador", "controlador"], "no es una IPv4"),
])
def test_los_parametros_incoherentes_dan_error_claro(tmp_path, argumentos, texto):
    codigo, salida = _generar(tmp_path, *argumentos)
    assert codigo == 1 and texto in salida


@hay_windows
def test_la_carpeta_de_salida_no_puede_ser_la_de_los_originales(tmp_path):
    copia = tmp_path / "originales"
    copia.mkdir()
    shutil.copy(MODULO, copia / "MOD_CajaPinza.mod")
    shutil.copy(CONFIG_PUENTE, copia / "config.celda.json")
    antes = _sha(copia / "MOD_CajaPinza.mod")
    codigo, salida = _ps("-Ip", "192.168.125.2", "-SinCortafuegos", "-ConfigPuente", _win(copia / "config.celda.json"),
                         "-Modulo", _win(copia / "MOD_CajaPinza.mod"), "-Salida", _win(copia))
    assert codigo == 1 and "no puede ser la de los originales" in salida
    assert _sha(copia / "MOD_CajaPinza.mod") == antes
