@echo off
REM Genera HUELLA_AUTORIA.txt: fecha + SHA-256 de cada archivo fuente.
REM Guardelo (y envielo a su correo) como prueba fechada de autoria.
cd /d "%~dp0\.."
powershell -NoProfile -Command ^
  "$f='HUELLA_AUTORIA.txt'; ('Delta Controller Robots - huella de autoria  ' + (Get-Date -Format o)) | Out-File $f -Encoding utf8;" ^
  "Get-ChildItem -Recurse -File -Include *.py,*.toml,*.svg,*.iss,*.bat,*.md -Path app,delta_core,rpi,tools,config,assets,scripts,nodered,README.md |" ^
  "Where-Object { $_.FullName -notmatch '__pycache__' } | Get-FileHash -Algorithm SHA256 |" ^
  "ForEach-Object { $_.Hash + '  ' + (Resolve-Path -Relative $_.Path) } | Out-File $f -Append -Encoding utf8;" ^
  "(Get-FileHash $f -Algorithm SHA256).Hash | Out-File ($f + '.sha256') -Encoding ascii"
echo Listo: HUELLA_AUTORIA.txt y HUELLA_AUTORIA.txt.sha256
pause
