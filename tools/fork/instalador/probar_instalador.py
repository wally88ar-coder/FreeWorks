# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Prueba del instalador de verdad (el .exe, en modo de prueba), antes de cada entrega que lo toque y de cada versión:
    D:/Freecad/bin/python.exe -I tools/fork/instalador/probar_instalador.py [--ventana] [--rama master]

Necesita internet (baja de verdad SheetMetal, networkx y FreeWorks) y FreeCAD 1.1.4 instalado. Todo va a una carpeta
temporal: nunca la configuración ni el FreeCAD del usuario. Lo único que toca afuera es la entrada "FreeWorks
(prueba)" de Agregar o quitar programas (del usuario, no de la PC), que se saca al desinstalar.

Casos (qué tiene que pasar):
  A. limpia: queda FreeWorks en Mod/FreeWorks, SheetMetal en Mod/sheetmetal, networkx en AdditionalPythonPackages, los
     dos íconos FreeWorks apuntan a FreeCAD.exe 1.1.4 con el ícono de FreeWorks, y la entrada para desinstalar;
     FreeWorks es la versión publicada (la de la rama release en GitHub).
  B. otra vez: termina bien, no duplica nada, actualiza FreeWorks.
  C. desinstalar: saca todo lo que puso (complementos, íconos, entrada, carpeta del programa).
  D. bajada que falla (FreeWorks con una dirección rota) y E. huella distinta (SheetMetal): no instala nada.
  G. el ayudante rechaza lo bajado después de poner SheetMetal y networkx: no queda nada y su mensaje llega.
  H. desinstalar sin el Python de FreeCAD (FreeCAD ya desinstalado): saca lo mismo, desde Inno.
  I. carpeta elegida (con espacios y ñ, como en su página): el programa va ahí, al actualizar sigue ahí, desinstalar
     la saca. J. sin permiso de escritura (Archivos de programa) y K. adentro de la configuración de FreeCAD: avisa,
     no instala nada ni crea la carpeta. (Instalar FreeCAD de verdad en la carpeta elegida no se puede probar acá.)
  Lo ajeno en Mod y en la carpeta de paquetes tiene que sobrevivir a todo. Cada corrida tiene 5 minutos de tope.
  --ventana (solo si no hay otro FreeCAD de prueba abierto): F. abre FreeCAD 1.1.4 con la configuración de la
     prueba como lo haría el ícono y revisa que arranque en FreeWorks, en castellano, con SheetMetal funcionando y el
     repositorio en el Administrador de complementos, que el Administrador vea FreeWorks instalado y al día.
  --rama NOMBRE: instala FreeWorks de esa rama (ya subida) en vez de release: para probar lo que va a salir antes de
     publicarlo (release todavía tiene la versión anterior).
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import winreg

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import armar  # noqa: E402

CLAVE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\FreeWorksPrueba_is1"
FREECAD = r"D:\Freecad"
resultados = []


def caso(nombre, ok, detalle=""):
    resultados.append({"caso": nombre, "ok": bool(ok), "detalle": detalle})
    print(("BIEN   " if ok else "FALLA  ") + nombre + ("" if ok else "  -> " + str(detalle)))
    return ok


def correr(exe, carpeta, dir_programa=None):
    os.makedirs(carpeta, exist_ok=True)
    extra = ["/DIR=" + dir_programa] if dir_programa else []  # la carpeta elegida, como en su página
    proc = subprocess.Popen([exe, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CARPETA=" + carpeta,
                             "/LOG=" + os.path.join(carpeta, "inno-%d.log" % int(time.time() * 1000))] + extra)
    try:
        return proc.wait(timeout=300)
    except subprocess.TimeoutExpired:  # colgado: se corta ESE proceso (y lo que lanzó), nunca otro
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        return "colgado"


def hay_clave():
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE))
        return True
    except OSError:
        return False


def acceso(lnk):
    """Destino e ícono de un acceso directo (.lnk), con WScript.Shell."""
    # en UTF-8: con la página de códigos de la consola una ñ en la ruta llegaba cambiada (02/12)
    ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s'); "
          "Write-Output $s.TargetPath; Write-Output $s.IconLocation" % lnk.replace("'", "''"))
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, encoding="utf-8",
                         errors="replace").stdout
    lineas = out.strip().splitlines()
    return (lineas + ["", ""])[:2]


def version_publicada(rama="release"):
    url = "https://raw.githubusercontent.com/wally88ar-coder/FreeWorks/%s/package.xml" % rama
    with urllib.request.urlopen(url, timeout=30) as r:
        texto = r.read().decode("utf-8")
    import re
    return re.search(r"<version>([^<]+)</version>", texto).group(1)


def leer(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return fh.read()


def mod_de(c):
    return os.path.join(c, "appdata", "FreeCAD", "v1-1", "Mod")


def paquetes_de(c):
    return os.path.join(c, "appdata", "FreeCAD", "v1-1", "AdditionalPythonPackages", "py311")


def desinstalar(c, app=None):
    unins = os.path.join(app or os.path.join(c, "app"), "unins000.exe")
    if not os.path.isfile(unins):
        return False
    subprocess.run([unins, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=300)
    for _ in range(120):  # el desinstalador de Inno se copia a temporales y sigue desde ahí
        if not hay_clave() and not os.path.exists(unins):
            return True
        time.sleep(0.5)
    return False


def sonda_ventana(c):
    """F: FreeCAD con la configuración de la prueba (FREECAD_USER_DATA), como lo abriría el ícono en la PC de un amigo
    que nunca abrió FreeCAD (user.cfg nuevo)."""
    sonda = os.path.join(c, "sonda.py")
    salida = os.path.join(c, "sonda.json")
    with open(sonda, "w", encoding="utf-8") as fh:
        fh.write(SONDA)
    env = dict(os.environ, FREECAD_USER_DATA=os.path.join(c, "appdata", "FreeCAD", "v1-1"),
               FREECAD_USER_TEMP=os.path.join(c, "temp"), FW_SONDA_OUT=salida)
    os.makedirs(env["FREECAD_USER_TEMP"], exist_ok=True)
    cfg = os.path.join(c, "ventana", "user.cfg")
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    proc = subprocess.Popen([os.path.join(FREECAD, "bin", "FreeCAD.exe"), "-u", cfg, sonda], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        proc.wait(timeout=180)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)  # solo ESE FreeCAD
        return {"error": "FreeCAD no terminó"}
    if not os.path.exists(salida):
        return {"error": "la sonda no dejó resultado"}
    res = json.loads(leer(salida))
    res["cfg"] = leer(cfg) if os.path.exists(cfg) else ""
    return res


SONDA = r'''
import json, os, sys, traceback
import FreeCAD, FreeCADGui
from PySide import QtCore, QtWidgets
OUT = os.environ["FW_SONDA_OUT"]
res = {}

def medir():
    try:
        mw = FreeCADGui.getMainWindow()
        wb = FreeCADGui.activeWorkbench()
        res["banco"] = wb.name() if wb else ""
        res["menus"] = [a.text().replace("&", "") for a in mw.menuBar().actions()]
        res["cinta"] = any(w.objectName() == "SWUI_RibbonTabs" and w.isVisible() for w in mw.findChildren(QtWidgets.QWidget))
        res["idioma"] = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General").GetString("Language", "")
        res["repos"] = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Addons").GetString("CustomRepositories", "")
        res["datos"] = FreeCAD.getUserAppDataDir()
        import swui
        res["freeworks_en"] = os.path.dirname(os.path.dirname(os.path.abspath(swui.__file__)))
        from swui.fork import sheet_metal
        res["sheetmetal"] = sheet_metal.available()
        import SheetMetalNewUnfolder  # noqa (usa networkx)
        import networkx
        res["networkx"] = networkx.__version__
        # el Administrador de complementos, con su propio código: ¿ve FreeWorks instalado y al día?
        from addonmanager_workers_startup import CreateAddonListWorker, UpdateChecker
        from addonmanager_metadata import MetadataReader
        w = CreateAddonListWorker()
        w.current_thread = QtCore.QThread.currentThread()
        w.package_names = []
        vistos = []
        w.addon_repo.connect(lambda a: vistos.append(a))
        w._get_custom_addons()
        fw = [a for a in vistos if a.name == "FreeWorks"]
        res["administrador"] = {"visto": bool(fw)}
        if fw:
            a = fw[0]
            res["administrador"]["estado"] = getattr(a.status(), "name", str(a.status()))
            res["administrador"]["instalada"] = str(a.installed_version).strip()
            # lo que hace el Administrador al buscar actualizaciones sin git: comparar con el package.xml publicado
            import urllib.request
            url = "https://raw.githubusercontent.com/wally88ar-coder/FreeWorks/release/package.xml"
            with urllib.request.urlopen(url, timeout=30) as r:
                a.metadata = MetadataReader.from_bytes(r.read())
            c = UpdateChecker()
            c.git_manager = None  # la PC del amigo no tiene git
            c.check_package(a)
            res["administrador"]["despues_de_buscar"] = getattr(a.status(), "name", str(a.status()))
    except Exception:
        res["error"] = traceback.format_exc()

def fin():
    medir()
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    FreeCAD.saveParameter()
    import ctypes
    ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1), 0)
    os._exit(0)

def cerrar_bienvenida():
    for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QPushButton):
        if b.isVisible() and b.text().strip() in ("Done", "Listo", "Hecho", "Terminado"):
            b.click()
            break
    QtCore.QTimer.singleShot(2500, fin)

QtCore.QTimer.singleShot(7000, cerrar_bienvenida)
'''


def main():
    ventana = "--ventana" in sys.argv
    base = tempfile.mkdtemp(prefix="fw_instalador_")
    print("carpeta:", base)
    if hay_clave():
        print("ABORTO: ya hay un 'FreeWorks (prueba)' instalado (de una corrida anterior); desinstalarlo primero.")
        return 2
    # --rama NOMBRE: FreeWorks de esa rama en vez de release (para probar, antes de publicar, lo que va a salir)
    rama = sys.argv[sys.argv.index("--rama") + 1] if "--rama" in sys.argv else "release"
    cambios = None if rama == "release" else {
        "FWUrl": "https://github.com/wally88ar-coder/FreeWorks/archive/refs/heads/%s.zip" % rama}
    exe = armar.armar(prueba=True, cambios=cambios)
    publicada = version_publicada(rama)

    # A. limpia
    a = os.path.join(base, "A")
    mod, paq = mod_de(a), paquetes_de(a)
    # lo ajeno (otro complemento, otra biblioteca) tiene que sobrevivir a instalar y desinstalar
    os.makedirs(os.path.join(mod, "OtroBanco"))
    os.makedirs(os.path.join(paq, "otra_lib"))
    codigo = correr(exe, a)
    caso("A termina bien", codigo == 0, codigo)
    caso("A complementos", sorted(os.listdir(mod)) == ["FreeWorks", "OtroBanco", "sheetmetal"]
         if os.path.isdir(mod) else False, os.listdir(mod) if os.path.isdir(mod) else "no hay Mod")
    caso("A nada al lado de Mod", sorted(os.listdir(os.path.dirname(mod))) == ["AdditionalPythonPackages", "Mod"],
         os.listdir(os.path.dirname(mod)))
    caso("A resumen para desinstalar sin Python", os.path.isfile(os.path.join(a, "app", "registro.ini")))
    caso("A networkx", os.path.isfile(os.path.join(paq, "networkx", "__init__.py")))
    pk = os.path.join(mod, "FreeWorks", "package.xml")
    caso("A FreeWorks es la publicada (%s)" % publicada, os.path.isfile(pk) and
         "<version>%s</version>" % publicada in leer(pk))
    for donde in ("escritorio", "inicio"):
        lnk = os.path.join(a, donde, "FreeWorks.lnk")
        destino, icono = acceso(lnk) if os.path.isfile(lnk) else ("", "")
        caso("A ícono en %s" % donde,
             os.path.normcase(destino) == os.path.normcase(os.path.join(FREECAD, "bin", "FreeCAD.exe")) and
             os.path.normcase(icono).startswith(os.path.normcase(os.path.join(a, "app", "FreeWorks.ico"))),
             (destino, icono))
    caso("A entrada para desinstalar", hay_clave())
    res_a = os.path.join(a, "app", "resultado.json")
    caso("A resultado", os.path.isfile(res_a) and json.loads(leer(res_a)).get("ok") is True)

    # B. otra vez
    antes = (sorted(os.listdir(mod)), sorted(os.listdir(paq)), sorted(os.listdir(os.path.join(a, "app"))))
    codigo = correr(exe, a)
    despues = (sorted(os.listdir(mod)), sorted(os.listdir(paq)), sorted(os.listdir(os.path.join(a, "app"))))
    caso("B termina bien", codigo == 0, codigo)
    caso("B no duplica", antes == despues, (antes, despues))
    hecho = json.loads(leer(res_a)).get("hecho") if os.path.isfile(res_a) else None
    caso("B actualiza FreeWorks", hecho == ["FreeWorks (actualizado)"], hecho)

    # F. el ícono abre FreeWorks (con ventana)
    if ventana:
        r = sonda_ventana(a)
        caso("F sin errores", "error" not in r, r.get("error"))
        caso("F arranca en FreeWorks", r.get("banco") == "LikeSolidWorksUIWorkbench" and r.get("cinta"), r.get("banco"))
        caso("F en castellano", str(r.get("idioma", "")).startswith("Spanish") and "Archivo" in r.get("menus", []),
             (r.get("idioma"), r.get("menus")))
        caso("F usa lo instalado", os.path.normcase(r.get("freeworks_en", "")) ==
             os.path.normcase(os.path.join(mod, "FreeWorks")), r.get("freeworks_en"))
        caso("F chapa (SheetMetal + networkx)", r.get("sheetmetal") is True and r.get("networkx") == "3.6.1",
             (r.get("sheetmetal"), r.get("networkx")))
        caso("F repositorio en el Administrador",
             "https://github.com/wally88ar-coder/FreeWorks release" in r.get("repos", ""), r.get("repos"))
        adm = r.get("administrador", {})
        caso("F el Administrador ve FreeWorks instalado (%s)" % publicada,
             adm.get("visto") and adm.get("instalada") == publicada, adm)
        caso("F el Administrador lo ve al día", "NO_UPDATE_AVAILABLE" in str(adm.get("despues_de_buscar")), adm)
        # con una versión vieja instalada, el Administrador tiene que ofrecer actualizar
        texto = leer(pk)
        with open(pk, "w", encoding="utf-8") as fh:
            fh.write(texto.replace("<version>%s</version>" % publicada, "<version>0.0.1</version>"))
        r2 = sonda_ventana(a)
        adm2 = r2.get("administrador", {})
        caso("F con una versión vieja, el Administrador ofrece actualizar",
             "UPDATE_AVAILABLE" in str(adm2.get("despues_de_buscar")) and
             "NO_UPDATE" not in str(adm2.get("despues_de_buscar")), adm2 or r2.get("error"))
        with open(pk, "w", encoding="utf-8") as fh:
            fh.write(texto)

    # C. desinstalar
    caso("C desinstala", desinstalar(a))
    caso("C saca los complementos (y deja lo ajeno)", os.path.isdir(mod) and os.listdir(mod) == ["OtroBanco"],
         os.listdir(mod) if os.path.isdir(mod) else "")
    caso("C saca networkx (y deja lo ajeno)", os.path.isdir(paq) and os.listdir(paq) == ["otra_lib"],
         os.listdir(paq) if os.path.isdir(paq) else "")
    caso("C saca los íconos", not any(os.path.exists(os.path.join(a, d, "FreeWorks.lnk")) for d in ("escritorio", "inicio")))
    caso("C saca la carpeta del programa", not os.path.exists(os.path.join(a, "app")),
         os.listdir(os.path.join(a, "app")) if os.path.exists(os.path.join(a, "app")) else "")

    # H. desinstalar sin el Python de FreeCAD (el usuario desinstaló FreeCAD antes): saca lo mismo, desde Inno
    hh = os.path.join(base, "H")
    caso("H instala", correr(exe, hh) == 0)
    ini_h = os.path.join(hh, "app", "instalado.ini")
    if os.path.isfile(ini_h):
        texto = open(ini_h, encoding="mbcs").read()
        import re as _re
        with open(ini_h, "w", encoding="mbcs") as fh:
            fh.write(_re.sub(r"(?m)^python=.*$", lambda _m: r"python=C:\no-existe\python.exe", texto))
    caso("H desinstala", desinstalar(hh))
    caso("H sin Python saca los complementos", os.path.isdir(mod_de(hh)) and os.listdir(mod_de(hh)) == [],
         os.listdir(mod_de(hh)) if os.path.isdir(mod_de(hh)) else "")
    caso("H sin Python saca networkx", os.path.isdir(paquetes_de(hh)) and os.listdir(paquetes_de(hh)) == [],
         os.listdir(paquetes_de(hh)) if os.path.isdir(paquetes_de(hh)) else "")

    # I. carpeta elegida por el usuario (pedido del amigo, 02/12), con espacios y ñ: todo lo del programa va ahí (y
    # FreeCAD iría adentro); otra vez sin elegir: sigue en la misma; desinstalar la saca
    i = os.path.join(base, "I")
    elegida = os.path.join(i, "Programas con espacios y ñ", "FreeWorks")
    caso("I instala en la carpeta elegida", correr(exe, i, elegida) == 0)
    caso("I el programa queda en la elegida", all(os.path.isfile(os.path.join(elegida, n)) for n in
                                                   ("unins000.exe", "instalado.ini", "FreeWorks.ico", "registro.ini")),
         os.listdir(elegida) if os.path.isdir(elegida) else "no está")
    caso("I nada en la carpeta de siempre", not os.path.exists(os.path.join(i, "app")))
    caso("I complementos en Mod (no en la elegida)", os.path.isdir(os.path.join(mod_de(i), "FreeWorks")) and
         not os.path.exists(os.path.join(elegida, "FreeWorks")))
    lnk = os.path.join(i, "escritorio", "FreeWorks.lnk")
    destino, icono = acceso(lnk) if os.path.isfile(lnk) else ("", "")
    caso("I el ícono funciona", os.path.normcase(destino) == os.path.normcase(os.path.join(FREECAD, "bin", "FreeCAD.exe"))
         and os.path.normcase(icono).startswith(os.path.normcase(os.path.join(elegida, "FreeWorks.ico"))), (destino, icono))
    caso("I otra vez (actualizar) termina bien", correr(exe, i) == 0)
    caso("I al actualizar sigue en la elegida", os.path.isfile(os.path.join(elegida, "unins000.exe")) and
         not os.path.exists(os.path.join(i, "app")))
    caso("I desinstala", desinstalar(i, elegida))
    caso("I saca la carpeta elegida", not os.path.exists(elegida),
         os.listdir(elegida) if os.path.isdir(elegida) else "")
    caso("I saca los complementos", os.path.isdir(mod_de(i)) and os.listdir(mod_de(i)) == [],
         os.listdir(mod_de(i)) if os.path.isdir(mod_de(i)) else "")

    # L. carpeta que ya existe, con cosas del usuario y caracteres raros (& y llaves): instala, y al desinstalar lo
    # del usuario sigue ahí (solo se saca lo que puso el instalador)
    ll = os.path.join(base, "L")
    trabajo = os.path.join(ll, "Trabajo & {cosas} ñ")
    os.makedirs(os.path.join(trabajo, "subcarpeta del usuario"))
    with open(os.path.join(trabajo, "testigo.txt"), "w", encoding="utf-8") as fh:
        fh.write("del usuario")
    caso("L instala en una carpeta con cosas", correr(exe, ll, trabajo) == 0)
    caso("L el programa queda ahí", os.path.isfile(os.path.join(trabajo, "unins000.exe")) and
         os.path.isfile(os.path.join(mod_de(ll), "FreeWorks", "package.xml")))
    caso("L desinstala", desinstalar(ll, trabajo))
    caso("L lo del usuario sigue", os.path.isfile(os.path.join(trabajo, "testigo.txt")) and
         os.path.isdir(os.path.join(trabajo, "subcarpeta del usuario")) and
         sorted(os.listdir(trabajo)) == ["subcarpeta del usuario", "testigo.txt"],
         os.listdir(trabajo) if os.path.isdir(trabajo) else "no está")

    # J. carpeta donde no se puede escribir sin ser administrador y K. adentro de la configuración de FreeCAD
    # (Mod\FreeWorks es donde va el banco): no instala nada, no crea la carpeta y no queda entrada
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    config = os.path.join(os.environ["APPDATA"], "FreeCAD", "FreeWorksPruebaNoDebeExistir")
    # K2: la misma, escrita de otra forma (barras /, mayúsculas, con ..)
    rodeo = (os.environ["LOCALAPPDATA"] + "\\..\\Roaming\\FREECAD\\FreeWorksPruebaNoDebeExistir").replace("\\", "/")
    for letra, mala in (("J", os.path.join(pf, "FreeWorksPruebaNoDebeExistir")), ("K", config), ("K2", rodeo)):
        c = os.path.join(base, letra)
        ya_estaba = os.path.exists(mala)
        codigo = correr(exe, c, mala)
        caso("%s no termina bien" % letra, codigo != 0, codigo)
        caso("%s no crea la carpeta" % letra, ya_estaba or not os.path.exists(mala))
        caso("%s no instala nada" % letra, not os.path.exists(mod_de(c)) or os.listdir(mod_de(c)) == [],
             os.listdir(mod_de(c)) if os.path.exists(mod_de(c)) else "")
        caso("%s sin entrada para desinstalar" % letra, not hay_clave())
        logs = [os.path.join(c, n) for n in os.listdir(c) if n.startswith("inno-")]
        texto = open(logs[0], encoding="utf-8", errors="replace").read() if logs else ""
        caso("%s avisa por qué" % letra, ("hace falta ser administrador" if letra == "J" else
                                         "configuración de FreeCAD") in texto, texto[-600:])
        if hay_clave():  # si igual instaló, que no quede nada (y menos en la configuración de FreeCAD)
            desinstalar(c, mala)
        if not ya_estaba and letra.startswith("K") and os.path.isdir(config):
            shutil.rmtree(config, ignore_errors=True)

    # D. bajada que falla, E. huella distinta, G. el ayudante rechaza lo bajado (FreeWorks que no es FreeWorks:
    # falla después de poner SheetMetal y networkx): nada instalado, nada sin desinstalador
    sm_url = json.load(open(os.path.join(AQUI, "fuentes.json"), encoding="utf-8"))["sheetmetal"]["url"]
    for letra, cambios in (("D", {"FWUrl": "https://github.com/wally88ar-coder/FreeWorks/archive/refs/heads/no-existe.zip"}),
                           ("E", {"SMSha": "0" * 64}),
                           ("G", {"FWUrl": sm_url})):
        exe_malo = armar.armar(prueba=True, cambios=cambios, salida_nombre="Instalar-FreeWorks-prueba-" + letra)
        c = os.path.join(base, letra)
        codigo = correr(exe_malo, c)
        caso("%s no termina bien" % letra, codigo != 0, codigo)
        caso("%s no instala nada" % letra, not os.path.exists(mod_de(c)) or os.listdir(mod_de(c)) == [],
             os.listdir(mod_de(c)) if os.path.exists(mod_de(c)) else "")
        caso("%s sin entrada para desinstalar" % letra, not hay_clave())
        caso("%s nada al lado de Mod" % letra, not os.path.isdir(os.path.dirname(mod_de(c))) or
             sorted(os.listdir(os.path.dirname(mod_de(c)))) in ([], ["Mod"], ["AdditionalPythonPackages", "Mod"]),
             os.listdir(os.path.dirname(mod_de(c))) if os.path.isdir(os.path.dirname(mod_de(c))) else "")
        if letra == "G":
            logs = [os.path.join(c, n) for n in os.listdir(c) if n.startswith("inno-")]
            texto = open(logs[0], encoding="utf-8", errors="replace").read() if logs else ""
            caso("G el mensaje del ayudante llega al instalador", "no es el esperado" in texto, texto[-600:])
        if hay_clave():
            desinstalar(c)

    malos = [r for r in resultados if not r["ok"]]
    with open(os.path.join(base, "resultados.json"), "w", encoding="utf-8") as fh:
        json.dump(resultados, fh, ensure_ascii=False, indent=2)
    print("\n%d casos: %d BIEN, %d FALLA  (detalle en %s)" % (len(resultados), len(resultados) - len(malos),
                                                             len(malos), base))
    if not malos:
        shutil.rmtree(base, ignore_errors=True)
    return 1 if malos else 0


if __name__ == "__main__":
    sys.exit(main())
