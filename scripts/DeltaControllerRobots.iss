; ================================================================
;  Delta Controller Robots – Script de Inno Setup (probado para Inno Setup 6.x / 7.x)
;  Compilar: scripts\crear_instalador.bat   (o abrir este archivo en
;  Inno Setup Compiler y pulsar Build > Compile / Ctrl+F9).
;  Requiere antes: dist\DeltaControllerRobots\  (scripts\construir_exe.bat)
; ================================================================

#define MyAppName      "Delta Controller Robots"
#define MyAppVersion   "5.0.0"
#define MyAppPublisher "Delta Controller Robots"
#define MyAppAuthor    "Jorge Nicolas Garzón Acevedo"
#define MyAppContact   "jngarzona@unal.edu.co"
#define MyAppExeName   "DeltaControllerRobots.exe"
#define MyAppYear      "2026"

[Setup]
; AppId identifica la app para actualizaciones/desinstalación: NO lo cambie entre versiones.
AppId={{6F1C2B7E-4E8A-4C55-9D1A-1B3D5A7C9E21}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppContact={#MyAppContact}
AppSupportURL=mailto:{#MyAppContact}
AppCopyright=© {#MyAppYear} {#MyAppAuthor} ({#MyAppContact}). Uso no comercial.
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=Instalador de {#MyAppName}
VersionInfoCopyright=© {#MyAppYear} {#MyAppAuthor}. Uso no comercial.
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; El usuario debe aceptar la licencia para instalar
LicenseFile=..\LICENSE.md
; Resumen en espanol: uso academico; para la industria hay que contactar al autor
InfoBeforeFile=..\AVISO_DE_USO.txt
; Permite instalar sin ser administrador (solo para el usuario actual)
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\assets\Delta_Icono.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
WizardStyle=modern
OutputDir=..\instalador
OutputBaseFilename=DeltaControllerRobots_Setup_{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
CloseApplications=yes
; Firma digital (opcional, ver README > Seguridad). Descomente si tiene certificado:
; SignTool=firma
; SignedUninstaller=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el &Escritorio"; GroupDescription: "Accesos directos adicionales:"

[Files]
Source: "..\dist\DeltaControllerRobots\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\AVISO_DE_USO.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\TERCEROS.md"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; Versiones anteriores (otro nombre) instaladas en la misma carpeta
Type: files; Name: "{app}\LabSIR-Delta.exe"
Type: files; Name: "{app}\LabSIR-Delta.lnk"
Type: files; Name: "{autoprograms}\LabSIR-Delta.lnk"
Type: files; Name: "{autodesktop}\LabSIR-Delta.lnk"
Type: files; Name: "{autoprograms}\Desinstalar LabSIR-Delta.lnk"

[Icons]
; Acceso directo dentro de la carpeta de instalación
Name: "{app}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"
; Menú Inicio
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autoprograms}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
; Escritorio (solo si el usuario marca la casilla en el asistente)
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
; Casilla «Abrir Delta Controller Robots» en la última página (junto al botón Finalizar)
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal\__pycache__"

[Messages]
spanish.FinishedHeadingLabel=Instalación de {#MyAppName} completada
spanish.FinishedLabel=Gracias por instalar Delta Controller Robots.%n%nPara mayor información contáctese con el autor de la app: {#MyAppContact}%n%n© {#MyAppYear} {#MyAppAuthor}. Uso no comercial.%n%nPulse Finalizar para salir del asistente.
spanish.FinishedLabelNoIcons=Gracias por instalar Delta Controller Robots.%n%nPara mayor información contáctese con el autor de la app: {#MyAppContact}%n%nPulse Finalizar para salir del asistente.
