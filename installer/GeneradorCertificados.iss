; Instalador de Windows del Generador de Certificados Moodle (Inno Setup 6)
; Compilar:  build_installer.bat   (o: ISCC.exe installer\GeneradorCertificados.iss)
; Requiere haber generado antes dist\GeneradorCertificados.exe (build_exe.bat).

#define MyAppName "Generador de Certificados Moodle"
#ifndef MyAppVersion
  #define MyAppVersion "3.6.0"
#endif
#define MyAppPublisher "Blackcore"
#define MyAppExeName "GeneradorCertificados.exe"

[Setup]
; Identificador fijo: no cambiarlo, permite actualizar sobre versiones anteriores
AppId={{6F1C2B3A-9C4E-4E0B-9A57-3D2B8C1E7A42}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Generador de Certificados
DefaultGroupName=Generador de Certificados
DisableProgramGroupPage=yes
; Se instala sin pedir permisos de administrador (solo para el usuario actual);
; el instalador ofrece instalar para todos los usuarios si se tiene permiso.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=GeneradorCertificados-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoCompany={#MyAppPublisher}
VersionInfoCopyright=Copyright (C) 2026 {#MyAppPublisher}
VersionInfoDescription=Instalador de {#MyAppName}

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\MANUAL_DE_USO.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\PLANTILLAS_VARIABLES.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\FIRMA_ELECTRONICA.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\CONFIGURACION_MOODLE.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\LICENCIAS.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\Guia_de_uso_Generador_Certificados.pdf"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\CHANGELOG.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Guía de uso (PDF)"; Filename: "{app}\docs\Guia_de_uso_Generador_Certificados.pdf"
Name: "{group}\Manual de uso"; Filename: "{app}\docs\MANUAL_DE_USO.md"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName}"; Flags: nowait postinstall skipifsilent

; La configuración (%APPDATA%\GeneradorCertificados) y las credenciales guardadas en el
; Administrador de credenciales de Windows se conservan al desinstalar o actualizar.
