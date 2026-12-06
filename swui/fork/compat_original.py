# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Chequeos de compatibilidad de lo que el ORIGINAL (LikeSolidWorks UI) engancha a FreeCAD por dentro (fase 6, paso 3).

Los archivos del original no se editan (CLAUDE.md): sus enganches se chequean desde acá, mirando lo que usan y,
donde se puede, el resultado. Cada chequeo dice qué queda si falla; como el original no consulta estos chequeos,
los que no se pueden apagar desde afuera solo avisan (warn_only) y lo cuentan en el informe.

- "banco_al_editar" (sketch_edit.py): el original reemplaza `Show.mTempoVis.TempoVis.activateWorkbench` y
  `FreeCADGui.activateWorkbench` para que abrir un croquis o el panel de una operación no cambie de banco (FreeCAD
  pasa a Sketcher o Part Design y vuelve al cerrar). Al arrancar: siguen estando y quedaron enganchados; al
  primer croquis u operación editada: el banco siguió siendo FreeWorks.
"""

import FreeCAD
import FreeCADGui

from swui.fork import compat_check

WB_NAME = "LikeSolidWorksUIWorkbench"
WORKBENCH_CHECK = "banco_al_editar"
EDIT_WAIT_MS = 1200  # FreeCAD cambia de banco enseguida de abrir la edición: mirar un rato después
_state = {"observer": None, "pending": None}


def _workbench():
    try:
        return FreeCADGui.activeWorkbench().name()
    except Exception:
        return ""


def _check_workbench_hooks():
    from swui.fork import fc_internals as fci

    missing = []
    tempo = fci.dig(fci.internal_module("Show"), "mTempoVis.TempoVis.activateWorkbench")
    if tempo is None:
        missing.append("Show.mTempoVis.TempoVis.activateWorkbench")
    elif getattr(tempo, "_swui_original", None) is None:
        missing.append("TempoVis.activateWorkbench sin el enganche del original")
    else:
        n = fci.positional_params(tempo._swui_original)
        if n != 2:
            missing.append("TempoVis.activateWorkbench con %d parámetros (se esperaban 2)" % n)
    if getattr(getattr(FreeCADGui, "activateWorkbench", None), "_swui_original", None) is None:
        missing.append("FreeCADGui.activateWorkbench sin el enganche del original")
    if not missing:
        return True
    return (False, "FreeCAD cambió cómo pasa de banco al editar", "falta o cambió: %s" % ", ".join(missing))


def _wanted(obj):
    tid = getattr(obj, "TypeId", "")
    return tid == "Sketcher::SketchObject" or tid.startswith("PartDesign::")


def _look(doc_name, obj_name):
    """Un rato después de abrir la edición: si FreeCAD cambió de banco, el enganche del original ya no anda."""
    _state["pending"] = None
    try:
        gdoc = FreeCADGui.getDocument(doc_name)
        vp = gdoc.getInEdit() if gdoc is not None else None
        if vp is None or getattr(vp.Object, "Name", None) != obj_name:
            return  # ya se cerró: mirar en la próxima
    except Exception:
        return
    wb = _workbench()
    if wb == WB_NAME:
        _stop_watching()  # anduvo una vez: alcanza
        return
    compat_check.fail(WORKBENCH_CHECK, "al editar %s FreeCAD pasó al banco %s" % (obj_name, wb or "?"),
                      "el enganche de sketch_edit (TempoVis / activateWorkbench) no frenó el cambio")
    _stop_watching()


class _EditWatch:
    def slotInEdit(self, vp):
        try:
            obj = vp.Object
        except Exception:
            return
        if _state["pending"] is not None or not _wanted(obj) or _workbench() != WB_NAME:
            return
        if compat_check.state(WORKBENCH_CHECK) == compat_check.FAIL:
            return
        from swui.compat import QtCore

        _state["pending"] = (obj.Document.Name, obj.Name)
        doc_name, name = obj.Document.Name, obj.Name
        QtCore.QTimer.singleShot(EDIT_WAIT_MS, lambda: _look(doc_name, name))


def _stop_watching():
    if _state["observer"] is not None:
        try:
            FreeCADGui.removeDocumentObserver(_state["observer"])
        except Exception:
            pass
        _state["observer"] = None


def install():
    compat_check.register(
        WORKBENCH_CHECK, "Croquis y operaciones sin cambiar de banco",
        "los enganches del original a Show.mTempoVis.TempoVis.activateWorkbench y FreeCADGui.activateWorkbench",
        "al editar un croquis o una operación FreeCAD pasa a su banco (Sketcher o Part Design) y vuelve al cerrar",
        check=_check_workbench_hooks, when="arranque", warn_only=True)
    if getattr(FreeCAD, "GuiUp", False) and _state["observer"] is None:
        try:
            _state["observer"] = _EditWatch()
            FreeCADGui.addDocumentObserver(_state["observer"])
        except Exception:
            _state["observer"] = None
