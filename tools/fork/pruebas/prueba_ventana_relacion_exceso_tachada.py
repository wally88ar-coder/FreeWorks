# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#134 (visto con el mouse el 28/11): una Relación de posición que choca, aceptada con "definir en exceso",
queda suprimida y se ve tachada en el árbol; después de Ctrl+Z y Ctrl+Y vuelve suprimida (bien) pero ya no se
veía tachada. Tiene que pasar (ensamblaje de las reglas: Placa fija y Bloque): cada relación del árbol se ve
tachada si y solo si está suprimida, después de aceptarla, de Ctrl+Z y de Ctrl+Y (y de otro Ctrl+Z / Ctrl+Y)."""
TIPO = "completa"

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402


def _relacion(m, tipo, cara_placa, cara_bloque, respuesta):
    from casos_ensamblaje import Relacion
    from swui.fork import mates_sw, panel_guard
    caso = Relacion()
    caso.doc, caso.asm, caso.comps = m.doc, m.asm, m.comps
    yield from caso.abrir(None)
    p = panel_guard.open_panel()
    p.set_key(tipo)
    yield 300
    caso.elegir_en(m.comps[0], cara_placa)
    yield 500
    caso.elegir_en(m.comps[1], cara_bloque)
    yield 1500
    mates_sw.ask_overdefined = lambda: respuesta
    assert p.accept(), "no aceptó la relación"
    yield 800


def _renglones(doc):
    """{nombre de la relación: [tachado de cada renglón del árbol que la muestra]} (los de FreeCAD)."""
    import FreeCADGui
    from PySide import QtWidgets
    from swui.fork import mates_sw
    juntas = {j.Label: j for j in mates_sw.joints_of(doc.getObject(_ASM[0])) if not hasattr(j, "ObjectToGround")}
    out = {}
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        it = QtWidgets.QTreeWidgetItemIterator(tree)
        while it.value():
            item = it.value()
            if item.text(0) in juntas:
                out.setdefault(item.text(0), []).append(item.font(0).strikeOut())
            it += 1
    return juntas, out


def _comprobar(m, que):
    m.doc.recompute()
    bombear(800)
    juntas, vistas = _renglones(m.doc)
    traza("  %s: %s" % (que, {k: (juntas[k].Suppressed, v) for k, v in vistas.items()}))
    for label, j in juntas.items():
        try:
            ext = (j.hasExtension("App::SuppressibleExtensionPython"),
                   j.ViewObject.hasExtension("Gui::ViewProviderSuppressibleExtensionPython"))
        except Exception as exc:
            ext = repr(exc)
        traza("    %s: extensiones (objeto, vista) %s" % (label, ext))
    for label, j in juntas.items():
        assert label in vistas, "%s: %s no está en el árbol" % (que, label)
        for tachada in vistas[label]:
            assert tachada == bool(j.Suppressed), "%s: %s %s, pero se ve %s (#134)" % (
                que, label, "suprimida" if j.Suppressed else "activa", "tachada" if tachada else "sin tachar")


_ASM = []


def prueba():
    from mono_entornos import Ensamblaje
    from reglas_paneles import ctrl_y, ctrl_z
    from swui.fork import mates_sw
    original = mates_sw.ask_overdefined
    try:
        m = Ensamblaje()
        _ASM[:] = [m.asm.Name]
        yield from _relacion(m, "coincident", "Face6", "Face5", "error")  # abajo del Bloque sobre la Placa
        _comprobar(m, "1) compatible")
        yield from _relacion(m, "coincident", "Face5", "Face6", "error")  # la que choca: definir en exceso
        nueva = mates_sw.joints_of(m.asm)[-1]
        assert nueva.Suppressed, "la que choca no quedó suprimida"
        _comprobar(m, "2) definir en exceso")
        for vuelta in (1, 2):
            ctrl_z(m.doc)
            _comprobar(m, "3.%d) Ctrl+Z" % vuelta)
            ctrl_y(m.doc)
            _comprobar(m, "3.%d) Ctrl+Y" % vuelta)
        assert mates_sw.joints_of(m.asm)[-1].Suppressed, "después de Ctrl+Y la nueva no está suprimida"
        FreeCAD.closeDocument(m.doc.Name)
    finally:
        mates_sw.ask_overdefined = original
    yield 300


from _base import ejecutar  # noqa: E402
ejecutar(globals())
