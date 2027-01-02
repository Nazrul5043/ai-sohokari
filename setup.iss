[Setup]
AppName=AI Sohokari
AppVersion=0.2
DefaultDirName={localappdata}\Programs\AISohokari
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
OutputBaseFilename=AISohokari-Setup
OutputDir=installer
Compression=lzma2
[Files]
Source: "dist\AISohokari\*"; DestDir: "{app}"; Flags: recursesubdirs
Source: "ollama\*"; DestDir: "{app}\ollama"; Flags: recursesubdirs
[Icons]
Name: "{userprograms}\AI Sohokari"; Filename: "{app}\AISohokari.exe"
Name: "{userdesktop}\AI Sohokari"; Filename: "{app}\AISohokari.exe"
[Run]
Filename: "{app}\AISohokari.exe"; Flags: nowait postinstall skipifsilent
