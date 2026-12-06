# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Recorrido de TODOS los chequeos de compatibilidad, como los dispara el usuario (fase 6, paso 4: es lo primero
que corre el modo de prueba, swui/fork/modo_prueba.py, y su resultado clave por clave lo anota _base con
FW_CHEQUEOS). Sin simular nada: arranque; una pieza abierta (vista 3D); un croquis abierto con una línea elegida y
Mover entidades (panel de relaciones, panel en Tareas, esquina); el clic derecho en la vista y en el árbol (ancla);
los paneles de Extruir, Revolución y Hélice (textos SW); una hoja de plano a la vista; y los que solo corren en la
prueba completa (paneles de planos). En 1.1.4 todos dan "funciona" y no queda ninguno sin decidir; en otra versión,
la falla dice cuáles no y por qué."""
TIPO = "completa"

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402

V = FreeCAD.Vector


def _esperar(cc, clave, segundos=8):
    for _i in range(int(segundos * 4)):
        if cc.state(clave) is not None:
            return
        yield 250


def _cerrar():
    import FreeCADGui
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    gdoc = FreeCADGui.ActiveDocument
    if gdoc is not None and gdoc.getInEdit() is not None:
        gdoc.resetEdit()


def _hoja(doc, body):
    import os
    page = doc.addObject("TechDraw::DrawPage", "Hoja")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Plantilla")
    tdir = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
    svgs = sorted(f for f in os.listdir(tdir) if f.endswith(".svg") and "A4" in f and "Landscape" in f)
    tpl.Template = os.path.join(tdir, svgs[0])
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "Vista")
    page.addView(view)
    view.Source = [body]
    doc.recompute()
    return page


def _paso(nombre, problemas):
    """Anota un paso que se cayó (el recorrido sigue: lo que no se pudo disparar queda sin decidir)."""
    import traceback
    problemas.append("%s:\n%s" % (nombre, traceback.format_exc(limit=4)))
    traza("  %s: se cayó" % nombre)


def prueba():
    import FreeCADGui
    import Part
    import Sketcher
    from menu_comun import abrir_menu, derecho_arbol, derecho_vista, pieza
    from swui.fork import compat_check as cc
    from swui.fork import native_terms as nt

    avisos = []
    cc.notice_hook = lambda texto, clave, informe: avisos.append(clave)
    problemas = []
    for _i in range(80):
        if cc.startup_ms() is not None:
            break
        yield 250

    # 1) una pieza abierta: la vista 3D
    doc, body, _sk0, pad = pieza()
    FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    yield 600
    yield from _esperar(cc, "vista3d", 6)

    # 2) croquis abierto con una línea elegida, y Mover entidades
    try:
        sk = body.newObject("Sketcher::SketchObject", "CroquisPrueba")
        sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
        sk.MapMode = "FlatFace"
        sk.addGeometry(Part.LineSegment(V(10, 10, 0), V(40, 10, 0)))
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.setEdit(sk.Name)
        yield 2000
        FreeCADGui.Selection.clearSelection()
        bombear(200)
        FreeCADGui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        bombear(900)
        yield 600
        try:
            FreeCADGui.runCommand("SWUI_SketchMove")
            yield 800
            from swui.fork import sketch_entities as se
            p = se.active_panel()
            if p is not None:
                p.close()
            yield 500
        except Exception:
            _paso("Mover entidades", problemas)
        gdoc.resetEdit()
        yield 1200
    except Exception:
        _paso("croquis", problemas)
        _cerrar()

    # 3) clic derecho: en la vista (vacío) y en el árbol sobre una operación
    try:
        bb = pad.Shape.BoundBox
        FreeCADGui.Selection.clearSelection()
        abrir_menu(derecho_vista(V(bb.XMax + 400, bb.YMax + 400, -300)))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, body.Name, pad.Name + ".")
        yield 200
        abrir_menu(derecho_arbol(pad.Label))
        yield 300
    except Exception:
        _paso("clic derecho", problemas)

    # 4) paneles de operaciones (textos SW): Extruir, Revolución, Hélice; el primero que falle queda en falla
    try:
        skr = body.newObject("Sketcher::SketchObject", "CroquisRev")
        skr.AttachmentSupport = [(body.Origin.OriginFeatures[4], "")]
        skr.MapMode = "FlatFace"
        pts = [V(70, 0, 0), V(90, 0, 0), V(90, 30, 0), V(70, 30, 0)]
        for i in range(4):
            skr.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
        for i in range(4):
            skr.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
        rev = body.newObject("PartDesign::Revolution", "Revolucion")
        rev.Profile = skr
        rev.ReferenceAxis = (skr, ["V_Axis"])
        rev.Angle = 90
        body2 = doc.addObject("PartDesign::Body", "Body2")
        skh = body2.newObject("Sketcher::SketchObject", "CroquisHelice")
        skh.AttachmentSupport = [(body2.Origin.OriginFeatures[4], "")]
        skh.MapMode = "FlatFace"
        skh.addGeometry(Part.Circle(V(150, 5, 0), V(0, 0, 1), 3))
        helice = body2.newObject("PartDesign::AdditiveHelix", "Helice")
        helice.Profile = skh
        helice.ReferenceAxis = (skh, ["V_Axis"])
        helice.Pitch = 10
        helice.Height = 30
        doc.recompute()
        for obj in (pad, rev, helice):
            cc.reset(nt.CHECK)
            nt._seen.update(obj=None)
            FreeCADGui.getDocument(doc.Name).setEdit(obj.Name)
            yield from _esperar(cc, nt.CHECK)
            yield 600
            _cerrar()
            yield 400
            if cc.state(nt.CHECK) == cc.FAIL:
                traza("  textos de paneles: falla en %s" % obj.TypeId)
                break
    except Exception:
        _paso("paneles de operaciones", problemas)
        _cerrar()

    # 5) una hoja de plano a la vista
    try:
        page = _hoja(doc, body)
        FreeCADGui.getDocument(doc.Name).getObject(page.Name).show()
        yield 1500
        from swui.fork import compat_planos as cp
        yield from _esperar(cc, cp.PAGE_CHECK, 10)
    except Exception:
        _paso("hoja de plano", problemas)

    # 6) los que todavía no decidieron y se pueden correr directo (también los de la prueba completa)
    for clave, e in sorted(cc.registered().items()):
        if e["state"] is None and e["check"] is not None and e["when"] in ("arranque", "documento", "diagnostico"):
            try:
                cc.run(clave)
            except Exception:
                _paso("chequeo " + clave, problemas)
        yield 100

    todos = cc.registered()
    malos = ["%s: %s (%s) %s" % (k, e["state"], e["reason"], str(e["detail"])[-300:])
             for k, e in sorted(todos.items()) if e["state"] in (cc.FAIL, cc.ERROR)]
    sin = sorted(k for k, e in todos.items() if e["state"] is None and e["check"] is not None)
    traza("  chequeos: %d funcionan, %d con problemas, sin decidir: %s" % (
        sum(1 for e in todos.values() if e["state"] == cc.OK), len(malos), ", ".join(sin) or "ninguno"))
    assert not problemas, "pasos que se cayeron:\n" + "\n".join(problemas)
    assert not malos, "chequeos que no funcionan:\n" + "\n".join(malos)
    assert not sin, "chequeos que quedaron sin decidir: %s" % sin
    assert not avisos, "avisos: %s" % avisos


from _base import ejecutar  # noqa: E402
ejecutar(globals())
