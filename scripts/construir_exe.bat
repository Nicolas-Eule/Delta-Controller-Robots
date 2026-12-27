@echo off
REM Genera dist\DeltaControllerRobots\DeltaControllerRobots.exe (carpeta portable)
REM Uso: construir_exe.bat [nopause]
setlocal
cd /d "%~dp0\.."
if not exist .venv\Scripts\activate.bat (
  echo No existe .venv. Ejecute primero scripts\instalar_windows.bat
  exit /b 1
)
call .venv\Scripts\activate.bat
python -m pip install --quiet pyinstaller
pyinstaller --noconfirm --clean --windowed --name DeltaControllerRobots ^
  --icon assets\Delta_Icono.ico --version-file scripts\version_info.txt ^
  --paths . ^
  --add-data "config;config" --add-data "assets;assets" ^
  --add-data "tools\generar_base_conocimiento.py;tools" ^
  --add-data "LICENSE.md;." ^
  --collect-submodules app --collect-submodules delta_core ^
  --collect-submodules sklearn --collect-submodules pyqtgraph ^
  app\main.py
if errorlevel 1 (
  echo ERROR: PyInstaller fallo.
  if /i not "%~1"=="nopause" pause
  exit /b 1
)
echo Ejecutable en dist\DeltaControllerRobots\DeltaControllerRobots.exe
if /i not "%~1"=="nopause" pause
exit /b 0
