@echo off
REM ==============================================================
REM  Delta Controller Robots: crea el instalador en un solo paso
REM    1) PyInstaller  -> dist\DeltaControllerRobots\DeltaControllerRobots.exe
REM    2) Inno Setup   -> instalador\DeltaControllerRobots_Setup_5.0.0.exe
REM  Requisitos: scripts\instalar_windows.bat ya ejecutado (.venv)
REM              e Inno Setup 6 o 7 instalado.
REM ==============================================================
setlocal
cd /d "%~dp0\.."

echo [1/2] Construyendo el ejecutable con PyInstaller...
call scripts\construir_exe.bat nopause
if errorlevel 1 goto :error
if not exist "dist\DeltaControllerRobots\DeltaControllerRobots.exe" (
  echo No se encontro dist\DeltaControllerRobots\DeltaControllerRobots.exe
  goto :error
)

echo [2/2] Compilando el instalador con Inno Setup...
set "ISCC="
for %%D in ("%ProgramFiles(x86)%\Inno Setup 7" "%ProgramFiles%\Inno Setup 7" "%LocalAppData%\Programs\Inno Setup 7" ^
            "%ProgramFiles(x86)%\Inno Setup 6" "%ProgramFiles%\Inno Setup 6" "%LocalAppData%\Programs\Inno Setup 6") do (
  if not defined ISCC if exist "%%~D\ISCC.exe" set "ISCC=%%~D\ISCC.exe"
)
if not defined ISCC (
  where iscc >nul 2>nul && set "ISCC=iscc"
)
if not defined ISCC (
  echo No se encontro ISCC.exe. Instale Inno Setup o agreguelo al PATH.
  goto :error
)
echo Usando: %ISCC%
"%ISCC%" "scripts\DeltaControllerRobots.iss"
if errorlevel 1 goto :error

echo.
echo LISTO. Instalador en: %CD%\instalador\
explorer "%CD%\instalador"
pause
exit /b 0

:error
echo.
echo *** Hubo un error. Revise los mensajes de arriba. ***
pause
exit /b 1
