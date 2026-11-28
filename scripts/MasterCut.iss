; Build with python scripts/build_windows.py --installer.
[Setup]
AppId={{D019D10A-3C33-4C11-ADCD-59340BAF6146}
AppName=MasterCut
AppVersion=0.1-preview
DefaultDirName={localappdata}\Programs\MasterCut
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
DisableProgramGroupPage=yes
OutputBaseFilename=MasterCut-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\MasterCut.exe

[Tasks]
Name: "startonlogin"; Description: "Start MasterCut when I sign in"; Flags: unchecked

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\MasterCut"; Filename: "{app}\MasterCut.exe"
Name: "{userstartup}\MasterCut"; Filename: "{app}\MasterCut.exe"; Tasks: startonlogin

[InstallDelete]
Type: files; Name: "{userstartup}\MasterCut.lnk"; Tasks: not startonlogin
