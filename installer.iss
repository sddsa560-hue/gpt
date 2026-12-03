#define MyAppName "铁包金吉娃娃桌宠"
#define MyAppVersion "2.4.0"
#define MyAppExeName "铁包金吉娃娃桌宠.exe"
[Setup]
AppId={{A89CBB52-1C8A-4D69-9C0D-2A1A2A2A2000}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName=D:\铁包金吉娃娃桌宠
DefaultGroupName={#MyAppName}
OutputDir=dist
OutputBaseFilename=铁包金吉娃娃桌宠_V2.4.0_矢量键鼠版
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
DisableProgramGroupPage=yes
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autodesktop}\铁包金吉娃娃桌宠"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\铁包金吉娃娃桌宠"; Filename: "{app}\{#MyAppExeName}"
[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "启动铁包金吉娃娃桌宠"; Flags: postinstall nowait skipifsilent
