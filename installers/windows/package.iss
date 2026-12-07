#ifndef SourceDir
  #error SourceDir is required
#endif
#ifndef ReleaseVersion
  #error ReleaseVersion is required
#endif
[Setup]
AppId={{60FB4CAA-F9BA-43CE-9069-9E823675B9D0}
AppName=AIBA Agent
AppVersion={#ReleaseVersion}
AppPublisher=AIBA Technologies
DefaultDirName={localappdata}\AIBA Agent
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
#ifdef SignedBuild
OutputBaseFilename=aiba-agent-{#ReleaseVersion}-windows
SignTool=owner
SignedUninstaller=yes
#else
OutputBaseFilename=aiba-agent-{#ReleaseVersion}-windows-unsigned
#endif
Compression=lzma2
SolidCompression=yes
DisableProgramGroupPage=yes
WizardStyle=modern
UninstallDisplayName=AIBA Agent (profile retained)
[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "config\permissions.json,config\mcp_servers.json,config\update_publishers.json"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "{#SourceDir}\config\permissions.json"; DestDir: "{app}\config"; Flags: onlyifdoesntexist uninsneveruninstall
#if FileExists(SourceDir + "\config\mcp_servers.json")
Source: "{#SourceDir}\config\mcp_servers.json"; DestDir: "{app}\config"; Flags: onlyifdoesntexist uninsneveruninstall
#endif
#if FileExists(SourceDir + "\config\update_publishers.json")
Source: "{#SourceDir}\config\update_publishers.json"; DestDir: "{app}\config"; Flags: onlyifdoesntexist uninsneveruninstall
#endif
[Icons]
Name: "{userprograms}\AIBA Agent"; Filename: "{app}\Start-AIBA-Windows.bat"; WorkingDir: "{app}"
Name: "{userprograms}\Set up AIBA Agent"; Filename: "{app}\Install-AIBA-Windows.bat"; WorkingDir: "{app}"
[Run]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\installers\windows\install.ps1"""; WorkingDir: "{app}"; Description: "Set up Python environment and open AIBA"; Flags: postinstall skipifsilent
[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\VERSION')) or FileExists(ExpandConstant('{app}\.env')) or DirExists(ExpandConstant('{app}\agent_system')) or DirExists(ExpandConstant('{app}\config')) then
    Result := 'An AIBA installation already exists here. Stop AIBA and use its publisher-verified updater or documented offline recovery. This installer will not overwrite credentials, policy or a running installation. Choose an empty directory for a separate installation.';
end;
