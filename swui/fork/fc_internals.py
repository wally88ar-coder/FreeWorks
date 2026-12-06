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
TREE_PANEL_CLASS = "Gui::TreePanel"  # el árbol con su buscador
TREE_VIEW_CLASS = "Gui::DocumentObjectTreeView"
VIEW3D_CLASS = "Gui::View3DInventor"  # la ventana de la vista 3D (también es el tipo de mdiViewsOfType)
VIEWER_CLASS = "Gui::View3DInventorViewer"  # el visor de adentro (su hijo es el widget donde se dibuja)
MDI_VIEW_CLASS = "Gui::MDIView"  # cualquier ventana de documento (vista 3D, plano, planilla)
QUANTITY_SPINBOX_CLASS = "Gui::QuantitySpinBox"  # caja de medida con unidades (se crea con UiLoader)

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


def visible_task_panel():
    """El TaskPanel del panel de Tareas si está a la vista (pestaña Tareas al frente), o None."""
    panel = task_panel()
    try:
        return panel if panel is not None and panel.isVisible() else None
    except Exception:
        return None


def visible_task_view():
    tv = task_view()
    try:
        return tv if tv is not None and tv.isVisible() else None
    except Exception:
        return None


# formularios de los paneles de Part Design ("PartDesignGui::TaskPadPocketParameters"; en Windows con "__")
FEATURE_FORM_PREFIXES = ("PartDesignGui__Task", "PartDesignGui::Task")


def feature_form(panel):
    """El formulario de parámetros de una operación de Part Design dentro del panel (con su layout, a la vista),
    o None (otra versión de FreeCAD: quien lo usa pone lo suyo al pie del panel)."""
    try:
        for w in panel.findChildren(QtWidgets.QWidget):
            name = w.objectName()
            if (name.startswith(FEATURE_FORM_PREFIXES) and name.endswith("Parameters") and w.layout() is not None
                    and w.isVisible()):
                return w
    except Exception:
        pass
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


def in_tree_zone(widget):
    """¿El widget es (o está dentro de) el árbol de FreeCAD, con su panel y su buscador, o la vista 3D?"""
    zones = (VIEW3D_CLASS, TREE_CLASS, TREE_PANEL_CLASS, TREE_VIEW_CLASS)
    w = widget
    while w is not None:
        if class_name(w) in zones:
            return True
        try:
            w = w.parentWidget()
        except Exception:
            return False
    return False


# --- Vista 3D (chequeo "vista3d") -----------------------------------------------------------------------------


def views3d(gdoc):
    """Las vistas 3D de un documento de la interfaz (lista vacía si no hay o si no se pueden pedir)."""
    if gdoc is None:
        return []
    try:
        return list(gdoc.mdiViewsOfType(VIEW3D_CLASS))
    except Exception:
        return []


def mdi_views(gdoc):
    """Todas las ventanas de un documento (vista 3D, planos, planillas)."""
    if gdoc is None:
        return []
    try:
        return list(gdoc.mdiViewsOfType(MDI_VIEW_CLASS))
    except Exception:
        return []


def is_view3d(widget):
    return class_name(widget) == VIEW3D_CLASS


def is_viewer(widget):
    return class_name(widget) == VIEWER_CLASS


def in_view3d(widget):
    """¿El widget es (o está dentro de) una vista 3D?"""
    w = widget
    while w is not None:
        if class_name(w) == VIEW3D_CLASS:
            return True
        try:
            w = w.parentWidget()
        except Exception:
            return False
    return False


def is_viewport(widget):
    """¿Es el widget donde se dibuja la vista 3D (hijo del visor)? El clic sin aceptar sube a sus padres."""
    try:
        parent = widget.parentWidget()
        return parent is not None and class_name(parent) == VIEWER_CLASS
    except Exception:
        return False


def viewers():
    """Los visores de las vistas 3D abiertas (Gui::View3DInventorViewer)."""
    mw = main_window()
    if mw is None:
        return []
    try:
        return [w for w in mw.findChildren(QtWidgets.QWidget) if class_name(w) == VIEWER_CLASS]
    except Exception:
        return []


def quantity_box(parent):
    """Una caja de medida de FreeCAD (Gui::QuantitySpinBox), o None si FreeCAD no la da."""
    try:
        return FreeCADGui.UiLoader().createWidget(QUANTITY_SPINBOX_CLASS, parent)
    except Exception:
        return None


def check_quantity_box():
    """Chequeo "caja_medida": FreeCAD sigue dando su caja de medida con unidades por nombre de clase."""
    box = quantity_box(None)
    try:
        if box is not None and class_name(box) == QUANTITY_SPINBOX_CLASS and hasattr(box, "lineEdit"):
            return True
        return (False, "FreeCAD no da la caja de medida %s" % QUANTITY_SPINBOX_CLASS,
                "se obtuvo: %s" % (class_name(box) if box is not None else "nada"))
    finally:
        if box is not None:
            try:
                box.deleteLater()
            except Exception:
                pass


def check_view3d():
    """Chequeo "vista3d": con un documento abierto, su vista 3D se reconoce por su tipo y sus clases (ventana y
    visor). None mientras no haya un documento con vista para mirar."""
    gdoc = getattr(FreeCADGui, "ActiveDocument", None)
    mw = main_window()
    if gdoc is None or mw is None:
        return None
    v3 = views3d(gdoc)
    try:
        # todas las ventanas, no solo las de adentro de la principal: una vista suelta o a pantalla completa no es
        # hija de la ventana principal (revisión del paso 3)
        kinds = {class_name(w) for w in QtWidgets.QApplication.allWidgets()}
    except Exception:
        return None
    if v3 and VIEW3D_CLASS in kinds and VIEWER_CLASS in kinds:
        return True
    if not v3 and VIEW3D_CLASS in kinds:
        return None  # este documento no tiene vista 3D (un plano, una planilla) pero la clase funciona: esperar
    if not v3 and not mdi_views(gdoc):
        return None  # sin ventanas todavía
    near = sorted(k for k in kinds if "View3D" in k or "Inventor" in k or "Viewer" in k)
    if not v3 and VIEW3D_CLASS not in kinds and not near:
        return None  # un documento sin vista 3D (solo un plano o una planilla): esperar otro
    return (False, "la vista 3D de FreeCAD ya no se reconoce (%s / %s)" % (VIEW3D_CLASS, VIEWER_CLASS),
            "vistas 3D del documento: %d; clases parecidas en la ventana: %s" % (len(v3), ", ".join(near) or "-"))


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


# --- Módulos internos de otros bancos -------------------------------------------------------------------------


def internal_module(name):
    """Un módulo de Python de otro banco de FreeCAD (UtilsAssembly, SheetMetalCmd...), o None si no está."""
    import importlib

    try:
        return importlib.import_module(name)
    except Exception:
        return None


def dig(obj, dotted):
    """obj.a.b.c, o None si falta algo en el camino."""
    for part in dotted.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            return None
    return obj


def missing_api(api):
    """Lo que falta de {módulo: (atributos con puntos)}: lista de textos (módulo.atributo)."""
    out = []
    for mod, attrs in api.items():
        m = internal_module(mod)
        if m is None:
            out.append("%s (no se puede importar)" % mod)
            continue
        out += ["%s.%s" % (mod, a) for a in attrs if dig(m, a) is None]
    return out


def positional_params(func):
    """Cantidad de parámetros de una función (para ver si FreeCAD cambió la forma de algo que se reemplaza)."""
    import inspect

    try:
        return len(inspect.signature(func).parameters)
    except Exception:
        return -1


# --- Ensamblaje de FreeCAD por dentro (chequeo "ensamblaje_interno") --------------------------------------------

ASSEMBLY_VP_CLASS = "AssemblyGui::ViewProviderAssembly"
# lo que FreeWorks usa del banco Ensamblaje (relaciones SW, reparar referencias, fijar el primer componente,
# matrices y simetría de componentes, geometría de referencia, el panel de Insertar componente)
ASSEMBLY_API = {
    "UtilsAssembly": ("activeAssembly", "getComponentReference", "getObject", "getJointGroup", "findPlacement",
                      "getJcsGlobalPlc", "getMovingPart"),
    "JointObject": ("Joint", "Joint.execute", "Joint.getAssembly", "JointTypes", "TranslatedJointTypes",
                    "ViewProviderJoint"),
    "CommandCreateJoint": ("createGroundedJoint",),
    "CommandInsertLink": ("TaskAssemblyInsertLink", "TaskAssemblyInsertLink.increment_counter",
                          "TaskAssemblyInsertLink.decrement_counter"),
}
# tipos de unión de FreeCAD con los que se arman las relaciones SW (mates_sw.MATES)
ASSEMBLY_JOINT_TYPES = ("Fixed", "Cylindrical", "Distance", "Parallel", "Perpendicular", "Angle")
JOINT_EXECUTE_PARAMS = 2  # Joint.execute(self, joint): mate_refs lo envuelve para reparar antes de recalcular


def check_assembly():
    """Chequeo "ensamblaje_interno": están las funciones del banco Ensamblaje que usa FreeWorks, los tipos de unión
    y Joint.execute con la misma forma (mate_refs lo reemplaza por uno que repara la referencia y llama al de
    FreeCAD)."""
    missing = missing_api(ASSEMBLY_API)
    jo = internal_module("JointObject")
    if jo is not None:
        types = list(getattr(jo, "JointTypes", []) or [])
        missing += ["tipo de unión %s" % t for t in ASSEMBLY_JOINT_TYPES if t not in types]
        ex = dig(jo, "Joint.execute")
        ex = getattr(ex, "_swui_original", ex)  # si mate_refs ya lo envolvió, mirar el de FreeCAD
        if ex is not None and positional_params(ex) != JOINT_EXECUTE_PARAMS:
            missing.append("Joint.execute con %d parámetros (se esperaban %d)" % (positional_params(ex),
                                                                                   JOINT_EXECUTE_PARAMS))
    if not missing:
        return True
    return (False, "el banco Ensamblaje de FreeCAD cambió por dentro", "falta o cambió: %s" % ", ".join(missing))


# --- Addon SheetMetal por dentro (chequeo "chapa_sheetmetal") -------------------------------------------------

# lo que FreeWorks usa del addon SheetMetal: armar Brida base, Brida de arista, Dobladillo, Doblar y el desarrollo
# con sus clases (sin sus comandos), el espesor de una chapa importada y los dos arreglos de sheet_metal.py
SHEETMETAL_API = {
    "SheetMetalBaseCmd": ("SMBaseBend", "SMBaseViewProvider"),
    "SheetMetalCmd": ("SMBendWall", "SMViewProviderFlat"),
    "SheetMetalHem": ("SMHem", "SMViewProviderFlat"),
    "SheetMetalUnfoldCmd": ("SMUnfold", "SMUnfold.execute", "SMUnfoldViewProvider"),
    "SheetMetalNewUnfolder": ("EstimateThickness.using_best_method", "SketchExtraction.edges_to_sketch_object",
                              "SketchExtraction.extract_manually"),
    "SketchOnSheetMetalCmd": ("SMSketchOnSheet", "SMSketchOnSheetVP"),
}
SM_UNFOLD_EXECUTE_PARAMS = 2  # SMUnfold.execute(self, fp): sheet_metal.patch_unfold_document lo envuelve
SM_EXTRACT_PARAMS = 2  # SketchExtraction.extract_manually(unfolded_shape, normal): sheet_metal.patch_top_face


def check_sheetmetal():
    """Chequeo "chapa_sheetmetal": están las clases y funciones del addon SheetMetal que usa FreeWorks, con la misma
    forma lo que se envuelve. None si el addon no está instalado (eso lo avisa la chapa al usarla)."""
    if internal_module("SheetMetalTools") is None:
        return None
    missing = missing_api(SHEETMETAL_API)
    ex = dig(internal_module("SheetMetalUnfoldCmd"), "SMUnfold.execute")
    ex = getattr(ex, "_swui_original", ex)  # si sheet_metal ya lo envolvió, mirar el del addon
    if ex is not None and positional_params(ex) != SM_UNFOLD_EXECUTE_PARAMS:
        missing.append("SMUnfold.execute con %d parámetros (se esperaban %d)" % (positional_params(ex),
                                                                                  SM_UNFOLD_EXECUTE_PARAMS))
    ext = dig(internal_module("SheetMetalNewUnfolder"), "SketchExtraction.extract_manually")
    ext = getattr(ext, "_swui_original", ext)  # si sheet_metal ya la envolvió, mirar la del addon
    if ext is not None and positional_params(ext) != SM_EXTRACT_PARAMS:
        missing.append("SketchExtraction.extract_manually con %d parámetros (se esperaban %d)" % (
            positional_params(ext), SM_EXTRACT_PARAMS))
    if not missing:
        return True
    return (False, "el addon SheetMetal cambió por dentro", "falta o cambió: %s" % ", ".join(missing))


# --- Planos (TechDraw) ------------------------------------------------------------------------------------------
PAGE_VIEW_CLASS = "TechDrawGui::MDIViewPage"  # la ventana de una hoja (también es el tipo de mdiViewsOfType)
TECHDRAW_GUI_API = {"TechDrawGui": ("exportPageAsPdf",)}  # el PDF de las hojas (drawing_export, del original)
# tipo del objeto -> panel de FreeCAD que abre al editarlo (doble clic), en 1.1.4 y 26.3 (sonda t_planos, 6/12)
TECHDRAW_EDIT_PANELS = {
    "TechDraw::DrawProjGroup": "TechDrawGui::TaskProjGroup",
    "TechDraw::DrawViewPart": "TechDrawGui::TaskProjGroup",
    "TechDraw::DrawViewSection": "TechDrawGui::TaskSectionView",
    "TechDraw::DrawViewDetail": "TechDrawGui::TaskDetail",
    "TechDraw::DrawViewDimension": "TechDrawGui::TaskDimension",
    "TechDraw::DrawViewBalloon": "TechDrawGui::TaskBalloon",
}


def page_views(gdoc):
    """Las ventanas de las hojas de un documento (lista vacía si no hay o si FreeCAD no las reconoce)."""
    try:
        return list(gdoc.mdiViewsOfType(PAGE_VIEW_CLASS))
    except Exception:
        return []


def is_page_view(widget):
    return class_name(widget) == PAGE_VIEW_CLASS


def check_page_view():
    """Chequeo "hoja_plano": con una hoja abierta en su ventana, la ventana se reconoce por su clase (la cinta pasa
    a Planos, las vistas proyectadas y el croquis sobre la hoja la buscan así) y está el PDF de TechDrawGui. None
    mientras no haya ninguna hoja a la vista."""
    import sys

    import FreeCAD

    shown = []
    for name, doc in FreeCAD.listDocuments().items():
        try:
            gdoc = FreeCADGui.getDocument(name)
            # findObjects es de FreeCAD (rápido): corre en cada cambio de ventana mientras no haya decidido
            pages = doc.findObjects(Type="TechDraw::DrawPage") if gdoc is not None else []
            shown += [(gdoc, p) for p in pages if gdoc.getObject(p.Name).Visibility]
        except Exception:
            continue
    if not shown:
        return None
    if not any(page_views(gdoc) for gdoc, _page in shown):
        mw = main_window()
        kinds = sorted({class_name(w) for w in mw.findChildren(QtWidgets.QWidget)
                        if "Page" in class_name(w) or "TechDraw" in class_name(w)}) if mw is not None else []
        return (False, "la ventana de la hoja de FreeCAD ya no se reconoce (%s)" % PAGE_VIEW_CLASS,
                "hojas a la vista: %s; clases parecidas en la ventana: %s" % (
                    ", ".join(p.Name for _g, p in shown), ", ".join(kinds) or "-"))
    if sys.modules.get("TechDrawGui") is None:
        return None
    missing = missing_api(TECHDRAW_GUI_API)
    if missing:
        return (False, "falta en TechDrawGui lo que usa la exportación a PDF", ", ".join(missing))
    return True


# --- Navegación ---------------------------------------------------------------------------------------------------
NAV_STYLE_SW = "Gui::SolidWorksNavigationStyle"  # estilo de navegación de FreeCAD sobre el que se ajusta el giro


def check_navigation_style():
    """Chequeo "navegacion_sw": FreeCAD sigue teniendo el estilo de navegación SolidWorks (orbit_speed lo usa)."""
    import FreeCAD

    tid = getattr(getattr(FreeCAD, "Base", None), "TypeId", None)
    if tid is None:
        return None
    if tid.fromName(NAV_STYLE_SW).isBad():
        return (False, "FreeCAD ya no tiene el estilo de navegación %s" % NAV_STYLE_SW, "")
    return True
