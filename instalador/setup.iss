; Instalador do Tradutor de Legendas (Inno Setup 6).
; Gerado por instalador\build.ps1, que passa AppVersion, SourceDir, OutputDir e IconFile.
; Instala só para o usuário atual (sem pedir permissão de administrador), em
; %LOCALAPPDATA%\Programs. As configurações ficam em %LOCALAPPDATA%\Tradutor de Legendas
; e são mantidas ao atualizar ou desinstalar.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\Tradutor de Legendas"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
#ifndef IconFile
  #define IconFile "..\build\icone.ico"
#endif
#define AppName "Tradutor de Legendas"
#define AppExe "Tradutor de Legendas.exe"
#define AppUrl "https://github.com/manasomali/tradutor-legendas"

[Setup]
AppId={{B52D85CB-F65C-41A9-8B8B-9531DE994222}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=manasomali
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}/issues
AppUpdatesURL={#AppUrl}/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; o programa cria este mutex; o instalador pede para fechá-lo antes de atualizar
AppMutex=TradutorDeLegendas
CloseApplications=yes
ChangesAssociations=yes
OutputDir={#OutputDir}
OutputBaseFilename=Tradutor-de-Legendas-{#AppVersion}-instalador
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "menusrt"; Description: "Mostrar ""Traduzir para português"" ao clicar com o botão direito numa legenda .srt"; GroupDescription: "Integração com o Windows:"

[InstallDelete]
; remove as bibliotecas da versão anterior antes de copiar as novas
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; botão direito em qualquer .srt (sem mudar o programa que abre a legenda normalmente)
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.srt\shell\TradutorDeLegendas"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Traduzir para português"; Flags: uninsdeletekey; Tasks: menusrt
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.srt\shell\TradutorDeLegendas"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: menusrt
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.srt\shell\TradutorDeLegendas\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" --traduzir ""%1"""; Tasks: menusrt
; aparece em "Abrir com"
Root: HKCU; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".srt"; ValueData: ""; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\{#AppExe}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.srt\OpenWithList\{#AppExe}"; ValueType: none; Flags: uninsdeletekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
