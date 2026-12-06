# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Chequeos de compatibilidad de los planos (fase 6, paso 3; plan en docs/ESTADO.md > Decisiones).

Los planos son casi todos del original (swui/drawing_export.py, proj_views.py, ribbon.py, sheet_sketch.py,
feature_terms.py), que no se edita: estos chequeos los miran desde afuera y, si FreeCAD cambió, avisan (lo que
queda es lo de FreeCAD: la cinta no pasa sola a Planos, los paneles con sus textos de FreeCAD...).

  hoja_plano    (con un documento): con una hoja abierta en su ventana, la ventana se reconoce por su clase y está
                el PDF de TechDrawGui (fc_internals.check_page_view).
  textos_planos (solo en la prueba completa, el "modo de prueba" del paso 4: arma un plano de prueba, así que no
                corre en la sesión del usuario): cada panel de TechDraw que feature_terms pasa a términos SW se
                abre (editando la vista, el corte, la cota... o con su comando) y tiene los campos que se
                renombran. 10 de los 12 paneles de feature_terms; Nota (RichAnno) y Corte complejo no se dejan abrir
                desde un guion (ver la vigía, "sin_chequeo").
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui

from swui.compat import QtCore, QtWidgets
from swui.fork import fc_internals as fci

PAGE_CHECK = "hoja_plano"
PANELS_CHECK = "textos_planos"
DIAG_DOC = "FreeWorksPruebaPlanos"
WAIT_S = 4.0  # lo más que se espera a que un panel se arme
# los que se abren con un comando y algo elegido en la vista: (comando, subelemento, panel)
COMMAND_PANELS = (
    ("TechDraw_FaceCenterLine", "Face0", "TechDrawGui::TaskCenterLine"),
    ("TechDraw_SurfaceFinishSymbols", "", "TechDrawGui::TaskSurfaceFinishSymbols"),
    ("TechDraw_DecorateLine", "Edge0", "TechDrawGui::TaskLineDecor"),
)
# los que no se pueden abrir desde un guion (en 1.1.4 la Nota no abre con setEdit; el corte complejo pide un perfil)
NOT_CHECKED = ("TechDrawGui::TaskRichAnno", "TechDrawGui::TaskComplexSection")


def _pump(seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.02)
    return bool(until and until())


def _roots(root):
    mw = FreeCADGui.getMainWindow()
    out = []
    for name in (root, root.replace("::", "__")):
        out += mw.findChildren(QtWidgets.QWidget, name)
    return out


def _panel_problem(root):
    """'' si el panel está a la vista con todos los campos que se renombran; si no, qué pasó."""
    from swui.fork import native_terms as nt

    if not _pump(WAIT_S, lambda: bool(_roots(root))):
        import re

        pat = re.compile(r"^TechDrawGui(::|__)Task")
        mw = FreeCADGui.getMainWindow()
        seen = sorted({w.objectName() for w in mw.findChildren(QtWidgets.QWidget) if pat.match(w.objectName() or "")})
        return "no se abrió %s (paneles de TechDraw a la vista: %s)" % (root, ", ".join(seen) or "-")
    _pump(0.5)
    w = _roots(root)[0]
    missing = sorted(f for f in nt._field_names(root) if not w.findChildren(QtWidgets.QWidget, f))
    for name, n in nt._combo_counts(root).items():
        box = w.findChild(QtWidgets.QComboBox, name)
        if box is not None and box.count() != n:
            missing.append("%s (%d opciones; se esperaban %d)" % (name, box.count(), n))
    return "%s: faltan o cambiaron %s" % (root, ", ".join(missing)) if missing else ""


def _close_dialog():
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    _pump(0.6)


def _build(doc):
    """Pieza, hoja con plantilla y las vistas y anotaciones que se editan (como la sonda t_planos)."""
    V = FreeCAD.Vector
    body = doc.addObject("PartDesign::Body", "Cuerpo")
    box = body.newObject("PartDesign::AdditiveBox", "Caja")
    box.Length, box.Width, box.Height = 60, 40, 15
    doc.recompute()
    page = doc.addObject("TechDraw::DrawPage", "Hoja")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Plantilla")
    tdir = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
    svgs = sorted(f for f in os.listdir(tdir) if f.endswith(".svg")) if os.path.isdir(tdir) else []
    a4 = [f for f in svgs if "A4" in f and "Landscape" in f] or svgs
    if a4:
        tpl.Template = os.path.join(tdir, a4[0])
    page.Template = tpl
    group = doc.addObject("TechDraw::DrawProjGroup", "Grupo")
    page.addView(group)
    group.Source = [body]
    group.addProjection("Front")
    view = doc.addObject("TechDraw::DrawViewPart", "Vista")
    page.addView(view)
    view.Source = [body]
    view.Direction = V(0, 0, 1)
    view.X, view.Y = 200, 150
    doc.recompute()
    sec = doc.addObject("TechDraw::DrawViewSection", "Corte")
    page.addView(sec)
    sec.BaseView, sec.Source = view, [body]
    sec.SectionNormal, sec.SectionOrigin, sec.Direction = V(1, 0, 0), V(30, 20, 7), V(1, 0, 0)
    sec.XDirection = V(0, 1, 0)  # perpendicular a la dirección (si no, TechDraw no puede armar el corte)
    det = doc.addObject("TechDraw::DrawViewDetail", "Detalle")
    page.addView(det)
    det.BaseView, det.Source, det.AnchorPoint, det.Radius = view, [body], V(0, 0, 0), 10
    doc.recompute()
    _pump(1.0)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Cota")
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge0")]
    page.addView(dim)
    bal = doc.addObject("TechDraw::DrawViewBalloon", "Globo")
    bal.SourceView = view
    page.addView(bal)
    lead = doc.addObject("TechDraw::DrawLeaderLine", "Guia")
    lead.LeaderParent = view
    lead.WayPoints = [V(0, 0, 0), V(20, 20, 0)]
    page.addView(lead)
    hatch = doc.addObject("TechDraw::DrawHatch", "Rayado")
    hatch.Source = (view, ["Face0"])
    doc.recompute()
    return page, view, (group, sec, det, dim, bal, lead, hatch)


EDIT_PANELS = dict(fci.TECHDRAW_EDIT_PANELS, **{"TechDraw::DrawLeaderLine": "TechDrawGui::TaskLeaderLine",
                                                 "TechDraw::DrawHatch": "TechDrawGui::TaskHatch"})


def check_panels():
    """Chequeo "textos_planos" (prueba completa): arma un plano de prueba en un documento aparte, abre cada panel y
    lo borra al terminar. Necesita la ventana de FreeCAD."""
    if not getattr(FreeCAD, "GuiUp", False):
        return None
    if FreeCADGui.Control.activeDialog():
        return None  # con un panel abierto no se puede (y no se toca el del usuario)
    import TechDraw  # noqa: F401  (carga los tipos de TechDraw)
    import TechDrawGui  # noqa: F401

    active = FreeCAD.ActiveDocument
    doc = FreeCAD.newDocument(DIAG_DOC)
    problems = []
    try:
        page, view, objs = _build(doc)
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.getObject(page.Name).show()
        _pump(2.0)
        for obj in objs:
            gdoc.setEdit(obj.Name)
            msg = _panel_problem(EDIT_PANELS[obj.TypeId])
            if msg:
                problems.append("al editar %s: %s" % (obj.TypeId, msg))
            _close_dialog()
        for cmd, sub, root in COMMAND_PANELS:
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
            FreeCADGui.runCommand(cmd)
            msg = _panel_problem(root)
            if msg:
                problems.append("con %s: %s" % (cmd, msg))
            _close_dialog()
    except Exception:
        problems.append("se cayó armando el plano de prueba:\n" + traceback.format_exc())
    finally:
        _close_dialog()
        FreeCADGui.Selection.clearSelection()
        try:
            FreeCAD.closeDocument(doc.Name)
        except Exception:
            pass
        if active is not None and active.Name in FreeCAD.listDocuments():
            FreeCAD.setActiveDocument(active.Name)
    if problems:
        return (False, "cambiaron paneles de los planos que FreeWorks pasa a términos SW", "\n".join(problems))
    return True


def install():
    from swui.fork import compat_check

    compat_check.register(
        PAGE_CHECK, "Planos: la cinta, las vistas proyectadas y el croquis sobre la hoja",
        "la ventana de la hoja de FreeCAD (por su clase) y la exportación a PDF de TechDrawGui",
        "la cinta no pasa sola a la pestaña Planos y las herramientas del original sobre la hoja pueden no funcionar: "
        "quedan los comandos de TechDraw", check=fci.check_page_view, when="documento", warn_only=True)
    compat_check.register(
        PANELS_CHECK, "Términos de SW en los paneles de los planos",
        "los paneles de TechDraw (vista, corte, detalle, cota, globo, guía, rayado, línea de centro, acabado, "
        "decorar línea) por el nombre de su clase y de sus campos",
        "los textos de FreeCAD en esos paneles", check=check_panels, when="diagnostico", issue="#162",
        warn_only=True)
