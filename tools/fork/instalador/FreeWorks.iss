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

; lo que ocupa FreeCAD 1.1.4 instalado (2,2 GB medido el 02/12 en esta PC) con margen, en bytes
#define EspacioFreeCAD "2500000000"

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
DefaultDirName={localappdata}\Programs\FreeWorks
#endif
; carpeta a elección (pedido de un amigo, 02/12): FreeCAD va adentro (FreeCAD 1.1.4\). La página sale solo la primera
; vez (auto: al actualizar se usa la anterior) y solo si hay que instalar FreeCAD (ShouldSkipPage).
DisableDirPage=auto
AppendDefaultDirName=yes
AllowRootDirectory=no
AllowUNCPath=no
ExtraDiskSpaceRequired={#EspacioFreeCAD}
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
Type: files; Name: "{app}\registro.ini"
Type: files; Name: "{app}\instalado.ini"
Type: files; Name: "{app}\resultado.json"
Type: files; Name: "{app}\resultado.json.txt"
Type: files; Name: "{app}\desinstalar.json"
Type: files; Name: "{app}\desinstalar.json.txt"
Type: dirifempty; Name: "{app}"

[Code]
const
  CLAVE_FC = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#FCClave}';

var
  PaginaBajada: TDownloadWizardPage;
  PaginaTrabajo: TOutputMarqueeProgressWizardPage;
  FCCarpeta, FCDesinstalador, Avisos: String;
  FCNuestro: Boolean;

function Prueba(): Boolean;
begin
#ifdef Prueba
  Result := True;
#else
  Result := False;
#endif
end;

function Ini(): String;
begin
  Result := ExpandConstant('{app}\instalado.ini');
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
  Raices[0] := HKCU;
  Raices[1] := HKLM64;
  for I := 0 to 1 do
  begin
    Version := '';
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

{ FreeCAD que puso este instalador en una corrida anterior (anotado apenas se instaló): se sigue usando ese, y al
  desinstalar se saca ese (nunca otro 1.1.4 que haya instalado después el usuario). }
function FreeCADNuestroAnterior(): Boolean;
var
  Carpeta: String;
begin
  Result := False;
  if GetIniString('FreeWorks', 'freecad_nuestro', '0', Ini()) <> '1' then
    Exit;
  Carpeta := GetIniString('FreeWorks', 'freecad_carpeta', '', Ini());
  if (Carpeta <> '') and FileExists(Carpeta + '\bin\FreeCAD.exe') and FileExists(Carpeta + '\bin\python.exe') then
  begin
    FCCarpeta := Carpeta;
    FCDesinstalador := GetIniString('FreeWorks', 'freecad_desinstalador', '', Ini());
    Result := True;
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

{ Carpeta nueva para FreeCAD, adentro de la que eligió el usuario: el instalador de FreeCAD en silencio VACÍA la
  carpeta si ya tiene algo, así que nunca se le pasa una que exista. }
function CarpetaParaFreeCAD(): String;
var
  I: Integer;
begin
  Result := ExpandConstant('{app}') + '\FreeCAD {#FCVersion}';
  I := 2;
  { también si hay un ARCHIVO con ese nombre (revisión del atacante, 02/12) }
  while DirExists(Result) or FileExists(Result) do
  begin
    Result := ExpandConstant('{app}') + '\FreeCAD {#FCVersion} (' + IntToStr(I) + ')';
    I := I + 1;
  end;
end;

{ ¿Se puede escribir en la carpeta elegida? Crea lo que falte, escribe un archivo de prueba y deja todo como estaba
  (si el usuario después vuelve atrás y elige otra, no queda una carpeta vacía de más). }
function SePuedeEscribir(Dir: String): Boolean;
var
  Faltan: TArrayOfString;
  D, Archivo: String;
  N, I: Integer;
begin
  N := 0;
  D := RemoveBackslashUnlessRoot(Dir);
  while (D <> '') and not DirExists(D) do
  begin
    SetArrayLength(Faltan, N + 1);
    Faltan[N] := D;
    N := N + 1;
    if ExtractFileDir(D) = D then
      Break;
    D := ExtractFileDir(D);
  end;
  Archivo := AddBackslash(Dir) + 'freeworks-prueba-escritura.tmp';
  Result := ForceDirectories(Dir) and SaveStringToFile(Archivo, 'x', False) and FileExists(Archivo);
  DeleteFile(Archivo);
  for I := 0 to N - 1 do
    RemoveDir(Faltan[I]);
end;

{ Problema con la carpeta elegida ('' si está bien). }
function ProblemaCarpeta(Dir: String): String;
var
  Config: String;
begin
  Result := '';
  { la misma carpeta escrita de otra forma (barras /, con ..) no se escapa del control }
  StringChangeEx(Dir, '/', '\', True);
  Dir := ExpandFileName(Dir);
  { adentro de la configuración de FreeCAD (Mod\FreeWorks es donde va el banco): al actualizar se borraría el
    desinstalador. Se compara con \ al final para que "FreeCAD2" no cuente como "FreeCAD". }
  Config := AddBackslash(ExpandConstant('{userappdata}') + '\FreeCAD');
  if Pos(Uppercase(Config), Uppercase(AddBackslash(Dir))) = 1 then
    Result := 'Esa carpeta es la de la configuración de FreeCAD. Elija otra, por ejemplo D:\FreeWorks.'
  else if not SePuedeEscribir(Dir) then
    Result := 'No se puede escribir en ' + Dir + ': hace falta ser administrador, o esa unidad no está disponible.' + #13#10 + #13#10 +
              'Elija otra carpeta, por ejemplo D:\FreeWorks o la que viene propuesta.';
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

{ Espera a que se cierre FreeCAD. False si el usuario cancela (o si corre en silencio: no hay a quién preguntar). }
function EsperarFreeCADCerrado(): Boolean;
begin
  Result := True;
  while FreeCADAbierto() do
    if SuppressibleMsgBox('FreeCAD está abierto. Ciérrelo (guardando lo que necesite) y toque Aceptar para seguir.',
                          mbInformation, MB_OKCANCEL, IDCANCEL) = IDCANCEL then
    begin
      Result := False;
      Exit;
    end;
end;

function InitializeSetup(): Boolean;
var
  Otra: String;
begin
  Result := True;
  if Prueba() then
    Exit;
  if not EsperarFreeCADCerrado() then
  begin
    Result := False;
    Exit;
  end;
  if (not BuscarFreeCAD()) and OtroFreeCAD11(Otra) then
  begin
    SuppressibleMsgBox('Hay instalado FreeCAD ' + Otra + '. FreeWorks necesita FreeCAD {#FCVersion}.' + #13#10 + #13#10 +
           'Desinstale FreeCAD ' + Otra + ' desde "Agregar o quitar programas" (sin borrar la configuración) ' +
           'y vuelva a ejecutar este instalador.', mbError, MB_OK, IDOK);
    Result := False;
  end;
end;

procedure InitializeWizard();
var
  Diferencia: Integer;
begin
  { la página de la carpeta: qué va ahí y qué no (el texto es más largo que el original: se baja lo de abajo) }
  WizardForm.SelectDirBrowseLabel.Caption :=
    'En esta carpeta se instala FreeCAD {#FCVersion}, que ocupa unos 2 GB. FreeWorks y SheetMetal van ' +
    'siempre a la carpeta de configuración de FreeCAD (dentro de AppData), que es donde FreeCAD los busca.' + #13#10 + #13#10 +
    'Para continuar, haga clic en Siguiente. Si desea elegir otra carpeta (por ejemplo en el disco D:), haga clic en Examinar.';
  Diferencia := WizardForm.AdjustLabelHeight(WizardForm.SelectDirBrowseLabel);
  WizardForm.DirEdit.Top := WizardForm.DirEdit.Top + Diferencia;
  WizardForm.DirBrowseButton.Top := WizardForm.DirBrowseButton.Top + Diferencia;
  { reintento después de una falla (revisor, 02/12): la primera vez se instaló FreeCAD en la carpeta elegida pero no
    terminó (no hay instalación anterior registrada) y ahora la página se saltea porque FreeCAD ya está: se vuelve a
    usar esa carpeta, la que tiene nuestro instalado.ini al lado de FreeCAD, para que FreeCAD se siga sacando al
    desinstalar. }
  if (not Prueba()) and BuscarFreeCAD()
     and not FileExists(AddBackslash(WizardForm.DirEdit.Text) + 'instalado.ini')
     and (GetIniString('FreeWorks', 'freecad_nuestro', '0', ExtractFileDir(FCCarpeta) + '\instalado.ini') = '1')
     and (CompareText(GetIniString('FreeWorks', 'freecad_carpeta', '', ExtractFileDir(FCCarpeta) + '\instalado.ini'),
                      FCCarpeta) = 0) then
    WizardForm.DirEdit.Text := ExtractFileDir(FCCarpeta);

  PaginaBajada := CreateDownloadPage('Bajando lo necesario', 'Bajando FreeCAD, SheetMetal y FreeWorks...', nil);
  PaginaTrabajo := CreateOutputMarqueeProgressPage('Instalando', 'Esto puede tardar unos minutos.');
end;

{ La página de la carpeta: solo si hay que instalar FreeCAD (si ya está, en la carpeta quedarían solo el
  desinstalador y archivos chicos). En modo de prueba sale siempre, para poder probar el control de la carpeta. }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  { sin FreeCADNuestroAnterior: lee la carpeta del programa, que acá todavía no está elegida (al actualizar, DisableDirPage=auto ya la
    saltea) }
  Result := (PageID = wpSelectDir) and (not Prueba()) and BuscarFreeCAD();
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Intento: Integer;
  Listo: Boolean;
  Problema: String;
begin
  Result := True;
  { la carpeta elegida, al tocar Siguiente y otra vez antes de bajar nada (en silencio, con /DIR=, no hay página) }
  if (CurPageID = wpSelectDir) or (CurPageID = wpReady) then
  begin
    Problema := ProblemaCarpeta(WizardDirValue());
    if Problema <> '' then
    begin
      SuppressibleMsgBox(Problema, mbError, MB_OK, IDOK);
      Result := False;
      Exit;
    end;
  end;
  if CurPageID <> wpReady then
    Exit;
  PaginaBajada.Clear;
  if not (FreeCADNuestroAnterior() or BuscarFreeCAD()) then
  begin
    if Prueba() then
    begin
      SuppressibleMsgBox('Modo de prueba: hace falta FreeCAD {#FCVersion} instalado.', mbError, MB_OK, IDOK);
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
    { hasta 3 intentos: una conexión que se corta un momento no debería frenar todo (visto el 01/12 con PyPI).
      Sin Break adentro de try: en el Pascal de Inno no sale del ciclo (visto el 01/12: bajaba sin parar). }
    Intento := 1;
    Listo := False;
    while not Listo do
    begin
      try
        PaginaBajada.Download;
        Listo := True;
      except
        if (Intento >= 3) or PaginaBajada.AbortedByUser then
        begin
          if not PaginaBajada.AbortedByUser then
            SuppressibleMsgBox('No se pudo bajar lo necesario. Revise la conexión a internet y vuelva a intentar.' + #13#10 + #13#10 +
                               'Detalle: ' + GetExceptionMessage, mbError, MB_OK, IDOK);
          Result := False;
          Listo := True;
        end
        else
        begin
          Log('Bajada cortada (intento ' + IntToStr(Intento) + '): ' + GetExceptionMessage);
          Intento := Intento + 1;
        end;
      end;
    end;
  finally
    PaginaBajada.Hide;
  end;
end;

{ El mensaje que dejó el ayudante (<salida>.txt, en la página de códigos de Windows). }
function MensajeDelAyudante(Salida: String): String;
var
  Texto: AnsiString;
begin
  Result := '';
  if LoadStringFromFile(Salida + '.txt', Texto) then
    Result := Trim(String(Texto));
end;

function InstalarFreeCAD(): String;
var
  Codigo: Integer;
  Destino: String;
begin
  Result := '';
  { para este usuario, en silencio (NSIS: /S, /CurrentUser; /D va último y sin comillas). ShellExec: pide permiso si
    el instalador de FreeCAD lo necesita }
  Destino := CarpetaParaFreeCAD();
  PaginaTrabajo.SetText('Instalando FreeCAD {#FCVersion}...', 'Puede tardar varios minutos.');
  if not ShellExec('', ExpandConstant('{tmp}\freecad-instalador.exe'), '/S /CurrentUser /D=' + Destino, '',
                   SW_SHOW, ewWaitUntilTerminated, Codigo) or not BuscarFreeCAD() then
  begin
    Result := 'No se pudo instalar FreeCAD {#FCVersion} (código ' + IntToStr(Codigo) + ').';
    Exit;
  end;
  FCNuestro := True;
  { anotado YA: si después algo falla y se vuelve a ejecutar, se sabe que este FreeCAD lo puso el instalador }
  ForceDirectories(ExpandConstant('{app}'));
  SetIniString('FreeWorks', 'freecad_nuestro', '1', Ini());
  SetIniString('FreeWorks', 'freecad_carpeta', FCCarpeta, Ini());
  SetIniString('FreeWorks', 'freecad_desinstalador', FCDesinstalador, Ini());
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Codigo: Integer;
  Tmp, Args, Salida, Mensaje: String;
begin
  Result := '';
  Avisos := '';
  Tmp := ExpandConstant('{tmp}');
  PaginaTrabajo.Show;
  PaginaTrabajo.Animate;
  try
    FCNuestro := FreeCADNuestroAnterior();
    if not FCNuestro and not BuscarFreeCAD() then
      Result := InstalarFreeCAD();
    { sin Exit adentro de try (como Break: en el Pascal de Inno no es seguro que corra el finally) }
    if Result = '' then
    begin
      PaginaTrabajo.SetText('Instalando SheetMetal y FreeWorks...', '');
      ExtractTemporaryFile('instalar_freeworks.py');
      ExtractTemporaryFile('fuentes.json');
      Salida := ExpandConstant('{app}') + '\resultado.json';
      ForceDirectories(ExpandConstant('{app}'));
      DeleteFile(Salida);
      DeleteFile(Salida + '.txt');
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
      if not Exec(FCCarpeta + '\bin\python.exe', Args, Tmp, SW_HIDE, ewWaitUntilTerminated, Codigo) then
        Codigo := -1;
      Mensaje := MensajeDelAyudante(Salida);
      if Codigo <> 0 then
      begin
        if Mensaje = '' then
          Mensaje := 'el ayudante de instalación no dejó explicación';
        Result := 'No se pudo terminar la instalación: ' + Mensaje + ' (código ' + IntToStr(Codigo) + ').';
        if FCNuestro then
          Result := Result + #13#10 + #13#10 + 'FreeCAD {#FCVersion} sí quedó instalado. Vuelva a ejecutar este instalador.';
      end
      else
        Avisos := Mensaje;
    end;
  finally
    PaginaTrabajo.Hide;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    SetIniString('FreeWorks', 'python', FCCarpeta + '\bin\python.exe', Ini());
    SetIniString('FreeWorks', 'mod', CarpetaMod(), Ini());
    if not FCNuestro then
    begin
      { FreeCAD que ya estaba: se anota para usar su Python, pero nunca se desinstala }
      SetIniString('FreeWorks', 'freecad_nuestro', '0', Ini());
      SetIniString('FreeWorks', 'freecad_carpeta', FCCarpeta, Ini());
      SetIniString('FreeWorks', 'freecad_desinstalador', '', Ini());
    end;
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (Avisos <> '') then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10 + #13#10 + 'Avisos:' + #13#10 + Avisos;
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if not Prueba() then
    Result := EsperarFreeCADCerrado();
end;

{ ¿El package.xml de la carpeta dice ese <name>? (lo mismo que mira el ayudante, sin leer XML de verdad) }
function TienePaquete(Carpeta, Nombre: String): Boolean;
var
  Texto: AnsiString;
begin
  Result := LoadStringFromFile(Carpeta + '\package.xml', Texto) and (Pos('<name>' + Nombre + '</name>', String(Texto)) > 0);
end;

{ ¿Queda en Mod algún SheetMetal (cualquier carpeta con su package.xml)? Entonces networkx no se saca. }
function QuedaSheetMetal(Mod_: String): Boolean;
var
  Busqueda: TFindRec;
begin
  Result := False;
  if FindFirst(Mod_ + '\*', Busqueda) then
  try
    repeat
      if (Busqueda.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and (Busqueda.Name <> '.') and (Busqueda.Name <> '..')
         and TienePaquete(Mod_ + '\' + Busqueda.Name, 'SheetMetal Workbench') then
        Result := True;
    until Result or not FindNext(Busqueda);
  finally
    FindClose(Busqueda);
  end;
end;

{ Sin Python (FreeCAD ya desinstalado) o si el ayudante falla: lo mismo, desde el resumen registro.ini (UTF-16).
  Devuelve lo que no pudo sacar (vacío si sacó todo). El renglón del manifest del Administrador queda (inofensivo). }
function DesinstalarSinPython(): String;
var
  Reg, Mod_, Paquetes, Lista, Nombre: String;
  P: Integer;
begin
  Result := '';
  Reg := ExpandConstant('{app}\registro.ini');
  Mod_ := GetIniString('registro', 'mod', '', Reg);
  Paquetes := GetIniString('registro', 'paquetes', '', Reg);
  Mod_ := RemoveBackslashUnlessRoot(Mod_);
  { solo una carpeta ...\v1-1\Mod (como el ayudante): un resumen tocado a mano no lleva a otra configuración }
  if (Mod_ = '') or (CompareText(ExtractFileName(Mod_), 'Mod') <> 0)
     or (CompareText(ExtractFileName(ExtractFileDir(Mod_)), 'v1-1') <> 0) or not DirExists(Mod_) then
    Exit;
  if (GetIniString('registro', 'freeworks', '0', Reg) = '1') and TienePaquete(Mod_ + '\FreeWorks', 'FreeWorks')
     and not DirExists(Mod_ + '\FreeWorks\.git') and not FileExists(Mod_ + '\FreeWorks\.git') then
    if not DelTree(Mod_ + '\FreeWorks', True, True, True) or DirExists(Mod_ + '\FreeWorks') then
      Result := Result + Mod_ + '\FreeWorks' + #13#10;
  if (GetIniString('registro', 'sheetmetal', '0', Reg) = '1') and TienePaquete(Mod_ + '\sheetmetal', 'SheetMetal Workbench') then
    if not DelTree(Mod_ + '\sheetmetal', True, True, True) or DirExists(Mod_ + '\sheetmetal') then
      Result := Result + Mod_ + '\sheetmetal' + #13#10;
  Lista := GetIniString('registro', 'networkx', '', Reg);
  if (Lista <> '') and (Paquetes <> '') and not QuedaSheetMetal(Mod_) then
    while Lista <> '' do
    begin
      P := Pos('|', Lista);
      if P > 0 then
      begin
        Nombre := Copy(Lista, 1, P - 1);
        Delete(Lista, 1, P);
      end
      else
      begin
        Nombre := Lista;
        Lista := '';
      end;
      { solo networkx y networkx-N.dist-info (como el ayudante) }
      if ((Nombre = 'networkx') or ((Pos('networkx-', Nombre) = 1) and (Pos('.dist-info', Nombre) = Length(Nombre) - 9)))
         and (Pos('\', Nombre) = 0) and (Pos('/', Nombre) = 0) and (Pos(':', Nombre) = 0) and (Pos('..', Nombre) = 0)
         and DirExists(Paquetes + '\' + Nombre) then
        if not DelTree(Paquetes + '\' + Nombre, True, True, True) or DirExists(Paquetes + '\' + Nombre) then
          Result := Result + Paquetes + '\' + Nombre + #13#10;
    end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Python, Desinst, Carpeta, Quedo: String;
  Codigo: Integer;
  Texto: AnsiString;
begin
  if CurUninstallStep <> usUninstall then
    Exit;
  Python := GetIniString('FreeWorks', 'python', '', Ini());
  Codigo := -1;
  Quedo := '';
  if FileExists(Python) then
    if not Exec(Python, '-I "' + ExpandConstant('{app}') + '\instalar_freeworks.py" desinstalar --registro "' +
                ExpandConstant('{app}') + '\registro.json" --salida "' + ExpandConstant('{app}') + '\desinstalar.json"',
                ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Codigo) then
      Codigo := -1;
  if Codigo <> 0 then
  begin
    Quedo := DesinstalarSinPython();
    if Quedo <> '' then
      Quedo := 'No se pudo sacar (puede haber un archivo abierto; bórrelo a mano):' + #13#10 + Quedo;
  end
  else if LoadStringFromFile(ExpandConstant('{app}\desinstalar.json.txt'), Texto) then
    Quedo := Trim(String(Texto));
  if Quedo <> '' then
    SuppressibleMsgBox(Quedo, mbInformation, MB_OK, IDOK);
  if (not Prueba()) and (GetIniString('FreeWorks', 'freecad_nuestro', '0', Ini()) = '1') then
  begin
    Desinst := GetIniString('FreeWorks', 'freecad_desinstalador', '', Ini());
    Carpeta := GetIniString('FreeWorks', 'freecad_carpeta', '', Ini());
    if FileExists(Desinst) and (Carpeta <> '') and (CompareText(ExtractFileDir(Desinst), Carpeta) = 0) then
    begin
      { _?= hace que el desinstalador de NSIS espere (no se copia a otra carpeta) y deja solo a sí mismo;
        /CurrentUser: el de este usuario (si hubiera otro 1.1.4 para todos, ese no se toca); ShellExec: pide permiso
        si hace falta. El desinstalador y la carpeta vacía se borran solo si FreeCAD ya no figura. }
      ShellExec('', Desinst, '/S /CurrentUser _?=' + Carpeta, '', SW_SHOW, ewWaitUntilTerminated, Codigo);
      if not RegKeyExists(HKCU, CLAVE_FC) and not FileExists(Carpeta + '\bin\FreeCAD.exe') then
      begin
        DeleteFile(Desinst);
        RemoveDir(Carpeta);
      end
      else
        SuppressibleMsgBox('FreeCAD {#FCVersion} no se desinstaló. Puede sacarlo desde "Agregar o quitar programas".',
                           mbInformation, MB_OK, IDOK);
    end;
  end;
end;
