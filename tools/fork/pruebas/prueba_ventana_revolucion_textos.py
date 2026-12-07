# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Con la ventana (#166, lo encontró el álbum de referencia): en los paneles de Revolución y Revolución de corte
(nativos, con los términos de SW) ningún encabezado ni texto del panel de Tareas queda en inglés (FreeCAD 1.1.4 deja
"Revolution Parameters")."""
TIPO = "completa"

import FreeCAD  # noqa: E402

from azar_comun import bombear, cinta, croquis, documento, esperar_panel  # noqa: E402

INGLES = ("Parameters", "parameters", "Revolution", "Groove", "Axis", "Angle", "Symmetric", "Reversed", "Select",
          "Type", "Preview", "Refine", "Update")


def _textos():
    from swui.compat import QtWidgets
    from swui.fork import fc_internals as fci
    tv = fci.task_view()
    assert tv is not None, "no encontré el panel de Tareas"
    out = []
    for kind in (QtWidgets.QLabel, QtWidgets.QAbstractButton, QtWidgets.QGroupBox):
        for w in tv.findChildren(kind):
            if not w.isVisible():
                continue
            t = w.title() if isinstance(w, QtWidgets.QGroupBox) else w.text()
            if t:
                out.append((w.objectName() or type(w).__name__, t))
    return out


def prueba():
    import FreeCADGui
    malos, vistos = [], 0
    for comando in ("PartDesign_Revolution", "PartDesign_Groove"):
        doc, body = documento()
        if comando == "PartDesign_Groove":
            sk0 = croquis(body, rects=[(-20, -20, 40, 40)])
            pad = body.newObject("PartDesign::Pad", "Base")
            pad.Profile = sk0
            pad.Length = 30
            doc.recompute()
        sk = croquis(body, rects=[(25, 0, 5, 5)])
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(sk)
        cinta(comando)
        assert esperar_panel(), "no se abrió el panel de %s" % comando
        bombear(1500)
        textos = _textos()
        vistos += len(textos)
        for nombre, t in textos:
            if any(p in t for p in INGLES):
                malos.append("%s: %s = %r" % (comando, nombre, t))
        FreeCADGui.Control.closeDialog()
        bombear(300)
        FreeCAD.closeDocument(doc.Name)
        bombear(300)
    assert vistos > 10, "casi no encontré textos en los paneles (%d): ¿cambió el panel de Tareas?" % vistos
    assert not malos, "textos en inglés (#166):\n" + "\n".join(sorted(set(malos)))
    yield 100


from _base import ejecutar  # noqa: E402
ejecutar(globals())
