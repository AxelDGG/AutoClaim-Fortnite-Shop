; Instalador de Saqueo de tienda (Inno Setup 6). Lo compila construir.bat.
; Se instala solo para el usuario actual: no pide permisos de administrador.

#define Nombre "Saqueo de tienda"
#define Version "1.0"
#define Exe "SaqueoTienda.exe"
; Carpeta que deja PyInstaller. construir.bat la pasa con /DOrigen=...
#ifndef Origen
  #define Origen GetEnv("TEMP") + "\SaqueoTienda-construccion\dist\SaqueoTienda"
#endif

[Setup]
AppId={{304F1C5F-5872-45DA-9CC0-E491A734E2B0}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
VersionInfoVersion=1.0.0.0
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\SaqueoTienda
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
OutputDir=..\dist
OutputBaseFilename=SaqueoTienda-Setup
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Nombre}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Si la app esta abierta, el instalador y el desinstalador piden cerrarla antes.
AppMutex=SaqueoTienda.Unica

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#Origen}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LEEME.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#Nombre}"; Filename: "{app}\{#Exe}"
Name: "{userdesktop}\{#Nombre}"; Filename: "{app}\{#Exe}"; Tasks: escritorio

[Run]
Filename: "{app}\{#Exe}"; Description: "{cm:LaunchProgram,{#Nombre}}"; Flags: nowait postinstall skipifsilent
