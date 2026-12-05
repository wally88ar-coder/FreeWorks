# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Lo interno de la interfaz de FreeCAD, en un solo lugar (fase 6, paso 2; plan en docs/ESTADO.md > Decisiones).

FreeWorks necesita encontrar piezas de la ventana de FreeCAD que FreeCAD no ofrece por Python: el panel de
Tareas por dentro (para meter el panel de relaciones o el de las herramientas del croquis), los botones de
abajo del panel, el árbol, la vista 3D, el comando que sirve de ancla en el clic derecho. Esas piezas cambian
entre versiones (en 26.3 el panel de Tareas cambió por dentro: #157, #152). Por eso se buscan SOLO acá, igual
que todo lo de Qt pasa por `swui.compat`: cuando FreeCAD cambia, se arregla en un lugar y se arreglan todas las
funciones que lo usan. Cada búsqueda devuelve None si no encuentra lo que busca (nunca una excepción): quien la
usa decide, con `compat_check`, si apagarse y dejar lo nativo.

Probado en FreeCAD 1.1.4. Las funciones nuevas que necesiten otra pieza interna la agregan acá (regla de la
octava pregunta; la prueba vigía de la batería rechaza enganches internos fuera de los módulos con chequeo).
"""

import FreeCADGui

from swui.compat import QtWidgets

# Clases de la interfaz de FreeCAD (C++) por las que se reconocen sus piezas
TASK_VIEW_CLASS = "Gui::TaskView::TaskView"
TASK_PANEL_CLASS = "Gui::TaskView::TaskPanel"
TASK_EDIT_CONTROL = "TaskEditControl"  # los botones de abajo del panel (Gui::TaskView::TaskEditControl)
TREE_CLASS = "Gui::TreeWidget"
VIEW3D_CLASS = "Gui::View3DInventor"

# Comando del clic derecho de FreeCAD antes del cual FreeWorks inserta lo suyo (en 1.1.4 siempre está en el
# menú del árbol con algo elegido; en 26.3 no: #151)
CONTEXT_ANCHOR = {"Tree": "Std_Placement", "View": "Std_ViewFitAll"}

_cache = {"task_view": None}


def class_name(widget):
    """Nombre de la clase C++ de un widget, o "" (borrado o sin metaObject)."""
    try:
        return widget.metaObject().className()
    except Exception:
        return ""


def main_window():
    try:
        return FreeCADGui.getMainWindow()
    except Exception:
        return None


def task_dock():
    """El dock del panel de Tareas, o None."""
    try:
        from swui import layout

        mw = main_window()
        return layout._find_dock(mw, layout.TASK_DOCK_KEYS) if mw is not None else None
    except Exception:
        return None


def task_view():
    """El panel de Tareas de FreeCAD (Gui::TaskView::TaskView, aunque esté en la pestaña de atrás), o None. Se
    busca una vez y se recuerda: recorrer todos los widgets en cada vuelta de un reloj es caro."""
    tv = _cache["task_view"]
    if tv is not None:
        try:
            tv.objectName()
            return tv
        except RuntimeError:
            _cache["task_view"] = None
    mw = main_window()
    if mw is None:
        return None
    try:
        widgets = mw.findChildren(QtWidgets.QWidget)
    except Exception:
        return None
    for w in widgets:
        if class_name(w) == TASK_VIEW_CLASS:
            _cache["task_view"] = w
            return w
    return None


def task_panel():
    """
    El TaskPanel de FreeCAD dentro del panel de Tareas: el contenedor donde van las partes del panel abierto
    (ahí se mete arriba el panel de relaciones o el de una herramienta del croquis). None si no está o si FreeCAD
    lo arma de otra forma. En 1.1.4 es el widget de un QScrollArea del panel de Tareas (se busca dentro del
    TaskView y, si no está, en el dock de Tareas).
    """
    for where in (task_view(), task_dock()):
        if where is None:
            continue
        try:
            areas = list(where.findChildren(QtWidgets.QScrollArea))
            try:
                if isinstance(where, QtWidgets.QScrollArea):
                    areas.insert(0, where)  # el TaskView puede ser él mismo el área con el TaskPanel adentro
            except TypeError:
                pass  # sin Qt de verdad (prueba de carga)
            for area in areas:
                inner = area.widget()
                if inner is not None and class_name(inner) == TASK_PANEL_CLASS:
                    return inner
        except Exception:
            continue
    return None


def task_area_description():
    """Qué hay en el panel de Tareas (para el informe técnico cuando task_panel() no encuentra nada)."""
    dock = task_dock()
    if dock is None:
        return "sin dock de Tareas"
    out = []
    try:
        for area in dock.findChildren(QtWidgets.QScrollArea):
            inner = area.widget()
            out.append("%s dentro de %s" % (class_name(inner) or "-", class_name(area.parentWidget()) or "-"))
    except Exception as exc:
        return "no se pudo recorrer: %r" % exc
    return "; ".join(out) or "sin áreas"


def _edit_control_box(box):
    try:
        return TASK_EDIT_CONTROL in class_name(box.parentWidget())
    except Exception:
        return False


def task_button_boxes(tv=None):
    """Cuadros de botones visibles del panel de Tareas, primero los de abajo de FreeCAD (TaskEditControl)."""
    tv = tv or task_view()
    if tv is None:
        return []
    try:
        boxes = [bx for bx in tv.findChildren(QtWidgets.QDialogButtonBox) if bx.isVisibleTo(tv)]
    except Exception:
        return []
    boxes.sort(key=lambda bx: 0 if _edit_control_box(bx) else 1)
    return boxes


def _roles():
    box_cls = QtWidgets.QDialogButtonBox
    return {box_cls.ButtonRole.AcceptRole: "accept", box_cls.ButtonRole.YesRole: "accept",
            box_cls.ButtonRole.RejectRole: "reject", box_cls.ButtonRole.NoRole: "reject"}


def _box_roles(box, tv, enabled_only):
    out = {}
    try:
        roles = _roles()
        for b in box.buttons():
            key = roles.get(box.buttonRole(b))
            if key and key not in out and b.isVisibleTo(tv) and (b.isEnabled() or not enabled_only):
                out[key] = b
    except Exception:  # un botón ya borrado (el panel se está cerrando)
        return {}
    return out


def panel_button_roles(tv=None):
    """{"accept"/"reject": botón} del panel abierto: los del primer cuadro de botones (los de abajo de FreeCAD,
    TaskEditControl, si están; si no, uno de adentro del panel), visibles y habilitados."""
    tv = tv or task_view()
    boxes = task_button_boxes(tv)
    return _box_roles(boxes[0], tv, True) if boxes else {}


def edit_control_roles(tv=None):
    """Solo los botones de abajo de FreeCAD (TaskEditControl) del panel abierto, visibles (habilitados o no):
    {"accept"/"reject": botón}. Vacío si no hay panel o si no se reconocen."""
    tv = tv or task_view()
    out = {}
    for box in task_button_boxes(tv):
        if _edit_control_box(box):
            for k, b in _box_roles(box, tv, False).items():
                out.setdefault(k, b)
    return out


def tree_widgets():
    """Los árboles de FreeCAD (Gui::TreeWidget), vivos."""
    mw = main_window()
    if mw is None:
        return []
    try:
        return [t for t in mw.findChildren(QtWidgets.QTreeWidget) if class_name(t) == TREE_CLASS]
    except Exception:
        return []


def widget_kind(widget, depth=5):
    """'Tree' si el widget es (o está dentro de) el árbol de FreeCAD, 'View' si es la vista 3D; si no, None."""
    w = widget
    for _i in range(depth):
        if w is None:
            return None
        name = class_name(w)
        if name == TREE_CLASS:
            return "Tree"
        if name == VIEW3D_CLASS:
            return "View"
        try:
            w = w.parent()
        except Exception:
            return None
    return None


def context_anchor(recipient):
    """Comando del clic derecho de FreeCAD antes del cual va lo de FreeWorks ("Tree" o "View"), o None."""
    return CONTEXT_ANCHOR.get(recipient)
