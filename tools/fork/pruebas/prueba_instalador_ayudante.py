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
    assert r["hecho"] == ["FreeWorks (actualizado)"], r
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
    assert ins.main(mal) == 2
    with open(salida, encoding="utf-8") as fh:
        res = json.load(fh)
    assert res["ok"] is False and "dañado" in res["error"], res
    shutil.rmtree(base, ignore_errors=True)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
