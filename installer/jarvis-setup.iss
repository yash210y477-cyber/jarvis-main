; Inno Setup script for JARVIS-Setup.exe.
; Build: ISCC.exe installer\jarvis-setup.iss
; Output: backend\static\JARVIS-Setup.exe, served at /device/installer.exe

#define MyAppName "JARVIS Device Agent"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "JARVIS"

[Setup]
AppId={{7E6B9B24-3C7A-4E0F-9B7D-2A5E1C9D4F61}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\JarvisAgent
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=..\backend\static
OutputBaseFilename=JARVIS-Setup
SetupIconFile=..\frontend\mina\public\favicon.ico
UninstallDisplayIcon={app}\JARVIS-Setup.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
CloseApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "install-agent.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "uninstall-agent.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\frontend\mina\public\favicon.ico"; DestDir: "{app}"; DestName: "JARVIS-Setup.ico"; Flags: ignoreversion

[Icons]
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\JARVIS-Setup.ico"

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\uninstall-agent.ps1"""; Flags: runhidden; RunOnceId: "StopJarvisAgent"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\backend"
Type: filesandordirs; Name: "{app}\python"
Type: files; Name: "{app}\agent.zip"
Type: files; Name: "{app}\python-setup.exe"
Type: files; Name: "{app}\setup.ps1"
Type: files; Name: "{app}\start.vbs"
Type: files; Name: "{app}\install.log"

[Code]
var
  ConfigPage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  ConfigPage := CreateInputQueryPage(wpWelcome,
    'Connect to your JARVIS server',
    'Enter the server address and your JARVIS login.',
    'These are used once to install the PC agent. Your password is not saved on this PC.');
  ConfigPage.Add('Server URL:', False);
  ConfigPage.Add('Username:', False);
  ConfigPage.Add('Password:', True);
  ConfigPage.Values[0] := 'https://jarvis-oc13.onrender.com';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = ConfigPage.ID then
  begin
    ConfigPage.Values[0] := Trim(ConfigPage.Values[0]);
    ConfigPage.Values[1] := Trim(ConfigPage.Values[1]);
    if ConfigPage.Values[0] = '' then
    begin
      MsgBox('Enter the JARVIS server URL.', mbError, MB_OK);
      Result := False;
    end
    else if ConfigPage.Values[1] = '' then
    begin
      MsgBox('Enter your JARVIS username.', mbError, MB_OK);
      Result := False;
    end
    else if ConfigPage.Values[2] = '' then
    begin
      MsgBox('Enter your JARVIS password.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function JsonEscape(S: String): String;
begin
  StringChangeEx(S, '\', '\\', True);
  StringChangeEx(S, '"', '\"', True);
  Result := S;
end;

function RunAgentSetup(): Integer;
var
  ConfigPath, ScriptPath, Params, Json: String;
  ResultCode: Integer;
begin
  ConfigPath := ExpandConstant('{tmp}\jarvis-setup.json');
  ScriptPath := ExpandConstant('{app}\install-agent.ps1');
  Json := '{"server":"' + JsonEscape(Trim(ConfigPage.Values[0])) +
    '","username":"' + JsonEscape(Trim(ConfigPage.Values[1])) +
    '","password":"' + JsonEscape(ConfigPage.Values[2]) + '"}';
  SaveStringToFile(ConfigPath, Json, False);
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ScriptPath +
    '" -ConfigFile "' + ConfigPath + '"';
  if not Exec('powershell.exe', Params, '', SW_SHOW, ewWaitUntilTerminated, ResultCode) then
    Result := -1
  else
    Result := ResultCode;
  DeleteFile(ConfigPath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    Code := RunAgentSetup();
    if Code <> 0 then
      MsgBox('The PC agent setup did not finish (code ' + IntToStr(Code) + ').' + #13#10 +
        'Check the log at ' + ExpandConstant('{app}\install.log') +
        ' and run this installer again.', mbError, MB_OK);
  end;
end;
