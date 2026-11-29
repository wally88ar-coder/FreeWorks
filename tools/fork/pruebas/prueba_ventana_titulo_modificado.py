# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#138 (visto con el mouse el 29/11): después de Ctrl+S la franja de arriba (ventana sin barra de título, como SW)
seguía diciendo 'Gabinete *' aunque la pestaña ya estaba limpia; la franja solo se ponía al día al cambiar de
pestaña. Tiene que pasar, sin cambiar de pestaña: al modificar el documento al frente la franja muestra ' *', al
guardarlo (como Ctrl+S) lo saca, y al volver a modificarlo lo vuelve a poner; siempre igual que la pestaña. Y con
otro documento en otra pestaña, guardar el de atrás no cambia la franja."""
TIPO = "completa"

import os  # noqa: E402

import FreeCAD  # noqa: E402

from _base import carpeta_temporal, traza  # noqa: E402
from azar_comun import bombear  # noqa: E402


def _franja():
    from swui.fork import frameless
    lab = frameless._state["title"]
    assert lab is not None, "no está la franja con el nombre del documento (ventana sin barra de título)"
    return lab.text()


def _pestana(gdoc):
    import FreeCADGui
    from PySide import QtWidgets
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    vista = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
    for sub in area.subWindowList():
        if sub.isAncestorOf(vista.graphicsView()):
            return area, sub
    raise AssertionError("no encontré la pestaña de %s" % gdoc.Document.Label)


def _igual(gdoc, que):
    bombear(400)
    texto = _franja()
    marca = bool(gdoc.Modified)
    traza("  %s: franja %r, documento modificado %s" % (que, texto, marca))
    assert texto.endswith(" *") == marca, "%s: la franja dice %r y el documento %s modificado (#138)" % (
        que, texto, "está" if marca else "no está")
    assert texto.replace(" *", "") == gdoc.Document.Label, "%s: la franja dice %r (#138)" % (que, texto)
    # y que se VEA entero: con el mouse el texto ya decía 'Gab138 *' pero la franja seguía con el ancho de
    # 'Gab138' y el ' *' quedaba cortado (#138, 29/11)
    from swui.fork import frameless
    lab = frameless._state["title"]
    assert lab.width() >= lab.sizeHint().width(), "%s: la franja mide %d px y %r necesita %d: se ve cortado (#138)" % (
        que, lab.width(), texto, lab.sizeHint().width())


def prueba():
    import FreeCADGui
    carpeta = carpeta_temporal()
    atras = FreeCAD.newDocument("TituloAtras")
    atras.addObject("Part::Box", "Caja")
    atras.recompute()
    atras.saveAs(os.path.join(carpeta, "TituloAtras.FCStd"))
    doc = FreeCAD.newDocument("TituloGuardar")
    caja = doc.addObject("Part::Box", "Caja")
    doc.recompute()
    doc.saveAs(os.path.join(carpeta, "TituloGuardar.FCStd"))
    yield 800
    gd, ga = FreeCADGui.getDocument(doc.Name), FreeCADGui.getDocument(atras.Name)
    area, sub = _pestana(gd)
    area.setActiveSubWindow(sub)
    bombear(400)
    for vuelta in (1, 2):
        caja.Length = 10 + vuelta
        doc.recompute()
        _igual(gd, "%d) modificado" % vuelta)
        if vuelta == 1:
            gd.save()  # como Ctrl+S (doc.save() no limpia la marca de la pestaña)
        else:
            FreeCADGui.runCommand("Std_Save")  # el comando de Ctrl+S (revisión)
        _igual(gd, "%d) recién guardado" % vuelta)
    # el de atrás: modificarlo y guardarlo no cambia la franja (sigue siendo la del documento al frente)
    atras.getObject("Caja").Length = 33
    atras.recompute()
    bombear(300)
    _igual(gd, "3) el de atrás modificado")
    ga.save()
    _igual(gd, "3) el de atrás guardado")
    # y la del de atrás al traerlo al frente
    atras.getObject("Caja").Length = 34
    atras.recompute()
    area, sub = _pestana(ga)
    area.setActiveSubWindow(sub)
    _igual(ga, "4) el otro al frente, modificado")
    ga.save()
    _igual(ga, "4) el otro al frente, guardado")
    # 5) un archivo que se abre (como al arrancar FreeCAD con el archivo, visto con el mouse): sin tocar sus pestañas
    for d in (doc, atras):
        FreeCADGui.getDocument(d.Name).Modified = False
        FreeCAD.closeDocument(d.Name)
    yield 500
    abierto = FreeCAD.openDocument(os.path.join(carpeta, "TituloGuardar.FCStd"))
    yield 1000
    go = FreeCADGui.getDocument(abierto.Name)
    _igual(go, "5) recién abierto")
    abierto.getObject("Caja").Length = 77
    abierto.recompute()
    _igual(go, "5) abierto y modificado")
    FreeCADGui.runCommand("Std_Save")
    _igual(go, "5) abierto y guardado")
    go.Modified = False
    FreeCAD.closeDocument(abierto.Name)
    yield 300


from _base import ejecutar  # noqa: E402
ejecutar(globals())
