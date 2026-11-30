; Inno Setup Script for MaroFFB Studio Windows Installer
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppId={{7A4E2F18-5C3D-4B9E-9A1F-8D2C6E104B22}
AppName=MaroFFB Studio
AppVersion={#MyAppVersion}
AppPublisher=AlicjaPathl / Maro
AppPublisherURL=https://github.com/AlicjaPathl/MaroFfb
AppSupportURL=https://github.com/AlicjaPathl/MaroFfb/issues
AppUpdatesURL=https://github.com/AlicjaPathl/MaroFfb/releases
DefaultDirName={autopf}\MaroFFB Studio
DefaultGroupName=MaroFFB Studio
AllowNoIcons=yes
OutputDir=..\dist
OutputBaseFilename=MaroFFB_Studio_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
CloseApplications=yes
RestartApplications=yes

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\MaroFFB_Studio_Windows.exe"; DestDir: "{app}"; DestName: "MaroFFB_Studio.exe"; Flags: ignoreversion
Source: "..\build\maroffb_fs22\FS22_maroFfb.zip"; DestDir: "{app}\mods"; Flags: ignoreversion
Source: "..\build\maroffb_fs25\FS25_maroFfb.zip"; DestDir: "{app}\mods"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\MaroFFB Studio"; Filename: "{app}\MaroFFB_Studio.exe"
Name: "{group}\{cm:UninstallProgram,MaroFFB Studio}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\MaroFFB Studio"; Filename: "{app}\MaroFFB_Studio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MaroFFB_Studio.exe"; Description: "{cm:LaunchProgram,MaroFFB Studio}"; Flags: nowait postinstall skipifsilent

