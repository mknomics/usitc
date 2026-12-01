; Inno Setup script for EcoPlots (works with Inno Setup 6 and 7).
; Built by packaging\build.bat, which passes the version from ecoplots\__init__.py:
;   ISCC /DAppVersion=0.3.0 packaging\EcoPlots.iss
;
; Result: dist\installer\EcoPlots-Setup-<version>.exe
;
; Upgrades: running a newer setup replaces the installed version in place, because AppId
; never changes. Do not change AppId, or Windows treats it as a different program.
; User data (%LOCALAPPDATA%\EcoPlots: token, charts, logs) is never touched by install,
; upgrade or uninstall.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "EcoPlots"
#define AppExe "EcoPlots.exe"

[Setup]
AppId={{15F5C81C-88DB-4377-BDFC-2E411691B555}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=EcoPlots
VersionInfoVersion={#AppVersion}

; Per-user install: no admin rights needed. {autopf} becomes %LOCALAPPDATA%\Programs.
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
UsePreviousAppDir=yes

; The app is 64-bit Python
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; Close a running EcoPlots before replacing its files (desktop.py holds this mutex)
AppMutex=EcoPlotsAppMutex
CloseApplications=yes

SourceDir=..
OutputDir=dist\installer
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
SetupIconFile=packaging\ecoplots.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Clear the previous version's bundled libraries first, so files dropped between
; versions don't linger and get loaded by mistake.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\EcoPlots\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
