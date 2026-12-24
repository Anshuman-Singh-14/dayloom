; Describes DayloomSetup.exe for Inno Setup 7. build_installer.py runs this.

; Tests use another name, so they never touch a real copy of Dayloom.
#ifndef AppName
  #define AppName "Dayloom"
#endif

[Setup]
AppId={#AppName}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Anshuman-Singh-14
AppPublisherURL=https://github.com/Anshuman-Singh-14/dayloom
; Only for the current user, so Windows doesn't ask for an administrator.
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
; Windows 11, 64-bit
MinVersion=10.0.22000
SetupArchitecture=x64
ArchitecturesInstallIn64BitMode=x64compatible
; Dayloom creates this mutex while it runs, and its exe can't be replaced until it stops.
AppMutex={#AppName}.Running
OutputDir=dist
OutputBaseFilename={#AppName}Setup
SetupIconFile=build\dayloom.ico
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppName}.exe
WizardStyle=modern dynamic

[Messages]
SetupAppRunningError={#AppName} is running.%n%nRight-click its icon in the tray and choose Quit, then click OK.
UninstallAppRunningError={#AppName} is running.%n%nRight-click its icon in the tray and choose Quit, then click OK.

[Files]
Source: "dist\Dayloom.exe"; DestDir: "{app}"; DestName: "{#AppName}.exe"; Flags: ignoreversion

[Icons]
; The ID is the one popups use, so Windows knows they come from the same app.
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; AppUserModelID: "{#AppName}.App"

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent

; Dayloom adds these itself. Setup only removes them again when uninstalling.
; Tasks and settings in %LOCALAPPDATA%\Dayloom are kept.
[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "{#AppName}"; Flags: dontcreatekey uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\AppUserModelId\{#AppName}.App"; Flags: dontcreatekey uninsdeletekey
