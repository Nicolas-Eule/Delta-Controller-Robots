@echo off
REM Crea un entorno virtual e instala las dependencias (Python 3.11+ en el PATH)
cd /d "%~dp0\.."
py -3 -m venv .venv || python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Instalacion lista. Ejecute scripts\ejecutar.bat
pause
