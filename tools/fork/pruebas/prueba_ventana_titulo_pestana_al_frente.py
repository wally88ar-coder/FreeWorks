# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#123 (visto el 24/11 y con el mouse el 28/11): el nombre del documento en la franja de arriba (ventana sin barra
de título, como SW) mostraba el documento ANTERIOR al cambiar de pestaña (Bloque al frente -> decía 'Placa'), y
con Editar pieza la pieza en vez del ensamblaje. Tiene que pasar, con tres documentos en pestañas: al poner cada
uno al frente, la franja dice ese (lo saca de la pestaña al frente, no del documento activo de FreeCAD, que
Editar pieza cambia; Editar pieza en sí queda sin probar acá)."""
TIPO = "completa"

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402


def _pestana(gdoc):
    import FreeCADGui
    from PySide import QtWidgets
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    vista = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
    for sub in area.subWindowList():
        if sub.isAncestorOf(vista.graphicsView()):
            return area, sub
    raise AssertionError("no encontré la pestaña de %s" % gdoc.Document.Label)


def _franja():
    from swui.fork import frameless
    lab = frameless._state["title"]
    assert lab is not None, "no está la franja con el nombre del documento (ventana sin barra de título)"
    return lab.text().replace(" *", "")


def prueba():
    import FreeCADGui
    docs = [FreeCAD.newDocument(n) for n in ("TituloConjunto", "TituloPlaca", "TituloBloque")]
    for d in docs:
        d.addObject("Part::Box", "Caja")
        d.recompute()
    yield 1000
    for vuelta in (1, 2):
        for d in (docs[2], docs[0], docs[1], docs[2]):
            area, sub = _pestana(FreeCADGui.getDocument(d.Name))
            area.setActiveSubWindow(sub)
            bombear(300)
            traza("  vuelta %d: al frente %s, franja %r" % (vuelta, d.Label, _franja()))
            assert _franja() == d.Label, "con %s al frente la franja dice %r (#123)" % (d.Label, _franja())
    # la franja sale de la pestaña al frente, no del documento activo de FreeCAD (Editar pieza lo cambia)
    from swui.fork import frameless
    for d in docs:
        area, sub = _pestana(FreeCADGui.getDocument(d.Name))
        area.setActiveSubWindow(sub)
        bombear(300)
        assert frameless.front_document().Document is d, "la pestaña al frente no es %s" % d.Label
    for d in docs:
        FreeCAD.closeDocument(d.Name)
    yield 300


from _base import ejecutar  # noqa: E402
ejecutar(globals())
