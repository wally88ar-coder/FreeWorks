# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Barra espaciadora con algo elegido EN EL ÁRBOL (#158, visto en FreeCAD 26.3): como en SW, abre Medir de
FreeWorks y no oculta lo elegido; otra vez Espacio lo cierra. Con el teclado de verdad (QTest, que pasa por los
atajos como una tecla real), con el foco en el árbol. En 1.1.4 funciona; en 26.3 el árbol se queda con la tecla y
oculta el Cuerpo (el modo de prueba lo ve con esta prueba)."""
TIPO = "completa"
import FreeCAD  # noqa: E402
from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402


def _medir_abierto():
    from swui.fork import measure_sw
    w = measure_sw._window
    return bool(w is not None and w.isVisible())


def _arbol():
    import FreeCADGui
    from swui.compat import QtWidgets
    for t in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible():
            return t
    return None


def prueba():
    import FreeCADGui
    from PySide6.QtTest import QTest
    from swui.compat import QtCore

    doc = FreeCAD.newDocument("EspacioArbol")
    body = doc.addObject("PartDesign::Body", "Body")
    caja = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(caja)
    doc.recompute()
    bombear(800)
    mw = FreeCADGui.getMainWindow()
    mw.activateWindow()
    arbol = _arbol()
    assert arbol is not None, "no encontré el árbol"
    for cual in (body, caja):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, cual.Name)
        bombear(300)
        arbol.setFocus()
        bombear(300)
        assert not _medir_abierto()
        QTest.keyClick(arbol, QtCore.Qt.Key.Key_Space)
        bombear(800)
        visible = body.ViewObject.Visibility and caja.ViewObject.Visibility
        abierto = _medir_abierto()
        traza("  %s elegido en el árbol, Espacio: Medir %s, sigue visible %s" % (cual.Name, abierto, visible))
        assert visible, "#158: Espacio con %s elegido en el árbol lo ocultó" % cual.Name
        assert abierto, "#158: Espacio con %s elegido en el árbol no abrió Medir" % cual.Name
        QTest.keyClick(arbol, QtCore.Qt.Key.Key_Space)
        bombear(800)
        assert not _medir_abierto(), "otro Espacio no cerró Medir"
        assert body.ViewObject.Visibility, "el segundo Espacio ocultó el Cuerpo"
    FreeCAD.closeDocument(doc.Name)


from _base import ejecutar  # noqa: E402

ejecutar(globals())
