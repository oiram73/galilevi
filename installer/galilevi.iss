#define MyAppName "GalileVi"
#ifndef MyAppVersion
#define MyAppVersion "1.1.7"
#endif
#define MyAppPublisher "Mario Moles"
#define MyAppExeName "GalileVi.exe"

[Setup]
AppId={{8E7A6B2C-4D1F-4A9E-9C3B-GALILEVI0001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist-installer
OutputBaseFilename=GalileVi-{#MyAppVersion}-windows-setup
SetupIconFile=..\galilevi.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "lyassoc"; Description: "Associa i file .ly a GalileVi"; GroupDescription: "Associazioni file:"; Flags: unchecked

[Files]
Source: "..\dist\GalileVi\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.ly"; ValueType: string; ValueName: ""; ValueData: "GalileVi.LilyPond"; Flags: uninsdeletevalue; Tasks: lyassoc
Root: HKA; Subkey: "Software\Classes\GalileVi.LilyPond"; ValueType: string; ValueName: ""; ValueData: "File LilyPond"; Flags: uninsdeletekey; Tasks: lyassoc
Root: HKA; Subkey: "Software\Classes\GalileVi.LilyPond\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"; Tasks: lyassoc
Root: HKA; Subkey: "Software\Classes\GalileVi.LilyPond\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: lyassoc

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
