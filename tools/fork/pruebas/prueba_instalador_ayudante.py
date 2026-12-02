# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Instalador con un clic (01/12), el ayudante que instala desde los archivos ya bajados
(tools/fork/instalador/instalar_freeworks.py), sin internet y en carpetas aparte:
- PC limpia: SheetMetal en Mod/sheetmetal, networkx en AdditionalPythonPackages/py311, FreeWorks en Mod/FreeWorks
  (los nombres que usa el Administrador de complementos), y el registro dice qué puso;
- otra vez: no duplica nada, actualiza FreeWorks y el registro no olvida lo de la primera vez (ni que FreeCAD
  lo puso el instalador);
- SheetMetal que ya tenía el usuario (con otro nombre de carpeta): no se toca ni se saca al desinstalar;
- manifest.json del Administrador: si existe, se le agrega SheetMetal (y se saca al desinstalar); si no, no se crea;
- copia de desarrollo de FreeWorks (otra carpeta, o Mod/FreeWorks con .git): no se toca, avisa, no instala otra;
- huella distinta, zip dañado, zip que no es el esperado o con rutas "..": error en castellano y NADA instalado;
- desinstalar saca solo lo que puso; la línea de comandos devuelve 0 / 2 y deja el JSON que lee el instalador."""

import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import zipfile  # noqa: E402

from _base import carpeta_temporal  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(AQUI, "..", "instalador")))
import instalar_freeworks as ins  # noqa: E402

PKG = '<?xml version="1.0"?>\n<package format="1" xmlns="https://wiki.freecad.org/Package_Metadata">\n' \
      '  <name>%s</name>\n  <version>%s</version>\n</package>\n'


def hacer_zip(ruta, archivos):
    with zipfile.ZipFile(ruta, "w") as z:
        for nombre, texto in archivos.items():
            z.writestr(nombre, texto)
    return ruta


def preparar(base):
    """Los tres archivos como los baja el instalador (zips de GitHub con carpeta raíz; rueda de Python sin ella)."""
    os.makedirs(base, exist_ok=True)
    sm = hacer_zip(os.path.join(base, "sheetmetal.zip"), {
        "FreeCAD_SheetMetal-abc/package.xml": PKG % ("SheetMetal Workbench", "0.8.27"),
        "FreeCAD_SheetMetal-abc/InitGui.py": "# sm\n"})
    nx = hacer_zip(os.path.join(base, "networkx.whl"), {
        "networkx/__init__.py": "__version__ = '3.6.1'\n",
        "networkx-3.6.1.dist-info/METADATA": "Name: networkx\n"})
    fw = hacer_zip(os.path.join(base, "freeworks.zip"), {
        "FreeWorks-release/package.xml": PKG % ("FreeWorks", "0.13.0"),
        "FreeWorks-release/InitGui.py": "# fw 0.13\n"})
    return sm, nx, fw


def huellas(sm, nx):
    return {"sheetmetal": ins.huella(sm), "networkx": ins.huella(nx)}


def nuevo_mod(base, nombre):
    mod = os.path.join(base, nombre, "FreeCAD", "v1-1", "Mod")
    os.makedirs(mod)
    return mod


def contenido(mod):
    paquetes = ins.carpeta_paquetes(mod)
    return (sorted(os.listdir(mod)), sorted(os.listdir(paquetes)) if os.path.isdir(paquetes) else [])


def prueba():
    base = carpeta_temporal()
    sm, nx, fw = preparar(os.path.join(base, "bajadas"))
    h = huellas(sm, nx)

    # --- PC limpia
    mod = nuevo_mod(base, "limpia")
    reg = os.path.join(base, "limpia", "app", "registro.json")
    fc = {"nuestro": True, "carpeta": "X", "desinstalador": "X\\Uninstall-FreeCAD.exe"}
    r = ins.instalar(mod, reg, sm, nx, fw, h, fc)
    assert r["hecho"] == ["SheetMetal", "networkx", "FreeWorks"] and not r["avisos"], r
    assert ins.nombre_paquete(os.path.join(mod, "sheetmetal")) == "SheetMetal Workbench"
    assert ins.nombre_paquete(os.path.join(mod, "FreeWorks")) == "FreeWorks"
    paquetes = ins.carpeta_paquetes(mod)
    assert paquetes == os.path.normpath(os.path.join(mod, "..", "AdditionalPythonPackages",
                                                     "py%d%d" % sys.version_info[:2]))
    assert os.path.isfile(os.path.join(paquetes, "networkx", "__init__.py"))
    assert not os.path.exists(os.path.join(mod, "manifest.json")), "no tenía que crear el manifest"
    with open(reg, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["instalado"]["sheetmetal"] is True and d["instalado"]["freeworks"] is True
    assert sorted(d["instalado"]["networkx"]) == ["networkx", "networkx-3.6.1.dist-info"], d
    assert d["freecad"]["nuestro"] is True and d["mod"] == os.path.normpath(mod)
    assert not [n for n in os.listdir(mod) if "backup" in n.lower() or ".anterior-" in n], os.listdir(mod)

    # --- otra vez, con una versión nueva de FreeWorks: nada duplicado, FreeWorks al día, el registro no olvida
    fw2 = hacer_zip(os.path.join(base, "bajadas", "freeworks2.zip"), {
        "FreeWorks-release/package.xml": PKG % ("FreeWorks", "0.14.0"),
        "FreeWorks-release/InitGui.py": "# fw 0.14\n"})
    antes = contenido(mod)
    r = ins.instalar(mod, reg, sm, nx, fw2, h, {"nuestro": False, "carpeta": "X", "desinstalador": "X"})
    assert r["hecho"] == ["FreeWorks (actualizado)"] and r["avisos"] == [], r  # lo suyo no es "ya estaba"
    assert contenido(mod) == antes, (antes, contenido(mod))
    with open(os.path.join(mod, "FreeWorks", "package.xml"), encoding="utf-8") as fh:
        assert "0.14.0" in fh.read()
    with open(reg, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["instalado"]["sheetmetal"] is True and d["instalado"]["networkx"], d
    assert d["freecad"]["nuestro"] is True, "olvidó que FreeCAD lo puso el instalador"

    # --- desinstalar: saca lo suyo
    r = ins.desinstalar(reg)
    assert sorted(r["sacado"]) == ["FreeWorks", "SheetMetal", "networkx"], r
    assert os.listdir(mod) == [] and os.listdir(paquetes) == [], (os.listdir(mod), os.listdir(paquetes))

    # --- SheetMetal propio del usuario (clonado a mano, otro nombre) + manifest del Administrador existente
    mod = nuevo_mod(base, "con_sheetmetal")
    reg = os.path.join(base, "con_sheetmetal", "registro.json")
    propio = os.path.join(mod, "FreeCAD_SheetMetal")
    os.makedirs(propio)
    with open(os.path.join(propio, "package.xml"), "w", encoding="utf-8") as fh:
        fh.write(PKG % ("SheetMetal Workbench", "0.8.0"))
    with open(os.path.join(mod, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"otro": {"addon_id": "otro"}}, fh)
    r = ins.instalar(mod, reg, sm, nx, fw, h)
    assert "SheetMetal" not in r["hecho"] and any("SheetMetal ya estaba" in a for a in r["avisos"]), r
    with open(os.path.join(mod, "manifest.json"), encoding="utf-8") as fh:
        assert list(json.load(fh)) == ["otro"], "anotó un SheetMetal que no puso"
    ins.desinstalar(reg)
    assert os.path.isdir(propio), "sacó el SheetMetal del usuario"

    # --- manifest existente sin SheetMetal: se anota y se saca al desinstalar
    mod = nuevo_mod(base, "con_manifest")
    reg = os.path.join(base, "con_manifest", "registro.json")
    with open(os.path.join(mod, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"otro": {"addon_id": "otro"}}, fh)
    ins.instalar(mod, reg, sm, nx, fw, h, {"nuestro": False, "version": "1.1.4"})
    with open(os.path.join(mod, "manifest.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    assert m["sheetmetal"]["addon_id"] == "sheetmetal" and m["sheetmetal"]["freecad_version"] == ["1", "1", "4"], m
    ins.desinstalar(reg)
    with open(os.path.join(mod, "manifest.json"), encoding="utf-8") as fh:
        assert list(json.load(fh)) == ["otro"]

    # --- copias de desarrollo: no se tocan ni se instala otra
    for nombre, con_git in (("LikeSolidWorks-UI", False), ("FreeWorks", True)):
        mod = nuevo_mod(base, "desarrollo_" + nombre)
        reg = os.path.join(base, "desarrollo_" + nombre, "registro.json")
        dev = os.path.join(mod, nombre)
        os.makedirs(dev)
        with open(os.path.join(dev, "package.xml"), "w", encoding="utf-8") as fh:
            fh.write(PKG % ("FreeWorks", "0.12.0"))
        if con_git:
            os.makedirs(os.path.join(dev, ".git"))
        r = ins.instalar(mod, reg, sm, nx, fw, h)
        assert not any(x.startswith("FreeWorks") for x in r["hecho"]), r
        assert any("desarrollo" in a for a in r["avisos"]), r
        assert sorted(os.listdir(mod)) == sorted([nombre, "sheetmetal"]), os.listdir(mod)
        with open(os.path.join(dev, "package.xml"), encoding="utf-8") as fh:
            assert "0.12.0" in fh.read(), "tocó la copia de desarrollo"
        ins.desinstalar(reg)
        assert os.listdir(mod) == [nombre], "desinstalar tocó la copia de desarrollo"

    # --- archivos malos: error en castellano y nada instalado
    malos = os.path.join(base, "malos")
    os.makedirs(malos)
    danado = os.path.join(malos, "danado.zip")
    with open(danado, "wb") as fh:
        fh.write(b"PK\x03\x04 esto no es un zip")
    raro = hacer_zip(os.path.join(malos, "raro.zip"), {"FreeWorks-release/package.xml": PKG % ("FreeWorks", "1"),
                                                       "../../afuera.txt": "x"})
    otro = hacer_zip(os.path.join(malos, "otro.zip"), {"Otra-cosa/leeme.txt": "x"})
    casos = [
        ("huella de SheetMetal", (sm, nx, fw, {"sheetmetal": "0" * 64, "networkx": h["networkx"]}), "no coincide"),
        ("FreeWorks dañado", (sm, nx, danado, h), "dañado"),
        ("FreeWorks con '..'", (sm, nx, raro, h), "rutas raras"),
        ("FreeWorks que no es", (sm, nx, otro, h), "no es el esperado"),
        ("networkx que no es", (sm, otro, fw, {"sheetmetal": h["sheetmetal"]}), "no es el esperado"),
        ("falta un archivo", (sm, nx, os.path.join(malos, "no-existe.zip"), h), "Falta"),
    ]
    for i, (que, (a, b, c, hh), texto) in enumerate(casos):
        mod = nuevo_mod(base, "malo%d" % i)
        reg = os.path.join(base, "malo%d" % i, "registro.json")
        try:
            ins.instalar(mod, reg, a, b, c, hh)
            raise AssertionError("instaló igual: " + que)
        except ins.ErrorInstalacion as e:
            assert texto in str(e), (que, str(e))
        assert contenido(mod) == ([], []), (que, contenido(mod))
    assert not os.path.exists(os.path.join(base, "afuera.txt"))

    # --- línea de comandos (lo que corre el instalador)
    mod = nuevo_mod(base, "linea")
    reg = os.path.join(base, "linea", "registro.json")
    salida = os.path.join(base, "linea", "resultado.json")
    fuentes = os.path.join(base, "linea", "fuentes.json")
    with open(fuentes, "w", encoding="utf-8") as fh:
        json.dump({"sheetmetal": {"sha256": h["sheetmetal"]}, "networkx": {"sha256": h["networkx"]}}, fh)
    args = ["instalar", "--mod", mod, "--registro", reg, "--sheetmetal", sm, "--networkx", nx, "--freeworks", fw,
            "--fuentes", fuentes, "--freecad-nuestro", "1", "--freecad-carpeta", "C:\\FC", "--salida", salida]
    assert ins.main(args) == 0
    with open(salida, encoding="utf-8") as fh:
        assert json.load(fh)["ok"] is True
    with open(reg, encoding="utf-8") as fh:
        assert json.load(fh)["freecad"] == {"nuestro": True, "carpeta": "C:\\FC", "desinstalador": ""}
    assert ins.main(["desinstalar", "--registro", reg, "--salida", salida]) == 0
    assert os.listdir(mod) == []
    mal = list(args)
    mal[mal.index("--freeworks") + 1] = danado
    assert ins.main(mal) == ins.COD_ERROR
    with open(salida, encoding="utf-8") as fh:
        res = json.load(fh)
    assert res["ok"] is False and "dañado" in res["error"], res
    with open(salida + ".txt", encoding="mbcs") as fh:  # lo que lee el instalador (página de códigos de Windows)
        assert "dañado" in fh.read()

    # --- revisión del 01/12 (agente revisor) ---
    # falla a mitad (FreeWorks con package.xml de otro: pasa la revisión previa, falla al ponerlo): no queda nada
    mod = nuevo_mod(base, "a_mitad")
    reg = os.path.join(base, "a_mitad", "registro.json")
    ajeno = hacer_zip(os.path.join(malos, "ajeno.zip"), {"Otro-main/package.xml": PKG % ("Otro", "1")})
    try:
        ins.instalar(mod, reg, sm, nx, ajeno, h)
        raise AssertionError("instaló un FreeWorks que no es")
    except ins.ErrorInstalacion:
        pass
    assert contenido(mod) == ([], []), contenido(mod)
    assert not os.path.exists(reg), "anotó en el registro algo que sacó"
    assert sorted(os.listdir(os.path.dirname(mod))) == ["AdditionalPythonPackages", "Mod"], \
        os.listdir(os.path.dirname(mod))  # ni temporales al lado de Mod
    # al reemplazar FreeWorks, nada queda adentro de Mod (FreeCAD cargaría dos), y un resto viejo no confunde
    mod = nuevo_mod(base, "reemplazo")
    reg = os.path.join(base, "reemplazo", "registro.json")
    resto = os.path.join(mod, "FreeWorks.anterior-20261201")
    os.makedirs(resto)
    with open(os.path.join(resto, "package.xml"), "w", encoding="utf-8") as fh:
        fh.write(PKG % ("FreeWorks", "0.11.0"))
    ins.instalar(mod, reg, sm, nx, fw, h)
    r = ins.instalar(mod, reg, sm, nx, fw2, h)
    assert r["hecho"] == ["FreeWorks (actualizado)"], r
    assert sorted(os.listdir(mod)) == ["FreeWorks", "FreeWorks.anterior-20261201", "sheetmetal"], os.listdir(mod)
    assert sorted(os.listdir(os.path.dirname(mod))) == ["AdditionalPythonPackages", "Mod"], \
        os.listdir(os.path.dirname(mod))
    # manifest roto: no frena ni se toca
    mod = nuevo_mod(base, "manifest_roto")
    with open(os.path.join(mod, "manifest.json"), "w", encoding="utf-8") as fh:
        fh.write("{roto")
    r = ins.instalar(mod, os.path.join(base, "manifest_roto", "registro.json"), sm, nx, fw, h)
    assert "SheetMetal" in r["hecho"]
    with open(os.path.join(mod, "manifest.json"), encoding="utf-8") as fh:
        assert fh.read() == "{roto"
    # lo ajeno en Mod y en la carpeta de paquetes sobrevive a instalar y desinstalar; networkx queda si queda un
    # SheetMetal del usuario que lo usa
    mod = nuevo_mod(base, "ajeno")
    reg = os.path.join(base, "ajeno", "registro.json")
    os.makedirs(os.path.join(mod, "OtroBanco"))
    paquetes = ins.carpeta_paquetes(mod)
    os.makedirs(os.path.join(paquetes, "otra_lib"))
    ins.instalar(mod, reg, sm, nx, fw, h)
    propio = os.path.join(mod, "SheetMetal-del-usuario")  # aparece después (lo instaló el usuario)
    os.makedirs(propio)
    with open(os.path.join(propio, "package.xml"), "w", encoding="utf-8") as fh:
        fh.write(PKG % ("SheetMetal Workbench", "0.9"))
    r = ins.desinstalar(reg)
    assert "networkx" not in r["sacado"] and r["avisos"], r
    assert sorted(os.listdir(mod)) == ["OtroBanco", "SheetMetal-del-usuario"], os.listdir(mod)
    assert sorted(os.listdir(paquetes)) == ["networkx", "networkx-3.6.1.dist-info", "otra_lib"], os.listdir(paquetes)
    # registros que faltan, rotos o tocados a mano: no se saca nada
    victima = os.path.join(base, "victima")
    os.makedirs(os.path.join(victima, "FreeWorks"))
    os.makedirs(os.path.join(victima, "sheetmetal"))
    for i, contenido_reg in enumerate((None, "{roto", json.dumps({"mod": victima, "instalado": {
            "freeworks": True, "sheetmetal": True, "networkx": ["..", "/x", "C:\\Windows"]}}),
            json.dumps({"mod": 5, "instalado": []}))):
        reg = os.path.join(base, "reg_raro%d.json" % i)
        if contenido_reg is not None:
            with open(reg, "w", encoding="utf-8") as fh:
                fh.write(contenido_reg)
        r = ins.desinstalar(reg)
        assert r["sacado"] == [], (i, r)
    assert sorted(os.listdir(victima)) == ["FreeWorks", "sheetmetal"], "borró fuera de una carpeta Mod"
    # rutas con espacios y tildes, por la línea de comandos
    mod = nuevo_mod(base, "José Núñez con espacios")
    reg = os.path.join(base, "José Núñez con espacios", "app", "registro.json")
    args = ["instalar", "--mod", mod, "--registro", reg, "--sheetmetal", sm, "--networkx", nx, "--freeworks", fw,
            "--salida", os.path.join(base, "José Núñez con espacios", "resultado.json")]
    assert ins.main(args) == 0
    assert sorted(os.listdir(mod)) == ["FreeWorks", "sheetmetal"]
    import configparser
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(os.path.splitext(reg)[0] + ".ini", encoding="utf-16")
    assert ini["registro"]["mod"] == os.path.normpath(mod) and ini["registro"]["freeworks"] == "1", dict(ini["registro"])
    assert ini["registro"]["networkx"] == "networkx|networkx-3.6.1.dist-info", dict(ini["registro"])
    assert ins.main(["desinstalar", "--registro", reg]) == 0 and os.listdir(mod) == []

    # --- casos del agente atacante (01/12) ---
    def escribir(ruta, texto):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)

    # desinstalar dos veces: lo que el usuario puso después no se toca
    mod = nuevo_mod(base, "dos_veces")
    reg = os.path.join(base, "dos_veces", "registro.json")
    ins.instalar(mod, reg, sm, nx, fw, h)
    ins.desinstalar(reg)
    escribir(os.path.join(mod, "FreeWorks", "package.xml"), PKG % ("FreeWorks", "0.20"))
    escribir(os.path.join(mod, "sheetmetal", "package.xml"), PKG % ("SheetMetal Workbench", "0.9"))
    paquetes = ins.carpeta_paquetes(mod)
    escribir(os.path.join(paquetes, "networkx", "__init__.py"), "# del usuario\n")
    r = ins.desinstalar(reg)
    assert r["sacado"] == [], r
    assert sorted(os.listdir(mod)) == ["FreeWorks", "sheetmetal"] and os.listdir(paquetes) == ["networkx"]

    # lo que el usuario cambió por algo suyo (sin el package.xml de lo instalado) no se borra
    mod = nuevo_mod(base, "cambiado")
    reg = os.path.join(base, "cambiado", "registro.json")
    ins.instalar(mod, reg, sm, nx, fw, h)
    for n in ("FreeWorks", "sheetmetal"):
        shutil.rmtree(os.path.join(mod, n))
        escribir(os.path.join(mod, n, "mio.txt"), "mío")
    r = ins.desinstalar(reg)
    assert "FreeWorks" not in r["sacado"] and "SheetMetal" not in r["sacado"], r
    assert all(os.path.isfile(os.path.join(mod, n, "mio.txt")) for n in ("FreeWorks", "sheetmetal"))

    # solo lectura: se saca igual; un archivo abierto: se avisa y no se cuenta como sacado
    mod = nuevo_mod(base, "trabado")
    reg = os.path.join(base, "trabado", "registro.json")
    ins.instalar(mod, reg, sm, nx, fw, h)
    os.chmod(os.path.join(mod, "sheetmetal", "InitGui.py"), 0o444)
    abierto = open(os.path.join(mod, "FreeWorks", "InitGui.py"), "rb")
    try:
        r = ins.desinstalar(reg)
    finally:
        abierto.close()
    assert "SheetMetal" in r["sacado"] and not os.path.exists(os.path.join(mod, "sheetmetal")), r
    assert "FreeWorks" not in r["sacado"] and any("No se pudo sacar FreeWorks" in a for a in r["avisos"]), r
    assert not os.path.exists(os.path.join(os.path.dirname(mod), ins.TEMPORAL))

    # una carpeta FreeWorks del usuario que no es FreeWorks: no se reemplaza (ni se pierde lo suyo)
    mod = nuevo_mod(base, "carpeta_ajena")
    escribir(os.path.join(mod, "FreeWorks", "trabajo.py"), "# mío\n")
    r = ins.instalar(mod, os.path.join(base, "carpeta_ajena", "registro.json"), sm, nx, fw, h)
    assert not any(x.startswith("FreeWorks") for x in r["hecho"]) and any("no es una instalación" in a
                                                                            for a in r["avisos"]), r
    assert os.listdir(os.path.join(mod, "FreeWorks")) == ["trabajo.py"]

    # huella vacía o mal escrita: no se instala
    for mala in ("", "abc", None):
        mod = nuevo_mod(base, "huella_%r" % (mala,))
        try:
            ins.instalar(mod, os.path.join(os.path.dirname(mod), "r.json"), sm, nx, fw,
                         {"sheetmetal": mala, "networkx": h["networkx"]})
            raise AssertionError("instaló con la huella %r" % (mala,))
        except ins.ErrorInstalacion:
            pass
        assert contenido(mod) == ([], []), mala

    # dist-info de networkx del usuario y renglón de SheetMetal que ya estaba en el manifest: no se pisan ni se sacan
    mod = nuevo_mod(base, "previos")
    reg = os.path.join(base, "previos", "registro.json")
    paquetes = ins.carpeta_paquetes(mod)
    escribir(os.path.join(paquetes, "networkx-3.6.1.dist-info", "METADATA"), "del usuario")
    escribir(os.path.join(mod, "manifest.json"), json.dumps({"sheetmetal": {"addon_id": "sheetmetal", "suyo": 1}}))
    ins.instalar(mod, reg, sm, nx, fw, h)
    with open(os.path.join(paquetes, "networkx-3.6.1.dist-info", "METADATA"), encoding="utf-8") as fh:
        assert fh.read() == "del usuario"
    ins.desinstalar(reg)
    assert os.listdir(paquetes) == ["networkx-3.6.1.dist-info"], os.listdir(paquetes)
    with open(os.path.join(mod, "manifest.json"), encoding="utf-8") as fh:
        assert json.load(fh)["sheetmetal"]["suyo"] == 1

    # <name> comentado: no confunde
    comentado = '<?xml version="1.0"?>\n<package>\n<!-- <name>Otro</name> -->\n<name>FreeWorks</name>\n</package>\n'
    fw_com = hacer_zip(os.path.join(malos, "fw_com.zip"), {"FreeWorks-release/package.xml": comentado})
    mod = nuevo_mod(base, "comentado")
    escribir(os.path.join(mod, "Copia-dev", "package.xml"), comentado)
    r = ins.instalar(mod, os.path.join(base, "comentado", "r.json"), sm, nx, fw_com, h)
    assert any("desarrollo" in a for a in r["avisos"]) and "FreeWorks" not in os.listdir(mod), r

    # zip de GitHub con algo suelto en la raíz, o dos raíces: no es el esperado
    for nombre, archivos in (("suelto", {"FreeWorks-release/package.xml": PKG % ("FreeWorks", "1"), "suelto.txt": "x"}),
                             ("dos", {"FreeWorks-release/package.xml": PKG % ("FreeWorks", "1"),
                                      "Otra/package.xml": PKG % ("FreeWorks", "1")})):
        z = hacer_zip(os.path.join(malos, nombre + ".zip"), archivos)
        mod = nuevo_mod(base, "raiz_" + nombre)
        try:
            ins.instalar(mod, os.path.join(base, "raiz_" + nombre, "r.json"), sm, nx, z, h)
            raise AssertionError("aceptó el zip " + nombre)
        except ins.ErrorInstalacion as e:
            assert "no es el esperado" in str(e), str(e)
        assert contenido(mod) == ([], [])

    # segunda vuelta del atacante: registro tocado hacia la Mod de otra versión (con lo suyo, bien armado) o con
    # paquetes de Python ajenos en la lista de networkx: no se borra nada
    otra_mod = os.path.join(base, "otra_version", "FreeCAD", "v1-0", "Mod")
    escribir(os.path.join(otra_mod, "FreeWorks", "package.xml"), PKG % ("FreeWorks", "0.10"))
    escribir(os.path.join(otra_mod, "sheetmetal", "package.xml"), PKG % ("SheetMetal Workbench", "0.8"))
    reg = os.path.join(base, "tocado.json")
    escribir(reg, json.dumps({"mod": otra_mod, "instalado": {"freeworks": True, "sheetmetal": True,
                                                              "networkx": ["networkx"]}}))
    assert ins.desinstalar(reg)["sacado"] == [] and sorted(os.listdir(otra_mod)) == ["FreeWorks", "sheetmetal"]
    mod = nuevo_mod(base, "paquetes_ajenos")
    paquetes = ins.carpeta_paquetes(mod)
    for n in ("numpy", "nx", "networkx_extra", "networkx-2.8.dist-info"):
        os.makedirs(os.path.join(paquetes, n))
    escribir(os.path.join(paquetes, "otro.pth"), "x")
    escribir(reg, json.dumps({"mod": mod, "instalado": {"networkx": ["numpy", "nx", "networkx_extra", "otro.pth",
                                                                     "networkx-2.8.dist-info", "sitecustomize.py"]}}))
    ins.desinstalar(reg)
    # solo lo que tiene forma de networkx (networkx, networkx-N.dist-info) se acepta de la lista
    assert sorted(os.listdir(paquetes)) == ["networkx_extra", "numpy", "nx", "otro.pth"], os.listdir(paquetes)
    # registro guardado con BOM: se lee; lo que no se pudo sacar queda anotado y sale en la corrida siguiente
    mod = nuevo_mod(base, "bom")
    reg = os.path.join(base, "bom", "registro.json")
    ins.instalar(mod, reg, sm, nx, fw, h)
    with open(reg, encoding="utf-8") as fh:
        texto = fh.read()
    with open(reg, "w", encoding="utf-8-sig") as fh:
        fh.write(texto)
    abierto = open(os.path.join(mod, "FreeWorks", "InitGui.py"), "rb")
    try:
        r = ins.desinstalar(reg)
    finally:
        abierto.close()
    assert "SheetMetal" in r["sacado"] and "FreeWorks" not in r["sacado"], r
    r = ins.desinstalar(reg)
    assert r["sacado"] == ["FreeWorks"] and os.listdir(mod) == [], (r, os.listdir(mod))

    # una carpeta que no es Mod: no se instala ahí
    otra = os.path.join(base, "Documentos")
    os.makedirs(otra)
    try:
        ins.instalar(otra, os.path.join(base, "r_doc.json"), sm, nx, fw, h)
        raise AssertionError("instaló en una carpeta que no es Mod")
    except ins.ErrorInstalacion:
        pass
    assert os.listdir(otra) == [] and not os.path.exists(os.path.join(base, "AdditionalPythonPackages"))
    shutil.rmtree(base, ignore_errors=True)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
