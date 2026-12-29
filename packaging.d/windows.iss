#define Version GetEnv("SWUP_VERSION")
[Setup]
SetupIconFile=..\build\swup.ico
AppId=mrfixpl.SWUP-Unpacker
AppName=SWUP Unpacker
AppVersion={#Version}
VersionInfoVersion={#Version}.0
DefaultDirName={localappdata}\Programs\SWUP Unpacker
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SWUP-Unpacker-v{#Version}-windows-x64
Compression=lzma2
CloseApplications=yes
UninstallDisplayIcon={app}\SWUP Unpacker.exe
[Files]
Source: "..\dist\SWUP Unpacker\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\SWUP Unpacker"; Filename: "{app}\SWUP Unpacker.exe"
