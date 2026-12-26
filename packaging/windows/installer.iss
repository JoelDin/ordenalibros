; Inno Setup 6 script. Installs for the current user only, so Windows never asks for an administrator.
; Build with: iscc /DAppVersion=1.0.0 packaging\windows\installer.iss
#ifndef AppVersion
  #error Pass the version with /DAppVersion=x.y.z
#endif

[Setup]
; Never change AppId: it is how Windows knows a newer installer is an update.
AppId={{6E0B3B52-5B0C-4E0E-9A57-6C1B8B0F2D41}
AppName=OrdenaLibros
AppVersion={#AppVersion}
AppVerName=OrdenaLibros {#AppVersion}
AppPublisher=JoelDin
AppPublisherURL=https://github.com/JoelDin/ordenalibros
AppSupportURL=https://github.com/JoelDin/ordenalibros/issues
AppUpdatesURL=https://github.com/JoelDin/ordenalibros/releases
DefaultDirName={autopf}\OrdenaLibros
DefaultGroupName=OrdenaLibros
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
SourceDir=..\..
OutputDir=dist\release
OutputBaseFilename=OrdenaLibros-Windows-Setup
SetupIconFile=src\ordenalibros\assets\icon.ico
UninstallDisplayIcon={app}\OrdenaLibros.exe
UninstallDisplayName=OrdenaLibros
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ShowLanguageDialog=auto

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Libraries of the previous version must not mix with the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\OrdenaLibros\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\OrdenaLibros"; Filename: "{app}\OrdenaLibros.exe"
Name: "{autodesktop}\OrdenaLibros"; Filename: "{app}\OrdenaLibros.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\OrdenaLibros.exe"; Description: "{cm:LaunchProgram,OrdenaLibros}"; Flags: nowait postinstall skipifsilent
