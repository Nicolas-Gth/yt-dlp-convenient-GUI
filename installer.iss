; ─────────────────────────────────────────────────────────────────────────────
; Inno Setup script for Libretto (Windows)
;
; This creates a proper Windows installer that:
;   - Bundles the source code
;   - Installs Python 3.12 silently into the app folder
;   - Installs PySide6 and dependencies into the bundled Python during setup
;   - Creates desktop & start-menu shortcuts
;   - Provides an uninstaller
;
; Updates via git: the source code is present, so git-based updates work.
;
; Build:
;   1. Download python-3.12.X-amd64.exe into the project root
;   2. Compile with Inno Setup Compiler (ISCC.exe): ISCC installer.iss
; ─────────────────────────────────────────────────────────────────────────────

#define MyAppName "Libretto"
#define MyAppPublisher "Nicolas-Gth"
#define MyAppURL "https://github.com/Nicolas-Gth/libretto"
#define MyAppLauncher "launcher.vbs"

; Version — set by CI via /DMyAppVersion=x.y.z, else read from file or default
#ifndef MyAppVersion
  #if FileExists("version_installer.txt")
    #define MyAppVersion ReadIni("version_installer.txt", "")
  #else
    #define MyAppVersion "1.0.0"
  #endif
#endif

; Python installer filename — set by CI via /DPythonInstaller=python-3.x.y-amd64.exe
#ifndef PythonInstaller
  #define PythonInstaller "python-3.12.10-amd64.exe"
#endif

[Setup]
AppId={{2E7F1A5C-9D3B-4F6E-8A2C-1B5D7F3E9A4C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=LICENSE
OutputDir=.
OutputBaseFilename=libretto-setup
SetupIconFile=assets\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible
; Enough space for Python (~100MB) + venv + deps (~250MB) + source (~10MB)
ExtraDiskSpaceRequired=350000000

[Languages]
Name: "english";    MessagesFile: "compiler:Default.isl"
Name: "french";     MessagesFile: "compiler:Languages\French.isl"
Name: "german";     MessagesFile: "compiler:Languages\German.isl"
Name: "spanish";    MessagesFile: "compiler:Languages\Spanish.isl"
Name: "italian";    MessagesFile: "compiler:Languages\Italian.isl"
Name: "dutch";      MessagesFile: "compiler:Languages\Dutch.isl"

[CustomMessages]
english.LibrettoSetupCaption=Installing Libretto
english.LibrettoPleaseWait=Please wait…
english.LibrettoPythonTitle=Installing Python runtime
english.LibrettoPythonSub=Extracting and configuring the bundled Python…
english.LibrettoVenvTitle=Creating Python environment
english.LibrettoUpdatePipTitle=Updating package manager
english.LibrettoPySideTitle=Installing PySide6
english.LibrettoPySideSub=This may take a few minutes…
english.LibrettoDepsTitle=Installing dependencies
english.LibrettoFFmpegTitle=Installing FFmpeg
english.LibrettoFFmpegSub=Downloading and extracting FFmpeg…
english.LibrettoFinalizingTitle=Finalizing installation
french.LibrettoSetupCaption=Installation de Libretto
french.LibrettoPleaseWait=Veuillez patienter…
french.LibrettoPythonTitle=Installation de Python
french.LibrettoPythonSub=Extraction et configuration du Python embarqué…
french.LibrettoVenvTitle=Création de l’environnement Python
french.LibrettoUpdatePipTitle=Mise à jour du gestionnaire de paquets
french.LibrettoPySideTitle=Installation de PySide6
french.LibrettoPySideSub=Cela peut prendre quelques minutes…
french.LibrettoDepsTitle=Installation des dépendances
french.LibrettoFFmpegTitle=Installation de FFmpeg
french.LibrettoFFmpegSub=Téléchargement et extraction de FFmpeg…
french.LibrettoFinalizingTitle=Finalisation de l’installation
german.LibrettoSetupCaption=Libretto wird installiert
german.LibrettoPleaseWait=Bitte warten…
german.LibrettoPythonTitle=Python-Laufzeit wird installiert
german.LibrettoPythonSub=Die mitgelieferte Python-Laufzeit wird entpackt und eingerichtet…
german.LibrettoVenvTitle=Python-Umgebung wird erstellt
german.LibrettoUpdatePipTitle=Paketmanager wird aktualisiert
german.LibrettoPySideTitle=PySide6 wird installiert
german.LibrettoPySideSub=Dies kann einige Minuten dauern…
german.LibrettoDepsTitle=Abhängigkeiten werden installiert
german.LibrettoFFmpegTitle=FFmpeg wird installiert
german.LibrettoFFmpegSub=FFmpeg wird heruntergeladen und entpackt…
german.LibrettoFinalizingTitle=Installation wird abgeschlossen
spanish.LibrettoSetupCaption=Instalando Libretto
spanish.LibrettoPleaseWait=Espere por favor…
spanish.LibrettoPythonTitle=Instalando Python
spanish.LibrettoPythonSub=Extrayendo y configurando el Python incluido…
spanish.LibrettoVenvTitle=Creando entorno de Python
spanish.LibrettoUpdatePipTitle=Actualizando el gestor de paquetes
spanish.LibrettoPySideTitle=Instalando PySide6
spanish.LibrettoPySideSub=Esto puede tardar unos minutos…
spanish.LibrettoDepsTitle=Instalando dependencias
spanish.LibrettoFFmpegTitle=Instalando FFmpeg
spanish.LibrettoFFmpegSub=Descargando y extrayendo FFmpeg…
spanish.LibrettoFinalizingTitle=Finalizando la instalación
italian.LibrettoSetupCaption=Installazione di Libretto
italian.LibrettoPleaseWait=Attendere prego…
italian.LibrettoPythonTitle=Installazione di Python
italian.LibrettoPythonSub=Estrazione e configurazione del Python incluso…
italian.LibrettoVenvTitle=Creazione ambiente Python
italian.LibrettoUpdatePipTitle=Aggiornamento del gestore pacchetti
italian.LibrettoPySideTitle=Installazione di PySide6
italian.LibrettoPySideSub=Potrebbe richiedere alcuni minuti…
italian.LibrettoDepsTitle=Installazione delle dipendenze
italian.LibrettoFFmpegTitle=Installazione di FFmpeg
italian.LibrettoFFmpegSub=Download ed estrazione di FFmpeg…
italian.LibrettoFinalizingTitle=Finalizzazione dell’installazione
dutch.LibrettoSetupCaption=Libretto wordt geïnstalleerd
dutch.LibrettoPleaseWait=Even geduld…
dutch.LibrettoPythonTitle=Python-runtime installeren
dutch.LibrettoPythonSub=De meegeleverde Python wordt uitgepakt en ingesteld…
dutch.LibrettoVenvTitle=Python-omgeving maken
dutch.LibrettoUpdatePipTitle=Pakketbeheer bijwerken
dutch.LibrettoPySideTitle=PySide6 installeren
dutch.LibrettoPySideSub=Dit kan enkele minuten duren…
dutch.LibrettoDepsTitle=Afhankelijkheden installeren
dutch.LibrettoFFmpegTitle=FFmpeg installeren
dutch.LibrettoFFmpegSub=FFmpeg downloaden en uitpakken…
dutch.LibrettoFinalizingTitle=Installatie voltooien

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startmenu";   Description: "Create a &Start Menu shortcut"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; ── Source code ─────────────────────────────────────────────────────────────
Source: "run.py";                     DestDir: "{app}"; Flags: ignoreversion
Source: "_bootstrap_win32.py";        DestDir: "{app}"; Flags: ignoreversion
Source: "_bootstrap_unix.py";         DestDir: "{app}"; Flags: ignoreversion
Source: "launcher.vbs";               DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE";                    DestDir: "{app}"; Flags: ignoreversion
Source: "README.md";                  DestDir: "{app}"; Flags: ignoreversion
Source: "requirements.txt";           DestDir: "{app}"; Flags: ignoreversion
Source: ".gitignore";                 DestDir: "{app}"; Flags: ignoreversion
Source: ".gitattributes";             DestDir: "{app}"; Flags: ignoreversion

; Source Python modules
Source: "src\*.py";                   DestDir: "{app}\src"; Flags: ignoreversion
Source: "src\controllers\*.py";       DestDir: "{app}\src\controllers"; Flags: ignoreversion
Source: "src\models\*.py";            DestDir: "{app}\src\models"; Flags: ignoreversion
Source: "src\soulseek\*.py";          DestDir: "{app}\src\soulseek"; Flags: ignoreversion
Source: "src\utils\*.py";             DestDir: "{app}\src\utils"; Flags: ignoreversion
Source: "src\views\*.py";             DestDir: "{app}\src\views"; Flags: ignoreversion
Source: "src\views\common\*.py";      DestDir: "{app}\src\views\common"; Flags: ignoreversion
Source: "src\views\download_tab\*.py"; DestDir: "{app}\src\views\download_tab"; Flags: ignoreversion
Source: "src\views\files_tab\*.py";   DestDir: "{app}\src\views\files_tab"; Flags: ignoreversion
Source: "src\views\progress_tab\*.py"; DestDir: "{app}\src\views\progress_tab"; Flags: ignoreversion

; Assets
Source: "assets\icon.ico";            DestDir: "{app}\assets"; Flags: ignoreversion
Source: "assets\libretto_icon.png"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "assets\ui\*.svg";            DestDir: "{app}\assets\ui"; Flags: ignoreversion
Source: "assets\icons\hicolor\*";    DestDir: "{app}\assets\icons\hicolor"; Flags: ignoreversion recursesubdirs createallsubdirs

; Locales
Source: "locales\*.json";             DestDir: "{app}\locales"; Flags: ignoreversion

; ── Git repository (for incremental updates) ─────────────────────────────────
; The .git directory enables git-based updates. Its config is excluded and
; regenerated cleanly in [Code] so no CI credentials can leak into the app.
Source: ".git\*";                     DestDir: "{app}\.git"; Excludes: "config,logs\*"; Flags: ignoreversion recursesubdirs

; ── Python installer ────────────────────────────────────────────────────────
Source: "{#PythonInstaller}";         DestDir: "{tmp}"; Flags: deleteafterinstall

[InstallDelete]
; Older versions used a venv; Windows now uses the bundled Python directly.
Type: filesandordirs; Name: "{app}\venv"
; Legacy shortcuts created under the former app name.
Type: files; Name: "{userdesktop}\yt-dlp Convenient GUI.lnk"
Type: files; Name: "{userprograms}\yt-dlp Convenient GUI.lnk"
Type: filesandordirs; Name: "{userprograms}\yt-dlp Convenient GUI"

[Icons]
; Start menu shortcuts — use launcher.vbs (same as install.ps1)
Name: "{group}\{#MyAppName}";     Filename: "{app}\{#MyAppLauncher}"; WorkingDir: "{app}"; IconFilename: "{app}\assets\icon.ico"; Check: ShouldCreateStartMenuShortcuts
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"; Check: ShouldCreateStartMenuShortcuts

; Desktop shortcut
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppLauncher}"; WorkingDir: "{app}"; IconFilename: "{app}\assets\icon.ico"; Check: ShouldCreateDesktopShortcut

[Run]
; Launch the app after install (optional)
Filename: "{app}\{#MyAppLauncher}"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent shellexec

[UninstallDelete]
; Clean up venv and external deps on uninstall
Type: filesandordirs; Name: "{app}\venv"
Type: filesandordirs; Name: "{app}\ffmpeg"
Type: filesandordirs; Name: "{app}\temp"
Type: filesandordirs; Name: "{app}\python"
Type: files;          Name: "{app}\libretto-config.json"
Type: files;          Name: "{app}\yt-dlp-gui-config.json"

[Code]
var
  OutputProgressPage: TOutputProgressWizardPage;
  HadLegacyDesktopShortcut: Boolean;
  HadLegacyStartMenuShortcut: Boolean;

function ShouldCreateDesktopShortcut: Boolean;
begin
  Result := WizardIsTaskSelected('desktopicon') or HadLegacyDesktopShortcut;
end;

function ShouldCreateStartMenuShortcuts: Boolean;
begin
  Result := WizardIsTaskSelected('startmenu') or HadLegacyStartMenuShortcut;
end;

procedure InitializeWizard;
begin
  OutputProgressPage := CreateOutputProgressPage(
    ExpandConstant('{cm:LibrettoSetupCaption}'),
    ExpandConstant('{cm:LibrettoPleaseWait}')
  );
end;

procedure SetInstallProgress(const TitleKey, SubKey: String; Position, Max: Integer);
begin
  if OutputProgressPage <> nil then
  begin
    OutputProgressPage.SetText(
      CustomMessage(TitleKey),
      CustomMessage(SubKey)
    );
    OutputProgressPage.SetProgress(Position, Max);
  end;
end;

// ────────────────────────────────────────────────────────────────────────────
// Cleanly remove a previous installation from the old app name
// (same AppId, so the old and new versions share the same uninstall entry)
// ────────────────────────────────────────────────────────────────────────────

procedure UninstallLegacyVersion;
var
  UninstallKey: string;
  OldDir: string;
  UninstallExe: string;
  ResultCode: Integer;
begin
  UninstallKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{2E7F1A5C-9D3B-4F6E-8A2C-1B5D7F3E9A4C}_is1';
  if RegQueryStringValue(HKLM, UninstallKey, 'InstallLocation', OldDir) or
     RegQueryStringValue(HKCU, UninstallKey, 'InstallLocation', OldDir) then
  begin
    if (OldDir <> '') and
       (CompareText(OldDir, ExpandConstant('{autopf}\{#MyAppName}')) <> 0) then
    begin
      UninstallExe := AddBackslash(OldDir) + 'unins000.exe';
      if FileExists(UninstallExe) then
      begin
        Log('Uninstalling legacy version from ' + OldDir);
        Exec(UninstallExe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART',
             '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      end;
    end;
  end;
end;

function InitializeSetup(): Boolean;
begin
  HadLegacyDesktopShortcut :=
    FileExists(ExpandConstant('{userdesktop}\yt-dlp Convenient GUI.lnk')) or
    FileExists(ExpandConstant('{commondesktop}\yt-dlp Convenient GUI.lnk'));
  HadLegacyStartMenuShortcut :=
    FileExists(ExpandConstant('{userprograms}\yt-dlp Convenient GUI.lnk')) or
    DirExists(ExpandConstant('{userprograms}\yt-dlp Convenient GUI')) or
    DirExists(ExpandConstant('{commonprograms}\yt-dlp Convenient GUI'));
  UninstallLegacyVersion;
  Result := True;
end;

// ────────────────────────────────────────────────────────────────────────────
// Install Python silently into {app}\python
// ────────────────────────────────────────────────────────────────────────────

procedure WriteCleanGitConfig;
var
  ConfigPath, GitConfig: string;
begin
  ConfigPath := ExpandConstant('{app}\.git\config');
  GitConfig :=
    '[core]' + #13#10 +
    '	repositoryformatversion = 0' + #13#10 +
    '	filemode = false' + #13#10 +
    '	bare = false' + #13#10 +
    '	logallrefupdates = true' + #13#10 +
    '	ignorecase = true' + #13#10 +
    '[remote "origin"]' + #13#10 +
    '	url = {#MyAppURL}.git' + #13#10 +
    '	fetch = +refs/heads/*:refs/remotes/origin/*' + #13#10 +
    '[branch "main"]' + #13#10 +
    '	remote = origin' + #13#10 +
    '	merge = refs/heads/main' + #13#10;
  if not SaveStringToFile(ConfigPath, GitConfig, False) then
    Log('Warning: could not write clean .git/config');
end;

function NormalizeDirPath(Path: string): string;
begin
  Path := Trim(Path);
  while (Length(Path) > 0) and (Path[Length(Path)] = '\') do
    Delete(Path, Length(Path), 1);
  Result := LowerCase(Path);
end;

function RemoveStalePythonRegistration: Boolean;
var
  InstalledPath, TargetRet, OldAppFragment: string;
  ResultCode: Integer;
begin
  Result := False;
  if not RegQueryStringValue(HKCU, 'Software\Python\PythonCore\3.12\InstallPath', '', InstalledPath) then
    Exit;
  if InstalledPath = '' then
    Exit;

  TargetRet := ExpandConstant('{app}\python');
  if CompareText(NormalizeDirPath(InstalledPath), NormalizeDirPath(TargetRet)) = 0 then
  begin
    if FileExists(AddBackslash(InstalledPath) + 'python.exe') then
      Exit;
  end;

  OldAppFragment := '\yt-dlp convenient gui\';
  if (not FileExists(AddBackslash(InstalledPath) + 'python.exe')) or
     (Pos(OldAppFragment, LowerCase(AddBackslash(InstalledPath))) > 0) then
  begin
    Log('Uninstalling stale Python 3.12 registration at ' + InstalledPath);
    Exec(ExpandConstant('{tmp}\{#PythonInstaller}'),
         '/uninstall /quiet /norestart', '', SW_HIDE,
         ewWaitUntilTerminated, ResultCode);
    Log('Python uninstall exit code: ' + IntToStr(ResultCode));
    Result := True;
  end;
end;

function HasValidExternalPython312: Boolean;
var
  InstalledPath, TargetRet, OldAppFragment: string;
begin
  Result := False;
  if not RegQueryStringValue(HKCU, 'Software\Python\PythonCore\3.12\InstallPath', '', InstalledPath) then
    Exit;
  if InstalledPath = '' then
    Exit;
  TargetRet := ExpandConstant('{app}\python');
  if CompareText(NormalizeDirPath(InstalledPath), NormalizeDirPath(TargetRet)) = 0 then
    Exit;
  OldAppFragment := '\yt-dlp convenient gui\';
  if Pos(OldAppFragment, LowerCase(AddBackslash(InstalledPath))) > 0 then
    Exit;
  Result := FileExists(AddBackslash(InstalledPath) + 'python.exe');
end;

procedure RunPythonInstaller(PythonInstaller, Params: string);
var
  ResultCode: Integer;
begin
  if not Exec(PythonInstaller, Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    MsgBox('Failed to run Python installer.', mbError, MB_OK);
    ResultCode := 1;
  end;
  if ResultCode <> 0 then
    Log('Python installer exited with code ' + IntToStr(ResultCode));
end;

procedure InstallPython;
var
  PythonPath, PythonInstaller, InstallParams: string;
  ResultCode: Integer;
begin
  PythonPath := ExpandConstant('{app}\python');
  if FileExists(PythonPath + '\python.exe') then
    Exit;

  PythonInstaller := ExpandConstant('{tmp}\{#PythonInstaller}');
  InstallParams :=
    '/quiet InstallAllUsers=0 Include_test=0 Include_pip=1 ' +
    'Include_launcher=0 PrependPath=0 ' +
    'DefaultAllUsersTargetDir="' + PythonPath + '" ' +
    'TargetDir="' + PythonPath + '"';

  RemoveStalePythonRegistration;
  RunPythonInstaller(PythonInstaller, InstallParams);

  if (not FileExists(PythonPath + '\python.exe')) and
     (not HasValidExternalPython312) then
  begin
    // Unknown stale MSI registration: clean it and retry once.
    Log('Bundled Python missing after first attempt; retrying after clean uninstall');
    Exec(PythonInstaller, '/uninstall /quiet /norestart', '', SW_HIDE,
         ewWaitUntilTerminated, ResultCode);
    RunPythonInstaller(PythonInstaller, InstallParams);
  end;

  if not FileExists(PythonPath + '\python.exe') then
  begin
    if HasValidExternalPython312 then
      Log('Warning: bundled Python not installed; will fall back to venv/system Python')
    else
      MsgBox('Python installation failed: ' + PythonPath + '\python.exe was not created.' +
             Chr(13) + Chr(10) +
             'You can install Python 3.12 manually from https://www.python.org/downloads/',
             mbError, MB_OK);
  end;
end;

function RunPip(PythonExe, Params, AppDir, Description: string): Boolean;
var
  ResultCode: Integer;
begin
  Result := Exec(PythonExe, Params, AppDir, SW_HIDE, ewWaitUntilTerminated, ResultCode);
  if (not Result) or (ResultCode <> 0) then
  begin
    Log('Warning: ' + Description + ' failed (code ' + IntToStr(ResultCode) + ')');
    Result := False;
  end;
end;

// ────────────────────────────────────────────────────────────────────────────
// Install Python dependencies (bundled Python, or venv fallback)
// ────────────────────────────────────────────────────────────────────────────

function TryCreateVenv(PythonExe, VenvArgs, AppDir: string): Boolean;
var
  ResultCode: Integer;
begin
  Result := Exec(PythonExe, VenvArgs, AppDir, SW_HIDE,
                 ewWaitUntilTerminated, ResultCode) and (ResultCode = 0) and
            FileExists(AppDir + '\venv\Scripts\python.exe');
end;

procedure SetupPythonDependencies;
var
  PipExe: string;
  ReqFile: string;
  ResultCode: Integer;
  AppDir: string;
  Created: Boolean;
begin
  AppDir := ExpandConstant('{app}');
  ReqFile := AppDir + '\requirements.txt';

  // Windows installs use the bundled Python directly (no venv).
  if FileExists(AppDir + '\python\python.exe') then
  begin
    PipExe := AppDir + '\python\python.exe';
    SetInstallProgress('LibrettoUpdatePipTitle', 'LibrettoPleaseWait', 25, 100);
    RunPip(PipExe, '-m pip install --upgrade pip', AppDir, 'pip upgrade');
    SetInstallProgress('LibrettoPySideTitle', 'LibrettoPySideSub', 35, 100);
    RunPip(PipExe, '-m pip install PySide6>=6.5.0', AppDir, 'PySide6 install');
    SetInstallProgress('LibrettoDepsTitle', 'LibrettoPleaseWait', 70, 100);
    if FileExists(ReqFile) then
      RunPip(PipExe, '-m pip install -r "' + ReqFile + '"', AppDir, 'requirements install');
    ResultCode := 1;
    if Exec(PipExe, '-c "import PySide6.QtWidgets"', AppDir, SW_HIDE,
            ewWaitUntilTerminated, ResultCode) and (ResultCode = 0) then
      Log('PySide6 verified successfully')
    else
      Log('Warning: PySide6 verification failed after installation');
    Exit;
  end;

  // Fallback when no bundled Python is available: system Python + venv.
  SetInstallProgress('LibrettoVenvTitle', 'LibrettoPleaseWait', 25, 100);
  Created := False;
  Created := TryCreateVenv('python', '-m venv venv', AppDir);
  if not Created then
    Created := TryCreateVenv('py', '-3 -m venv venv', AppDir);

  if not Created then
  begin
    Log('Warning: venv creation failed (will be created on first launch)');
    Exit;
  end;

  // Find pip in the new venv
  PipExe := AppDir + '\venv\Scripts\pip.exe';
  if not FileExists(PipExe) then
  begin
    Log('Warning: pip not found in venv');
    Exit;
  end;

  // Upgrade pip
  SetInstallProgress('LibrettoUpdatePipTitle', 'LibrettoPleaseWait', 30, 100);
  RunPip(PipExe, 'install --upgrade pip', AppDir, 'pip upgrade');

  // Install PySide6 first (needed to show progress dialogs)
  SetInstallProgress('LibrettoPySideTitle', 'LibrettoPySideSub', 40, 100);
  RunPip(PipExe, 'install PySide6>=6.5.0', AppDir, 'PySide6 install');

  // Install remaining dependencies from requirements.txt
  SetInstallProgress('LibrettoDepsTitle', 'LibrettoPleaseWait', 70, 100);
  if FileExists(ReqFile) then
    RunPip(PipExe, 'install -r "' + ReqFile + '"', AppDir, 'requirements install');

  ResultCode := 1;
  if Exec(AppDir + '\venv\Scripts\python.exe', '-c "import PySide6.QtWidgets"', AppDir,
          SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0) then
    Log('PySide6 verified successfully')
  else
    Log('Warning: PySide6 verification failed after installation');
end;

// ────────────────────────────────────────────────────────────────────────────
// Download and extract FFmpeg into {app}\ffmpeg (requires elevated privileges)
// ────────────────────────────────────────────────────────────────────────────

procedure InstallFFmpeg;
var
  AppDir: string;
  FfmpegBin: string;
  ZipPath: string;
  PsPath: string;
  TempDir: string;
  ResultCode: Integer;
begin
  AppDir := ExpandConstant('{app}');
  FfmpegBin := AppDir + '\ffmpeg\bin';
  TempDir := ExpandConstant('{tmp}');
  ZipPath := TempDir + '\ffmpeg.zip';
  PsPath := TempDir + '\install_ffmpeg.ps1';

  // Write a small PowerShell script to download and extract FFmpeg
  if not SaveStringToFile(PsPath,
      '$ffmpegUrl = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"' + #13#10 +
      '$zipPath = "' + ZipPath + '"' + #13#10 +
      '$ffmpegBin = "' + FfmpegBin + '"' + #13#10 +
      'try {' + #13#10 +
      '  Write-Host "Downloading FFmpeg..."' + #13#10 +
      '  Invoke-WebRequest -Uri $ffmpegUrl -OutFile $zipPath -UseBasicParsing' + #13#10 +
      '  New-Item -ItemType Directory -Force -Path $ffmpegBin | Out-Null' + #13#10 +
      '  Write-Host "Extracting FFmpeg..."' + #13#10 +
      '  Add-Type -AssemblyName System.IO.Compression.FileSystem' + #13#10 +
      '  $zip = [System.IO.Compression.ZipFile]::OpenRead($zipPath)' + #13#10 +
      '  foreach ($entry in $zip.Entries) {' + #13#10 +
      '    $name = [System.IO.Path]::GetFileName($entry.FullName)' + #13#10 +
      '    if ($name -match ''^(ffmpeg|ffprobe|ffplay)\.exe$'') {' + #13#10 +
      '      $dest = Join-Path $ffmpegBin $name' + #13#10 +
      '      [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $dest, $true)' + #13#10 +
      '    }' + #13#10 +
      '  }' + #13#10 +
      '  $zip.Dispose()' + #13#10 +
      '  Remove-Item -LiteralPath $zipPath -Force' + #13#10 +
      '  Write-Host "FFmpeg installed successfully"' + #13#10 +
      '} catch {' + #13#10 +
      '  Write-Host "FFmpeg install failed: $_"' + #13#10 +
      '  exit 1' + #13#10 +
      '}', False) then
  begin
    Log('Warning: could not write FFmpeg install script');
    Exit;
  end;

  if not Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + PsPath + '"',
              '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    ResultCode := 1;

  if ResultCode <> 0 then
    Log('Warning: FFmpeg download/extraction failed (will be installed on first launch)');
end;

// ────────────────────────────────────────────────────────────────────────────
// Post-install: install Python (if needed), venv, and FFmpeg
// ────────────────────────────────────────────────────────────────────────────

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if (OutputProgressPage <> nil) and (not WizardSilent) then
      OutputProgressPage.Show;
    try
      WriteCleanGitConfig;

      // Always install the bundled Python runtime for the Windows app
      SetInstallProgress('LibrettoPythonTitle', 'LibrettoPythonSub', 5, 100);
      InstallPython;
      SetInstallProgress('LibrettoPleaseWait', 'LibrettoPleaseWait', 20, 100);

      // Install PySide6 and dependencies so the first launch is instant
      SetupPythonDependencies;

      // Install FFmpeg (avoids permission errors / downloads on first launch)
      SetInstallProgress('LibrettoFFmpegTitle', 'LibrettoFFmpegSub', 90, 100);
      InstallFFmpeg;

      SetInstallProgress('LibrettoFinalizingTitle', 'LibrettoPleaseWait', 100, 100);
    finally
      if (OutputProgressPage <> nil) and (not WizardSilent) then
        OutputProgressPage.Hide;
    end;
  end;
end;
