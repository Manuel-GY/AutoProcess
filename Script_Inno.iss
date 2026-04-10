#define MyAppName "AutoProcess"
#define MyAppVersion "1.0"
#define MyAppPublisher "Manuel Rivera"
#define MyAppExeName "AutoProcess.exe"

[Setup]
; Identificador único del programa
AppId={{9F8A7D6C-5B4A-3210-FEDC-BA0987654321}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultGroupName={#MyAppName}

; --- LAS DOS LÍNEAS PARA SALTARSE AL ADMINISTRADOR ---
PrivilegesRequired=lowest
DefaultDirName={localappdata}\{#MyAppName}
; -------------------------------------------------------------

; Dónde guardará el instalador final
OutputDir=.\Salida_Instalador
OutputBaseFilename=Instalar_AutoProcess
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; Toma TODO lo que está dentro de la carpeta dist/AutoProcess que creó PyInstaller
Source: "dist\AutoProcess\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\AutoProcess\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent