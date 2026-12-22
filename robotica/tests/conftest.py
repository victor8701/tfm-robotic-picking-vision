import os
import sys
from pathlib import Path

# Permite importar los paquetes de robotica/ (nucleo, vision, calibracion, egm, mock) desde los tests.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Las pruebas no abren ventanas en el escritorio de quien las lanza: en WSL con WSLg las de Tk (calibracion) y las de OpenCV (visor) salen en
# Windows y estorban a quien esta trabajando. Sin pantalla, las de Tk se saltan solas («no hay pantalla») y OpenCV pinta fuera de pantalla.
# Para verlas a proposito: TFM_VER_VENTANAS=1 python3 -m pytest ...
if os.environ.get("TFM_VER_VENTANAS") != "1":
    os.environ.pop("DISPLAY", None)
    os.environ.pop("WAYLAND_DISPLAY", None)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.setdefault("MPLBACKEND", "Agg")
