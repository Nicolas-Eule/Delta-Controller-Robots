@echo off
REM Delta Controller Robots - instala PyBullet (gemelo fisico con URDF) en el entorno .venv
REM PyBullet no trae rueda precompilada para Windows: pip lo compila (5-15 min).
REM Requisito: "Herramientas de compilacion de C++ para Visual Studio" (Build Tools)
REM   https://visualstudio.microsoft.com/es/visual-cpp-build-tools/  -> carga "Desarrollo para el escritorio con C++"
cd /d "%~dp0\.."
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python -m pip install --upgrade pip setuptools wheel
python -m pip install pybullet
if errorlevel 1 (
  echo.
  echo No se pudo compilar PyBullet. Instale las Build Tools de C++ y repita,
  echo o use Miniforge:  conda install -c conda-forge pybullet
  pause & exit /b 1
)
python -c "import pybullet; print('PyBullet listo')"
python tools\simular_pybullet.py --solo-urdf
pause
