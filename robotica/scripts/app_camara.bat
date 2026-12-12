@echo off
rem Abre la ventana de calibracion de la camara (doble clic). Recuerda la camara, la resolucion y lo de la ultima vez.
rem Opciones, solo si hacen falta:  scripts\app_camara.bat --indice 1 --tam 1280x720
setlocal
title Calibracion de la camara
rem pushd (y no cd) porque tambien vale si la carpeta esta en una ruta de red o de WSL (\\wsl.localhost\...)
pushd "%~dp0.."

set "PY="
call :elegir py -3
if not defined PY call :elegir python
if not defined PY call :elegir "C:\Program Files\Python311\python.exe"
if not defined PY goto :sinpython

%PY% -m calibracion.app_camara %*
if errorlevel 1 (
    echo.
    echo La ventana se ha cerrado con un error: arriba esta el motivo.
    pause
)
popd
endlocal
exit /b 0

:elegir
rem Vale el primer Python que tenga lo que hace falta (opencv, numpy y tkinter)
%* -c "import cv2, numpy, tkinter" >nul 2>nul
if not errorlevel 1 set "PY=%*"
goto :eof

:sinpython
echo No encuentro un Python con opencv-python y numpy.
echo Instala Python 3 desde python.org y despues, en una terminal:  py -3 -m pip install opencv-python numpy
pause
popd
endlocal
exit /b 1
