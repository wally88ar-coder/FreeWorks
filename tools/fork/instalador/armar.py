# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Arma el instalador con un clic de FreeWorks (Instalar-FreeWorks.exe) con Inno Setup.

Correr con el Python de FreeCAD (trae PySide6, para dibujar el ícono):
    D:/Freecad/bin/python.exe tools/fork/instalador/armar.py            -> el de verdad
    D:/Freecad/bin/python.exe tools/fork/instalador/armar.py --prueba   -> modo de prueba (todo en /CARPETA=...)

Hace:
  1. FreeWorks.ico desde resources/icons/swui_workbench.svg (el ícono del banco; no se dibuja a mano), con los
     tamaños que usa Windows (16 a 256, PNG adentro del .ico).
  2. Compila FreeWorks.iss con ISCC, pasándole fuentes.json y la versión de swui/version.py.
Inno Setup: %LOCALAPPDATA%/FreeWorks-dev/InnoSetup (6.7.4, bajado del sitio oficial el 01/12 con permiso del usuario).
Sale en %LOCALAPPDATA%/FreeWorks-dev/instalador (fuera del repositorio).
"""

import argparse
import json
import os
import re
import struct
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, "..", "..", ".."))
HERRAMIENTAS = os.path.join(os.environ.get("LOCALAPPDATA", ""), "FreeWorks-dev")
ISCC = os.path.join(HERRAMIENTAS, "InnoSetup", "ISCC.exe")
SALIDA = os.path.join(HERRAMIENTAS, "instalador")
SVG = os.path.join(RAIZ, "resources", "icons", "swui_workbench.svg")
TAMANOS = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def version():
    with open(os.path.join(RAIZ, "swui", "version.py"), encoding="utf-8") as fh:
        return re.search(r'__version__\s*=\s*"([^"]+)"', fh.read()).group(1)


def hacer_icono(destino, svg=SVG):
    """.ico con un PNG por tamaño (formato que Windows acepta desde Vista)."""
    from PySide6 import QtCore, QtGui, QtSvg

    QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    render = QtSvg.QSvgRenderer(svg)
    if not render.isValid():
        raise RuntimeError("no se pudo leer el ícono " + svg)
    imagenes = []
    for t in TAMANOS:
        img = QtGui.QImage(t, t, QtGui.QImage.Format.Format_ARGB32)
        img.fill(QtCore.Qt.GlobalColor.transparent)
        p = QtGui.QPainter(img)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        render.render(p, QtCore.QRectF(0, 0, t, t))
        p.end()
        buf = QtCore.QBuffer()
        buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        imagenes.append((t, bytes(buf.data())))
    cabecera = struct.pack("<HHH", 0, 1, len(imagenes))
    entradas, datos = b"", b""
    lugar = 6 + 16 * len(imagenes)
    for t, png in imagenes:
        lado = 0 if t >= 256 else t
        entradas += struct.pack("<BBBBHHII", lado, lado, 0, 0, 1, 32, len(png), lugar)
        datos += png
        lugar += len(png)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "wb") as fh:
        fh.write(cabecera + entradas + datos)
    return destino


def definiciones(fuentes, prueba=False, cambios=None):
    """Lo que se le pasa a ISCC (/Dnombre=valor)."""
    fc, sm, nx, fw = fuentes["freecad"], fuentes["sheetmetal"], fuentes["networkx"], fuentes["freeworks"]
    d = {
        "FWVersion": version(),
        "FCVersion": fc["version"],
        "FCSerie": ".".join(fc["version"].split(".")[:2]),
        "FCClave": fc["registro"],
        "FCUrl": fc["url"], "FCSha": fc["sha256"],
        "SMUrl": sm["url"], "SMSha": sm["sha256"],
        "NXUrl": nx["url"], "NXSha": nx["sha256"],
        "FWUrl": fw["url"],
        "Salida": "Instalar-FreeWorks-prueba" if prueba else "Instalar-FreeWorks",
        "CarpetaSalida": SALIDA,
        "Icono": os.path.join(SALIDA, "FreeWorks.ico"),
    }
    if prueba:
        d["Prueba"] = "1"
    d.update(cambios or {})
    return d


def armar(prueba=False, cambios=None, salida_nombre=None):
    """Arma el instalador y devuelve la ruta del .exe. cambios: definiciones a reemplazar (las pruebas rompen URLs)."""
    with open(os.path.join(AQUI, "fuentes.json"), encoding="utf-8") as fh:
        fuentes = json.load(fh)
    d = definiciones(fuentes, prueba, cambios)
    if salida_nombre:
        d["Salida"] = salida_nombre
    hacer_icono(d["Icono"])
    if not os.path.isfile(ISCC):
        raise RuntimeError("Falta Inno Setup en " + ISCC)
    cmd = [ISCC, "/Q"] + ["/D%s=%s" % (k, v) for k, v in d.items()] + [os.path.join(AQUI, "FreeWorks.iss")]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("ISCC falló:\n" + r.stdout[-3000:] + r.stderr[-3000:])
    exe = os.path.join(d["CarpetaSalida"], d["Salida"] + ".exe")
    if not os.path.isfile(exe):
        raise RuntimeError("ISCC no dejó " + exe)
    return exe


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--prueba", action="store_true", help="modo de prueba (todo en /CARPETA=...)")
    a = p.parse_args()
    print(armar(prueba=a.prueba))


if __name__ == "__main__":
    sys.exit(main())
