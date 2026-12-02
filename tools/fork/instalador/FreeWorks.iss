; SPDX-License-Identifier: LGPL-2.1-or-later
; SPDX-FileCopyrightText: 2026 wally88ar-coder
;
; Instalador con un clic de FreeWorks (plan aprobado por el usuario el 01/12/2026).
; No se compila a mano: lo arma tools/fork/instalador/armar.py, que pasa los datos de fuentes.json (/D...).
;
; Qué hace: baja (con su huella) FreeCAD 1.1.4 si no está, SheetMetal y networkx (versiones probadas) y la última
; versión de FreeWorks (rama release); instala FreeCAD en silencio para el usuario; el resto lo instala
; instalar_freeworks.py con el Python de FreeCAD; deja el ícono FreeWorks en el escritorio y en el menú Inicio.
; El desinstalador saca todo lo que puso este instalador (FreeCAD y SheetMetal solo si los puso él).
;
; Modo de prueba (armar.py --prueba): otro AppId y TODO adentro de la carpeta que se pasa con /CARPETA=...
; (configuración de FreeCAD, programa, íconos); nunca instala FreeCAD (usa el que ya está) ni mira si está abierto.

#ifndef FWVersion
  #error "Armar con armar.py"
#endif

#ifdef Prueba
  #define AppIdTexto "FreeWorksPrueba"
  #define Nombre "FreeWorks (prueba)"
#else
  #define AppIdTexto "{{6F1A3C52-8E4B-4C1D-9A57-2B9E0F7D4C11}"
  #define Nombre "FreeWorks"
#endif

[Setup]
AppId={#AppIdTexto}
AppName={#Nombre}
AppVersion={#FWVersion}
AppVerName={#Nombre} (instalador {#FWVersion})
AppPublisher=wally88ar-coder
AppPublisherURL=https://github.com/wally88ar-coder/FreeWorks
AppSupportURL=https://github.com/wally88ar-coder/FreeWorks/issues
#ifdef Prueba
DefaultDirName={param:CARPETA|C:\FreeWorksPrueba}\app
#else
DefaultDirName={localappdata}\FreeWorks
#endif
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyMemo=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputBaseFilename={#Salida}
OutputDir={#CarpetaSalida}
SetupIconFile={#Icono}
UninstallDisplayIcon={app}\FreeWorks.ico
UninstallDisplayName={#Nombre}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=no
ShowLanguageDialog=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
es.WelcomeLabel2=Esto instala FreeWorks: FreeCAD 1.1.4 con la interfaz y el flujo de trabajo de SOLIDWORKS 2018, en castellano.%n%nSi hace falta, baja e instala FreeCAD 1.1.4 y el complemento SheetMetal. Necesita conexión a internet y puede tardar unos 10 minutos.%n%nSOLIDWORKS es una marca de Dassault Systèmes; FreeWorks no está relacionado con Dassault Systèmes.

[Files]
Source: "instalar_freeworks.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "fuentes.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Icono}"; DestDir: "{app}"; DestName: "FreeWorks.ico"; Flags: ignoreversion

[Icons]
#ifdef Prueba
Name: "{param:CARPETA|C:\FreeWorksPrueba}\escritorio\FreeWorks"; Filename: "{code:FreeCADExe}"; WorkingDir: "{userdocs}"; IconFilename: "{app}\FreeWorks.ico"; Comment: "FreeCAD 1.1.4 con FreeWorks"
Name: "{param:CARPETA|C:\FreeWorksPrueba}\inicio\FreeWorks"; Filename: "{code:FreeCADExe}"; WorkingDir: "{userdocs}"; IconFilename: "{app}\FreeWorks.ico"; Comment: "FreeCAD 1.1.4 con FreeWorks"
#else
Name: "{autodesktop}\FreeWorks"; Filename: "{code:FreeCADExe}"; WorkingDir: "{userdocs}"; IconFilename: "{app}\FreeWorks.ico"; Comment: "FreeCAD 1.1.4 con FreeWorks"
Name: "{autoprograms}\FreeWorks"; Filename: "{code:FreeCADExe}"; WorkingDir: "{userdocs}"; IconFilename: "{app}\FreeWorks.ico"; Comment: "FreeCAD 1.1.4 con FreeWorks"
#endif

[UninstallDelete]
Type: files; Name: "{app}\registro.json"
Type: files; Name: "{app}\instalado.ini"
Type: files; Name: "{app}\resultado.json"
Type: dirifempty; Name: "{app}"

[Code]
const
  CLAVE_FC = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#FCClave}';

var
  PaginaBajada: TDownloadWizardPage;
  FCCarpeta, FCDesinstalador: String;
  FCNuestro: Boolean;

function Prueba(): Boolean;
begin
#ifdef Prueba
  Result := True;
#else
  Result := False;
#endif
end;

function SinComillas(S: String): String;
begin
  Result := Trim(S);
  if (Length(Result) >= 2) and (Result[1] = '"') then
    Result := Copy(Result, 2, Length(Result) - 2);
end;

{ FreeCAD 1.1.4 instalado (para todos o para este usuario): carpeta y desinstalador. }
function BuscarFreeCAD(): Boolean;
var
  Desinst, Version: String;
  Raices: array[0..1] of Integer;
  I: Integer;
begin
  Result := False;
  Raices[0] := HKLM64;
  Raices[1] := HKCU;
  for I := 0 to 1 do
  begin
    if RegQueryStringValue(Raices[I], CLAVE_FC, 'UninstallString', Desinst) then
    begin
      RegQueryStringValue(Raices[I], CLAVE_FC, 'DisplayVersion', Version);
      Desinst := SinComillas(Desinst);
      if (Version = '{#FCVersion}') and FileExists(ExtractFileDir(Desinst) + '\bin\FreeCAD.exe')
         and FileExists(ExtractFileDir(Desinst) + '\bin\python.exe') then
      begin
        FCCarpeta := ExtractFileDir(Desinst);
        FCDesinstalador := Desinst;
        Result := True;
        Exit;
      end;
    end;
  end;
end;

{ Otro FreeCAD 1.1.x (no la 1.1.4): el instalador de FreeCAD en silencio no se probó en ese caso. }
function OtroFreeCAD11(var Version: String): Boolean;
var
  I: Integer;
  Clave: String;
begin
  Result := False;
  for I := 0 to 9 do
  begin
    Clave := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\FreeCAD11' + IntToStr(I);
    if (RegQueryStringValue(HKLM64, Clave, 'DisplayVersion', Version) or
        RegQueryStringValue(HKCU, Clave, 'DisplayVersion', Version)) and (Version <> '{#FCVersion}') then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function FreeCADExe(Param: String): String;
begin
  Result := FCCarpeta + '\bin\FreeCAD.exe';
end;

function CarpetaMod(): String;
begin
  if Prueba() then
    Result := ExpandConstant('{param:CARPETA|C:\FreeWorksPrueba}') + '\appdata\FreeCAD\v1-1\Mod'
  else
    Result := ExpandConstant('{userappdata}') + '\FreeCAD\v1-1\Mod';
end;

{ ¿Está abierto FreeCAD? (por WMI; si no se puede preguntar, se sigue) }
function FreeCADAbierto(): Boolean;
var
  Wmi, Servicio, Lista: Variant;
begin
  Result := False;
  try
    Wmi := CreateOleObject('WbemScripting.SWbemLocator');
    Servicio := Wmi.ConnectServer('.', 'root\CIMV2');
    Lista := Servicio.ExecQuery('SELECT ProcessId FROM Win32_Process WHERE Name="FreeCAD.exe" OR Name="FreeCADCmd.exe"');
    Result := Lista.Count > 0;
  except
  end;
end;

function InitializeSetup(): Boolean;
var
  Otra: String;
begin
  Result := True;
  if Prueba() then
    Exit;
  while FreeCADAbierto() do
    if MsgBox('FreeCAD está abierto. Ciérrelo (guardando lo que necesite) y toque Aceptar para seguir.',
              mbInformation, MB_OKCANCEL) = IDCANCEL then
    begin
      Result := False;
      Exit;
    end;
  if (not BuscarFreeCAD()) and OtroFreeCAD11(Otra) then
  begin
    MsgBox('Hay instalado FreeCAD ' + Otra + '. FreeWorks necesita FreeCAD {#FCVersion}.' + #13#10 + #13#10 +
           'Desinstale FreeCAD ' + Otra + ' desde "Agregar o quitar programas" (sin borrar la configuración) ' +
           'y vuelva a ejecutar este instalador.', mbError, MB_OK);
    Result := False;
  end;
end;

procedure InitializeWizard();
begin
  PaginaBajada := CreateDownloadPage('Bajando lo necesario', 'Bajando FreeCAD, SheetMetal y FreeWorks...', nil);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID <> wpReady then
    Exit;
  FCNuestro := False;
  PaginaBajada.Clear;
  if not BuscarFreeCAD() then
  begin
    if Prueba() then
    begin
      MsgBox('Modo de prueba: hace falta FreeCAD {#FCVersion} instalado.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    PaginaBajada.Add('{#FCUrl}', 'freecad-instalador.exe', '{#FCSha}');
  end;
  PaginaBajada.Add('{#SMUrl}', 'sheetmetal.zip', '{#SMSha}');
  PaginaBajada.Add('{#NXUrl}', 'networkx.whl', '{#NXSha}');
  PaginaBajada.Add('{#FWUrl}', 'freeworks.zip', '');
  PaginaBajada.Show;
  try
    try
      PaginaBajada.Download;
    except
      SuppressibleMsgBox('No se pudo bajar lo necesario. Revise la conexión a internet y vuelva a intentar.' + #13#10 + #13#10 +
                         'Detalle: ' + GetExceptionMessage, mbError, MB_OK, IDOK);
      Result := False;
    end;
  finally
    PaginaBajada.Hide;
  end;
end;

{ Lo que dice el ayudante en su JSON ("error"), sin leer JSON de verdad. }
function ErrorDelAyudante(Ruta: String): String;
var
  Texto: AnsiString;
  P: Integer;
begin
  Result := '';
  if not LoadStringFromFile(Ruta, Texto) then
    Exit;
  P := Pos('"error": "', Texto);
  if P > 0 then
  begin
    Result := Copy(Texto, P + 10, Length(Texto));
    P := Pos('"', Result);
    if P > 0 then
      Result := Copy(Result, 1, P - 1);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Codigo: Integer;
  Destino, Tmp, Args, Salida: String;
begin
  Result := '';
  Tmp := ExpandConstant('{tmp}');
  if not BuscarFreeCAD() then
  begin
    { FreeCAD 1.1.4 para este usuario, en silencio (NSIS: /S, /CurrentUser; /D va último y sin comillas) }
    Destino := ExpandConstant('{localappdata}') + '\Programs\FreeCAD {#FCSerie}';
    WizardForm.PreparingLabel.Caption := 'Instalando FreeCAD {#FCVersion} (unos minutos)...';
    if not ShellExec('', Tmp + '\freecad-instalador.exe', '/S /CurrentUser /D=' + Destino, '',
                     SW_SHOW, ewWaitUntilTerminated, Codigo) or not BuscarFreeCAD() then
    begin
      Result := 'No se pudo instalar FreeCAD {#FCVersion} (código ' + IntToStr(Codigo) + ').';
      Exit;
    end;
    FCNuestro := True;
  end;
  WizardForm.PreparingLabel.Caption := 'Instalando SheetMetal y FreeWorks...';
  ExtractTemporaryFile('instalar_freeworks.py');
  ExtractTemporaryFile('fuentes.json');
  Salida := Tmp + '\resultado.json';
  Args := '-I "' + Tmp + '\instalar_freeworks.py" instalar' +
          ' --mod "' + CarpetaMod() + '"' +
          ' --registro "' + ExpandConstant('{app}') + '\registro.json"' +
          ' --sheetmetal "' + Tmp + '\sheetmetal.zip"' +
          ' --networkx "' + Tmp + '\networkx.whl"' +
          ' --freeworks "' + Tmp + '\freeworks.zip"' +
          ' --fuentes "' + Tmp + '\fuentes.json"' +
          ' --freecad-carpeta "' + FCCarpeta + '"' +
          ' --freecad-desinstalador "' + FCDesinstalador + '"' +
          ' --salida "' + Salida + '"';
  if FCNuestro then
    Args := Args + ' --freecad-nuestro 1'
  else
    Args := Args + ' --freecad-nuestro 0';
  if not Exec(FCCarpeta + '\bin\python.exe', Args, Tmp, SW_HIDE, ewWaitUntilTerminated, Codigo) or (Codigo <> 0) then
  begin
    Result := 'No se pudo terminar la instalación: ' + ErrorDelAyudante(Salida) + ' (código ' + IntToStr(Codigo) + ')';
    if FCNuestro then
      Result := Result + #13#10 + 'FreeCAD {#FCVersion} sí quedó instalado.';
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Ini: String;
begin
  if CurStep = ssPostInstall then
  begin
    Ini := ExpandConstant('{app}\instalado.ini');
    SetIniString('FreeWorks', 'python', FCCarpeta + '\bin\python.exe', Ini);
    { una segunda corrida no olvida que FreeCAD lo puso este instalador }
    if FCNuestro or (GetIniString('FreeWorks', 'freecad_nuestro', '0', Ini) = '1') then
      SetIniString('FreeWorks', 'freecad_nuestro', '1', Ini)
    else
      SetIniString('FreeWorks', 'freecad_nuestro', '0', Ini);
    SetIniString('FreeWorks', 'freecad_carpeta', FCCarpeta, Ini);
    SetIniString('FreeWorks', 'freecad_desinstalador', FCDesinstalador, Ini);
    FileCopy(ExpandConstant('{tmp}\resultado.json'), ExpandConstant('{app}\resultado.json'), False);
  end;
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if Prueba() then
    Exit;
  while FreeCADAbierto() do
    if MsgBox('FreeCAD está abierto. Ciérrelo y toque Aceptar para seguir.', mbInformation, MB_OKCANCEL) = IDCANCEL then
    begin
      Result := False;
      Exit;
    end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Ini, Python, Desinst, Carpeta: String;
  Codigo: Integer;
begin
  if CurUninstallStep <> usUninstall then
    Exit;
  Ini := ExpandConstant('{app}\instalado.ini');
  Python := GetIniString('FreeWorks', 'python', '', Ini);
  if FileExists(Python) then
    Exec(Python, '-I "' + ExpandConstant('{app}') + '\instalar_freeworks.py" desinstalar --registro "' +
         ExpandConstant('{app}') + '\registro.json" --salida "' + ExpandConstant('{app}') + '\resultado.json"',
         ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Codigo);
  if (not Prueba()) and (GetIniString('FreeWorks', 'freecad_nuestro', '0', Ini) = '1') then
  begin
    Desinst := GetIniString('FreeWorks', 'freecad_desinstalador', '', Ini);
    Carpeta := GetIniString('FreeWorks', 'freecad_carpeta', '', Ini);
    { _?= hace que el desinstalador de NSIS espere (no se copia a otra carpeta): borra todo menos a sí mismo.
      Después se borra solo ese archivo y la carpeta si quedó vacía (nunca un borrado entero de una carpeta). }
    if FileExists(Desinst) and (Carpeta <> '') and (CompareText(ExtractFileDir(Desinst), Carpeta) = 0) then
    begin
      Exec(Desinst, '/S _?=' + Carpeta, '', SW_SHOW, ewWaitUntilTerminated, Codigo);
      DeleteFile(Desinst);
      RemoveDir(Carpeta);
    end;
  end;
end;
