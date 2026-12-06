# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Relaciones de posición como el PropertyManager de SW 2018 (fase 5, etapa 2).

- Panel "Relación de posición" que queda abierto: se eligen dos entidades, la relación que
  corresponde se aplica sola (vista previa), "Agregar" la confirma y el panel espera las dos
  siguientes. Aceptar (OK) confirma la que esté pendiente y cierra; Cancelar descarta solo la
  pendiente (las ya agregadas quedan).
- Relaciones estándar: Coincidente, Paralela, Perpendicular, Tangente, Concéntrica, Bloquear,
  Distancia y Ángulo; Alineada / Antialineada; límites de distancia y ángulo en la concéntrica.
- Doble clic en una relación hecha con estas (o con las uniones equivalentes) abre el mismo panel.
- Clic derecho sobre un componente: Fijar / Flotar y Ver relaciones de posición.

Por debajo, las uniones nativas del banco Ensamblaje de FreeCAD (Assembly, JointObject):
Coincidente / Tangente / Distancia = unión "Distance" (0 o el valor), Concéntrica =
"Cylindrical", Bloquear = "Fixed". El archivo abre sin el addon. La relación SW elegida se
guarda en la propiedad SWUI_MateType de la unión (nombre estable, ver docs/ESTADO.md).
Los nombres SW de componentes ("(f) Placa<1>") y de relaciones los pone el original (naming.py).
"""

import contextlib
import traceback

import FreeCAD
import FreeCADGui

from swui.compat import QtCore, QtWidgets
from swui.fork import safe_ops  # noqa: E402  (#60: cerrar pasos con end_step)

COMMAND = "SWUI_Mate"
FIX = "SWUI_FixComponent"
FLOAT = "SWUI_FloatComponent"
VIEW_MATES = "SWUI_ViewMates"
LABEL = "Relación de posición"
PROP = "SWUI_MateType"  # nombre estable: no cambiar

# clave -> (texto SW, ícono, tipo de unión de FreeCAD)
MATES = {
    "coincident": ("Coincidente", "sketch/m_coincident", "Distance"),
    "parallel": ("Paralela", "sketch/m_parallel", "Parallel"),
    "perpendicular": ("Perpendicular", "sketch/m_perpendicular", "Perpendicular"),
    "tangent": ("Tangente", "sketch/rel_tangent", "Distance"),
    "concentric": ("Concéntrica", "sketch/m_concentric", "Cylindrical"),
    "lock": ("Bloquear", "sketch/m_fixed", "Fixed"),
    "distance": ("Distancia", "sketch/dimension", "Distance"),
    "angle": ("Ángulo", "sketch/m_angle", "Angle"),
}
ORDER = ("coincident", "parallel", "perpendicular", "tangent", "concentric", "lock", "distance", "angle")
# las que se pueden dar vuelta (Alineada / Antialineada)
FLIPPABLE = ("coincident", "parallel", "tangent", "concentric", "lock", "distance")

AXIS = ("cylinder", "cone", "circle")
ROUND = ("cylinder", "sphere", "cone")

KIND_NAMES = {
    "plane": "Cara plana", "cylinder": "Cara cilíndrica", "cone": "Cara cónica",
    "sphere": "Cara esférica", "face": "Cara", "line": "Arista recta", "circle": "Arista circular",
    "edge": "Arista", "point": "Vértice", "part": "Componente", "attached": "Plano/eje apoyado en una pieza",
}

_panel = None
_installed = False


# --- Cuentas sin FreeCAD (probables en el test) ---------------------------------


def applicable(kinds):
    """Relaciones posibles para dos entidades (claves de MATES), la de por defecto primero."""
    if len(kinds) != 2:
        return []
    pair = set(kinds)
    a, b = kinds
    if "attached" in pair:
        return []
    if "part" in pair:
        return ["lock"]
    out = []
    if "point" in pair:
        out = ["coincident", "distance"]
    elif pair == {"plane"}:
        out = ["coincident", "parallel", "perpendicular", "distance", "angle"]
    elif "plane" in pair and pair & set(ROUND):
        other = b if a == "plane" else a
        out = ["tangent", "distance"] + (["parallel", "perpendicular"] if other in AXIS else [])
    elif a in AXIS and b in AXIS:
        out = ["concentric"] + (["tangent"] if pair <= {"cylinder"} else []) + \
            ["parallel", "perpendicular", "distance"]
    elif pair == {"sphere"}:
        out = ["tangent", "distance"]
    elif pair & set(AXIS) and "line" in pair:
        out = ["concentric", "coincident", "parallel", "perpendicular", "distance"]
    elif pair & set(AXIS) and "sphere" in pair:
        out = ["tangent", "distance"]
    elif pair <= {"line", "plane"}:
        out = ["coincident", "parallel", "perpendicular", "distance"] + (["angle"] if pair == {"line"} else [])
    else:
        out = ["coincident", "parallel", "perpendicular", "distance", "angle"]
    return out + ["lock"]


def next_label(used, base):
    """'Coincidente1', 'Coincidente2'... el primer número libre."""
    n = 1
    while "%s%d" % (base, n) in used:
        n += 1
    return "%s%d" % (base, n)


def key_of(joint):
    """Relación SW de una unión existente (o None si no tiene equivalente en el panel)."""
    key = getattr(joint, PROP, "") or ""
    if key in MATES:
        return key
    jtype = getattr(joint, "JointType", "")
    if jtype == "Distance":
        try:
            value = float(getattr(joint, "Distance", 0))
        except Exception:
            value = 0.0
        return "coincident" if abs(value) < 1e-9 else "distance"
    for k in ORDER:
        if MATES[k][2] == jtype and k not in ("coincident", "tangent", "distance"):
            return k
    return None


def describe(kind, component):
    return "%s – %s" % (KIND_NAMES.get(kind, kind), component) if component else KIND_NAMES.get(kind, kind)


# --- FreeCAD ---------------------------------------------------------------


def _assembly_modules():
    import JointObject
    import UtilsAssembly

    return JointObject, UtilsAssembly


def tools_on():
    """¿Funcionan las herramientas de ensamblaje de FreeWorks con esta versión de FreeCAD? (chequeo de compatibilidad
    "ensamblaje_interno"; si no, quedan las uniones de FreeCAD)"""
    from swui.fork import compat_check

    return compat_check.enabled("ensamblaje_interno")


def active_assembly():
    try:
        return _assembly_modules()[1].activeAssembly()
    except Exception:
        return None


def _assemblies(doc):
    return [o for o in (doc.Objects if doc else []) if o.TypeId == "Assembly::AssemblyObject"]


def ensure_active():
    """El ensamblaje activo; si el documento tiene uno solo, lo activa (como abrirlo en SW)."""
    asm = active_assembly()
    if asm is not None:
        return asm
    doc = FreeCAD.ActiveDocument
    found = _assemblies(doc)
    if len(found) != 1:
        return None
    try:
        FreeCADGui.ActiveDocument.setEdit(found[0])
    except Exception:
        return None
    return active_assembly()


def kind_of(shape):
    from swui import assembly_mates

    return assembly_mates.kind_of_shape(shape)


def entities_from_selection(asm):
    """[(componente, sub relativo al componente, tipo de entidad, forma global)] de lo elegido."""
    _jo, ua = _assembly_modules()
    out = []
    try:
        sels = FreeCADGui.Selection.getSelectionEx("", 0)
    except Exception:
        return out
    for sel in sels:
        for sub in list(getattr(sel, "SubElementNames", []) or []):
            try:
                comp, rel = ua.getComponentReference(asm, sel.Object, sub)
            except Exception:
                comp, rel = None, ""
            if comp is None:
                continue
            leaf = sub.rsplit(".", 1)[-1]
            shape = None
            try:
                shape = sel.Object.getSubObject(sub)
            except Exception:
                pass
            kind = kind_of(shape) if leaf else "part"
            if not leaf:
                kind = _datum_kind(sel.Object, sub) or kind
            out.append((comp, rel, kind, shape))
    return out


DATUM_KINDS = {"App::Plane": "plane", "Part::DatumPlane": "plane", "App::Line": "line",
               "Part::DatumLine": "line", "App::Point": "point", "Part::DatumPoint": "point"}


def _datum_kind(root, sub):
    """Plano/eje/punto del ensamblaje o del origen; 'attached' si está apoyado en una pieza."""
    try:
        obj = root.getSubObject(sub, 1)
    except Exception:
        return None
    kind = DATUM_KINDS.get(getattr(obj, "TypeId", ""))
    if kind and obj.TypeId.startswith("Part::Datum") and getattr(obj, "MapMode", "Deactivated") != "Deactivated":
        return "attached"  # el motor de FreeCAD no lo toma (probado en 1.1.4)
    return kind


def joints_of(asm):
    try:
        jg = _assembly_modules()[1].getJointGroup(asm)
    except Exception:
        return []
    return [j for j in (jg.Group if jg else []) if hasattr(j, "JointType") and not hasattr(j, TANGENT_OF)]


def mates_of(asm, comp):
    """Relaciones (uniones) que tocan a un componente."""
    out = []
    for j in joints_of(asm):
        for prop in ("Reference1", "Reference2"):
            ref = getattr(j, prop, None)
            if ref and ref[0] is comp:
                out.append(j)
                break
    return out


def grounded_joint(asm, comp):
    try:
        jg = _assembly_modules()[1].getJointGroup(asm)
    except Exception:
        return None
    for j in (jg.Group if jg else []):
        if getattr(j, "ObjectToGround", None) is comp:
            return j
    return None


def _global(comp, sub, shape=None):
    if shape is not None:
        return shape
    try:
        return comp.getSubObject(sub) if sub else comp.Shape
    except Exception:
        return None


def current_value(key, shapes):
    """Valor inicial de Distancia / Ángulo: lo que hay ahora entre las dos entidades (como SW)."""
    try:
        a, b = shapes
        if key == "distance":
            return round(a.distToShape(b)[0], 3)
        if key == "angle":
            na = a.normalAt(0, 0) if a.ShapeType == "Face" else a.tangentAt(a.FirstParameter)
            nb = b.normalAt(0, 0) if b.ShapeType == "Face" else b.tangentAt(b.FirstParameter)
            import math

            return round(math.degrees(na.getAngle(nb)), 3)
    except Exception:
        pass
    return 10.0 if key == "distance" else 90.0


def create_joint(asm, key, refs, value=None, label=None, rescue=True):
    """Una unión nativa para la relación SW `key` entre refs = [(comp, sub), (comp, sub)].
    `rescue`: si el solver se traba, probar otros arranques (#84); el panel lo hace él después de
    la Alineación, así no se hace dos veces (revisión del 14/11)."""
    jo, ua = _assembly_modules()
    jg = ua.getJointGroup(asm)
    jtype = MATES[key][2]
    held = held_mates(asm) if rescue else ()
    joint = jg.newObject("App::FeaturePython", "Joint")
    jo.Joint(joint, jo.JointTypes.index(jtype))
    if FreeCAD.GuiUp and joint.ViewObject is not None:
        jo.ViewProviderJoint(joint.ViewObject)
    joint.addProperty("App::PropertyString", PROP, "Relación SW",
                      "Relación de posición de SW que representa esta unión (LikeSolidWorks UI)")
    setattr(joint, PROP, key)
    joint.Label = label or next_label({j.Label for j in joints_of(asm)}, MATES[key][0])
    if key == "distance" and value is not None:
        joint.Distance = value
    elif key == "angle" and value is not None:
        joint.Angle = value
    from swui.fork import mate_refs

    # sin el nombre de la operación: así FreeCAD sigue a la cara cuando la pieza cambia (mate_refs)
    connectors = [mate_refs.plain_ref([comp, [sub, sub]]) for comp, sub in refs]
    if key == "lock":
        _keep_position(joint, connectors)
    fixed = _grounded_placements(asm)
    with quiet_solver():
        joint.Proxy.setJointConnectors(joint, connectors)  # FreeCAD resuelve acá (sin pasar por `solve`)
    keep_grounded(asm, fixed)  # antes de los destrabes: que miren lo que de verdad quedó
    if key in PLANE_PARALLEL:
        unstick_perpendicular(asm, joint, refs)
    if key == "tangent":
        with quiet_solver():
            axis_joint = _tangent_axis(asm, joint, refs, connectors)
        # la unión del eje también resuelve al crearse y puede girar la pieza FIJA (caso del azar
        # del 14/11: perno girado 1°, Tangente con una cara de costado): vuelve a su lugar
        keep_grounded(asm, fixed)
        if axis_joint is not None:
            unstick_tangent(asm, joint, axis_joint)
    if rescue:
        solve_joint(asm, joint, held)  # si el solver se trabó por el giro de arranque, desde otro (#84)
    hide_markers([joint] + companions(joint))
    return joint


def _grounded_placements(asm):
    """{pieza fija: su ubicación} de las piezas fijas de ESTE ensamblaje (no las de otro del mismo
    archivo ni las de un subensamblaje: esas sí las puede mover el solver)."""
    out = {}
    try:
        _jo, ua = _assembly_modules()
        group = ua.getJointGroup(asm).Group
    except Exception:
        return out
    for o in group:
        try:
            part = getattr(o, "ObjectToGround", None)
            if part is not None:
                out[part] = part.Placement
        except Exception:
            pass
    return out


def _moved(fixed):
    return [p for p, plc in fixed.items() if not p.Placement.isSame(plc, 1e-7)]


def keep_grounded(asm, fixed):
    """
    Una pieza fija no se mueve nunca (como en SW). Con dos piezas iguales encimadas y apenas
    giradas (1°), Coincidente entre dos caras de costado: el solver de FreeCAD 1.1 giraba también
    la pieza FIJA (#62, probado 13/11). Si pasó, vuelve a su lugar y se resuelve de nuevo desde ahí
    (así el solver mueve solo la otra). True si quedó bien; False si el solver insiste en moverla:
    la fija queda en su lugar y el que llama lo informa como "no se puede resolver".
    """
    moved = _moved(fixed)
    if not moved:
        return True
    for p in moved:
        p.Placement = fixed[p]
    try:
        with quiet_solver():
            result = asm.solve()
    except Exception:
        result = -1
    again = _moved(fixed)
    for p in again:
        p.Placement = fixed[p]
    return result == 0 and not again


def hide_markers(joints):
    """
    Sin los ejes de colores de cada unión en la vista (SW no muestra nada por relación); la unión
    sigue igual, es solo lo que se dibuja. Visto con el mouse 2026-10-31: quedaban a la vista.
    """
    for j in joints:
        try:
            if j.Visibility:
                j.Visibility = False
        except Exception:
            pass


TANGENT_OF = "SWUI_TangentOf"  # en la unión compañera: Name de la Tangente (nombre estable)


def _ref_kind(comp, sub):
    from swui.fork import mate_refs

    try:
        shape = mate_refs.local_shape(comp)
        return kind_of(shape.getElement(mate_refs.split_sub(sub)[1]))
    except Exception:
        return None


def _tangent_axis(asm, joint, refs, connectors):
    """
    Tangente entre una cara plana y un cilindro (o cono): la unión Distance de FreeCAD deja el eje
    a la distancia del radio pero no lo acuesta (un rodillo parado quedaba atravesando la placa,
    visto con el mouse 2026-10-31). SW además deja el eje paralelo a la cara: se suma una unión
    Perpendicular nativa (normal de la cara ⟂ eje), oculta en el árbol y atada a la Tangente.
    """
    kinds = {_ref_kind(c, s) for c, s in refs}
    if "plane" not in kinds or not kinds & {"cylinder", "cone"}:
        return None
    jo, ua = _assembly_modules()
    _hook_joint_delete()  # por si al arrancar no estaba el banco Ensamblaje
    jg = ua.getJointGroup(asm)
    axis = jg.newObject("App::FeaturePython", "Joint")
    jo.Joint(axis, jo.JointTypes.index("Perpendicular"))
    if FreeCAD.GuiUp and axis.ViewObject is not None:
        jo.ViewProviderJoint(axis.ViewObject)
        try:
            axis.ViewObject.ShowInTree = False
        except Exception:
            pass
    axis.addProperty("App::PropertyString", PROP, "Relación SW", "Parte de una Tangente (LikeSolidWorks UI)")
    setattr(axis, PROP, "tangent_axis")
    axis.addProperty("App::PropertyString", TANGENT_OF, "Relación SW", "Tangente a la que acompaña")
    setattr(axis, TANGENT_OF, joint.Name)
    axis.Label = joint.Label + " (eje)"
    axis.Proxy.setJointConnectors(axis, connectors)
    return axis


def _relabel_later(doc_name):
    try:
        doc = FreeCAD.getDocument(doc_name)
        relabel_grounded(doc)
        relabel_groups(doc)
        hide_markers([o for o in doc.Objects if hasattr(o, "JointType") and not hasattr(o, "ObjectToGround")])
    except Exception:
        pass


def companions(joint):
    """Uniones que acompañan a una relación (la del eje de una Tangente)."""
    try:
        return [o for o in joint.Document.Objects if getattr(o, TANGENT_OF, None) == joint.Name]
    except Exception:
        return []


def grounded_label(component_label):
    """'Fijo (Placa<1>)' para la unión que fija un componente (FreeCAD la llama 'GroundedJoint')."""
    name = component_label or ""
    if name.startswith("(f) "):
        name = name[4:]
    return "Fijo (%s)" % name if name else "Fijo"


def relabel_grounded(doc):
    """Las uniones 'GroundedJoint' (inglés, de FreeCAD) del documento pasan a 'Fijo (...)'."""
    for o in doc.Objects:
        target = getattr(o, "ObjectToGround", None)
        if target is not None and o.Label.startswith("GroundedJoint"):
            o.Label = grounded_label(target.Label)


def group_label(label, internal_name, sw_names):
    """
    Nombre SW para una carpeta del ensamblaje ("Joints" -> "Relaciones de posición"), o None si
    no hay que tocarla. Solo se cambia si conserva el nombre de FreeCAD (= su nombre interno) o
    el de otro idioma del fork; si el usuario la renombró, queda como está.
    sw_names: el nombre en el idioma actual primero, después los otros.
    """
    if not sw_names or label == sw_names[0]:
        return None
    if label == internal_name or label in sw_names:
        return sw_names[0]
    return None


def relabel_groups(doc):
    """
    Carpetas del ensamblaje con nombre SW también en ensamblajes que no se crearon dentro del fork
    (el original las nombra solo al crearlas; un archivo armado en FreeCAD solo decía "Joints").
    """
    from swui import naming

    for o in doc.Objects:
        german = naming.GROUP_NAMES.get(getattr(o, "TypeId", ""))
        if german is None:
            continue
        names = [naming.tree(german)] + [v for v in naming.tree_variants(german) if v != naming.tree(german)]
        want = group_label(o.Label, o.Name, names)
        if want:
            o.Label = want


class _CompanionObserver:
    """La unión del eje sigue a su Tangente: se suprime y se borra con ella."""

    def slotCreatedDocument(self, doc):
        if FreeCAD.GuiUp:
            QtCore.QTimer.singleShot(0, lambda n=doc.Name: _relabel_later(n))
            # abierto al arrancar FreeCAD (doble clic en el archivo): la vista guardada se restaura
            # después y volvía a mostrar los ejes (visto con el mouse 2026-10-31): otra pasada
            QtCore.QTimer.singleShot(2000, lambda n=doc.Name: _relabel_later(n))

    def slotChangedObject(self, obj, prop):
        if prop == "Label":
            # el componente se renombra después de fijarlo (al insertarlo entra como "Body" y pasa
            # a "(f) Placa<1>"): la unión que lo fija lo sigue ("Fijo (Body)" visto con el mouse, 01/11)
            try:
                if obj.Document.Restoring:
                    return
                for o in obj.InList:
                    if (getattr(o, "ObjectToGround", None) is obj
                            and o.Label.startswith(("Fijo", "GroundedJoint"))):
                        want = grounded_label(obj.Label)
                        if o.Label != want:
                            o.Label = want
            except Exception:
                pass
            return
        if prop == "ObjectToGround":
            try:
                if not obj.Document.Restoring and obj.Label.startswith("GroundedJoint") and obj.ObjectToGround:
                    obj.Label = grounded_label(obj.ObjectToGround.Label)
                if not obj.Document.Restoring and not obj.Document.Transacting and obj.ObjectToGround:
                    # sin el candado que FreeCAD dibuja sobre la pieza fija: SW no muestra nada en la
                    # vista, solo "(f)" en el árbol (pedido del usuario, 15/11). Queda en el archivo.
                    hide_markers([obj])
            except Exception:
                pass
            return
        if prop not in ("Suppressed", PROP) or not hasattr(obj, "JointType") or hasattr(obj, TANGENT_OF):
            return
        try:
            if obj.Document.Restoring or obj.Document.Transacting:
                return  # al deshacer / rehacer, FreeCAD vuelve las dos juntas (mismo paso)
            for c in companions(obj):
                if prop == "Suppressed" and c.Suppressed != obj.Suppressed:
                    c.Suppressed = obj.Suppressed
                elif prop == PROP and getattr(obj, PROP, "") != "tangent":
                    obj.Document.removeObject(c.Name)  # dejó de ser Tangente
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Eje de la tangente:\n%s\n" % traceback.format_exc())

    def slotDeletedObject(self, obj):
        """Red de seguridad para lo que se borra sin la vista (guiones, sin interfaz). Con la vista,
        el eje se borra en `_joint_on_delete`, dentro del mismo paso de deshacer (#11)."""
        try:
            if not hasattr(obj, "JointType") or hasattr(obj, TANGENT_OF):
                return
            doc, name = obj.Document, obj.Name
            if doc.Transacting or doc.Restoring:
                return  # deshacer / rehacer: FreeCAD saca y trae las dos juntas
        except Exception:
            return

        def later():
            for o in list(doc.Objects):
                if getattr(o, TANGENT_OF, None) == name:
                    doc.removeObject(o.Name)

        if FreeCAD.GuiUp:
            QtCore.QTimer.singleShot(0, later)  # no borrar dentro del aviso de borrado
        else:
            later()


def _joint_on_delete(self, vobj, subelements, _original=None):
    """
    Borrar una relación con la vista (Supr, Eliminar): se lleva también sus uniones acompañantes
    (el eje de una Tangente) EN EL MISMO paso de deshacer (#11). Antes el eje se borraba un
    momento después, con el paso ya cerrado: Ctrl+Z traía la Tangente sin su eje.
    """
    try:
        obj = vobj.Object
        if hasattr(obj, "JointType") and not hasattr(obj, TANGENT_OF):
            picked = set(o.Name for o in FreeCADGui.Selection.getSelection(obj.Document.Name))
            for c in companions(obj):
                if c.Name not in picked:  # si también está elegido, lo borra el mismo Eliminar
                    obj.Document.removeObject(c.Name)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Borrar la relación:\n%s\n" % traceback.format_exc())
    return _original(self, vobj, subelements) if _original is not None else True


def _hook_joint_delete():
    """La vista de las uniones de FreeCAD (JointObject.ViewProviderJoint) no tiene onDelete en
    1.1.4: se le agrega uno (si un día lo trae, se lo llama después)."""
    jo, _ua = _assembly_modules()
    cls = jo.ViewProviderJoint
    if getattr(cls, "_swui_on_delete", False):
        return
    original = getattr(cls, "onDelete", None)

    def onDelete(self, vobj, subelements):
        return _joint_on_delete(self, vobj, subelements, original)

    cls.onDelete = onDelete
    cls._swui_on_delete = True


def _keep_position(joint, connectors):
    """Bloquear deja las piezas donde están (SW): el segundo sistema se corre a la posición actual."""
    _jo, ua = _assembly_modules()
    try:
        (c1, s1), (c2, s2) = [(c[0], c[1]) for c in connectors]
        p1 = ua.findPlacement([c1, s1], False)
        p2 = ua.findPlacement([c2, s2], False)
        g1, g2 = c1.Placement, c2.Placement
        joint.Offset2 = p2.inverse().multiply(g2.inverse()).multiply(g1).multiply(p1)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Bloquear: %s\n" % traceback.format_exc())


# las relaciones que dejan dos caras planas paralelas (unión "Distance" o "Parallel")
PLANE_PARALLEL = ("coincident", "distance", "parallel")


def _global_z(joint, n):
    _jo, ua = _assembly_modules()
    plc = ua.getJcsGlobalPlc(getattr(joint, "Placement%d" % n), getattr(joint, "Reference%d" % n))
    return plc.Base, plc.Rotation.multVec(FreeCAD.Vector(0, 0, 1))


def _outward(comp, sub, z):
    """El eje Z de la unión sale del eje de la superficie, que en una cara "dada vuelta" (las de
    adentro de un agujero o un corte) apunta para adentro del sólido: se da vuelta para que sea la
    normal hacia afuera de la cara (la que dice de qué lado está la pieza)."""
    try:
        face = _global(comp, sub)
        u0, u1, v0, v1 = face.ParameterRange
        n = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        return -z if z.dot(n) < 0 else z
    except Exception:
        return z


def unstick_perpendicular(asm, joint, refs):
    """
    Coincidente / Distancia / Paralela entre dos caras planas que están a 90° justos (dos piezas
    sin girar, una cara de costado contra una de frente: lo más común): el solver de FreeCAD 1.1
    no las mueve y dice que resolvió (probado 09/11, ver docs/NOTAS_TECNICAS.md). SW gira la pieza
    y deja las caras enfrentadas. Acá, si después de resolver no quedaron paralelas, la pieza que
    se mueve se gira hasta dejar su cara enfrentada a la otra (cara contra cara) y se resuelve de
    nuevo, que solo la corre; si eso no alcanza, vuelve a donde estaba. Un giro de unos pocos
    grados no alcanza: con la pieza que se mueve elegida primero el solver falla (probado 09/11).
    Devuelve True si tuvo que girarla.
    """
    if {_ref_kind(c, s) for c, s in refs} != {"plane"}:
        return False
    _jo, ua = _assembly_modules()
    before = {}
    try:
        o1, z1 = _global_z(joint, 1)
        o2, z2 = _global_z(joint, 2)
        if abs(z1.dot(z2)) > 1 - 1e-6:
            return False
        part1 = ua.getMovingPart(joint.Reference1)
        part2 = ua.getMovingPart(joint.Reference2)
        joint.Suppressed = True
        try:
            libre1 = part1 is not None and not asm.isPartConnected(part1)
            libre2 = part2 is not None and not asm.isPartConnected(part2)
        finally:
            joint.Suppressed = False
        n1, n2 = _outward(refs[0][0], refs[0][1], z1), _outward(refs[1][0], refs[1][1], z2)
        # solo se gira una pieza que no tiene otras relaciones que la sujeten: si las tiene, girarla
        # rompería esas relaciones (o la nueva choca con ellas) y el solver falla con un error en el
        # informe (lo encontró el mono, 09/11); entonces queda como lo deja FreeCAD
        if libre2:
            moving, origin, nm, nf = part2, o2, n2, n1
        elif libre1:
            moving, origin, nm, nf = part1, o1, n1, n2
        else:
            return False
        # la normal hacia afuera de la cara que se mueve, hacia la contraria de la fija: cara
        # contra cara (las piezas quedan una al lado de la otra, no metidas)
        axis = nm.cross(-nf)
        if axis.Length < 1e-9:
            return False
        parts = [moving]
        try:
            parts += list(asm.getDownstreamParts(moving, joint))
        except Exception:
            pass
        before = {p: p.Placement for p in parts}
        import math

        angle = math.degrees(nm.getAngle(-nf))
        turn = FreeCAD.Placement(FreeCAD.Vector(), FreeCAD.Rotation(axis, angle), origin)
        for p in parts:
            p.Placement = turn.multiply(p.Placement)
        ok = solve(asm) == 0
        if ok:
            o1, z1 = _global_z(joint, 1)
            o2, z2 = _global_z(joint, 2)
            ok = abs(z1.dot(z2)) > 1 - 1e-6
        if not ok:
            for p, plc in before.items():
                p.Placement = plc
            solve(asm)
        return ok
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Caras a 90°: %s\n" % traceback.format_exc())
        try:  # si falló después de girarla, la pieza vuelve a donde estaba
            for p, plc in before.items():
                p.Placement = plc
            if before:
                solve(asm)
        except Exception:
            pass
        return False


def flip_one_part(asm, joint):
    """Antialineada (botón Alineación): la vuelta nativa de una pieza. En una Tangente, esa vuelta
    deja el eje del cilindro parado sobre la cara (la pieza se lleva al marco de la cara) y el
    solver vuelve a quedar trabado (#64, revisión del 13/11): se acuesta como al crearla."""
    joint.Proxy.flipOnePart(joint)
    if getattr(joint, PROP, "") == "tangent":
        for axis_joint in companions(joint):
            unstick_tangent(asm, joint, axis_joint)
            break


def unstick_tangent(asm, joint, axis_joint):
    """
    Tangente entre una cara plana y un cilindro cuyo eje está justo a 90° de la cara (un perno
    parado en el agujero de una placa, Tangente con la cara de arriba: lo más común): la unión
    Perpendicular acompañante arranca en su punto muerto, el solver de FreeCAD 1.1 no mueve nada y
    dice que resolvió (#64, probado 13/11). SW acuesta el cilindro sobre la cara. Acá, si el eje
    quedó a 90° de la cara, la pieza libre se gira 90° (acostada) y se resuelve de nuevo; si eso no
    alcanza, vuelve a donde estaba. Devuelve True si tuvo que girarla.
    """
    _jo, ua = _assembly_modules()
    before = {}
    try:
        o1, z1 = _global_z(joint, 1)
        o2, z2 = _global_z(joint, 2)
        if abs(z1.dot(z2)) < 1 - 1e-6:
            return False  # el eje no está parado sobre la cara: el solver lo acuesta solo
        part1 = ua.getMovingPart(joint.Reference1)
        part2 = ua.getMovingPart(joint.Reference2)
        joint.Suppressed = axis_joint.Suppressed = True
        try:
            libre1 = part1 is not None and not asm.isPartConnected(part1)
            libre2 = part2 is not None and not asm.isPartConnected(part2)
        finally:
            joint.Suppressed = axis_joint.Suppressed = False
        # se gira la pieza que no tienen otras relaciones (como en `unstick_perpendicular`)
        if libre2:
            moving, origin = part2, o2
        elif libre1:
            moving, origin = part1, o1
        else:
            return False
        turn_axis = z1.cross(FreeCAD.Vector(1, 0, 0))
        if turn_axis.Length < 1e-6:
            turn_axis = z1.cross(FreeCAD.Vector(0, 1, 0))
        # la otra pieza de la Tangente no gira con ella: si las dos están libres, la unión del eje
        # las ata y aparecería "abajo" de la que se mueve (revisión del 13/11)
        other = part1 if moving is part2 else part2
        parts = [moving]
        axis_joint.Suppressed = True
        try:
            parts += [p for p in asm.getDownstreamParts(moving, joint) if p is not other and p is not moving]
        except Exception:
            pass
        finally:
            axis_joint.Suppressed = False
        before = {p: p.Placement for p in parts}
        turn = FreeCAD.Placement(FreeCAD.Vector(), FreeCAD.Rotation(turn_axis, 90), origin)
        for p in parts:
            p.Placement = turn.multiply(p.Placement)
        ok = solve(asm) == 0
        if ok:
            o1, z1 = _global_z(joint, 1)
            o2, z2 = _global_z(joint, 2)
            ok = abs(z1.dot(z2)) < 1e-6
        if not ok:
            for p, plc in before.items():
                p.Placement = plc
            solve(asm)
        return ok
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Tangente con el eje parado: %s\n" % traceback.format_exc())
        try:
            for p, plc in before.items():
                p.Placement = plc
            if before:
                solve(asm)
        except Exception:
            pass
        return False


def _target_angle(key, joint, current):
    """El ángulo (grados) entre los ejes Z de las dos referencias que deja la relación, el más cercano
    a `current`; None si la relación no fija un ángulo."""
    if key == "angle":
        try:
            a = float(getattr(joint.Angle, "Value", joint.Angle))
        except Exception:
            return None
        options = (a, 180.0 - a)
    elif key in ("tangent", "perpendicular"):
        options = (90.0,)
    elif key in ("coincident", "distance", "parallel", "concentric"):
        options = (0.0, 180.0)
    else:
        return None
    return min(options, key=lambda t: abs(t - current))


def _free_side(asm, joint, extra=()):
    """(pieza que se mueve, la otra, n de su referencia) para girar sin romper otras relaciones: la
    que no tiene otras relaciones que la sujeten (como en los destrabes). None si no hay ninguna."""
    _jo, ua = _assembly_modules()
    part1 = ua.getMovingPart(joint.Reference1)
    part2 = ua.getMovingPart(joint.Reference2)
    quiet = [joint] + list(extra)
    old = [j.Suppressed for j in quiet]
    for j in quiet:
        j.Suppressed = True
    try:
        libre1 = part1 is not None and not asm.isPartConnected(part1)
        libre2 = part2 is not None and not asm.isPartConnected(part2)
    finally:
        for j, s in zip(quiet, old):
            j.Suppressed = s
    if libre2:
        return part2, part1, 2
    if libre1:
        return part1, part2, 1
    return None


def held_mates(asm, joint=None):
    """
    Las relaciones activas que hoy se cumplen, sin `joint` ni sus compañeras (#126). Se toma ANTES
    de crear o cambiar una relación: después, una de estas que no se cumpla es una que la nueva
    rompió. El resolvedor de FreeCAD a veces cumple la nueva rompiendo una anterior sin avisar; con
    dos relaciones que se contradicen activas, cada recálculo deja las piezas en otro lugar (Ctrl+Y
    no volvía a lo mismo). SW lo trata como "definido en exceso".
    """
    own = [joint] + companions(joint) if joint is not None else []
    out = []
    for j in joints_of(asm):
        if j in own or j.Suppressed or hasattr(j, "ObjectToGround"):
            continue
        try:
            if joint_satisfied(j):
                out.append(j)
        except Exception:
            pass
    return out


def _all_hold(joint, held):
    """La relación y las que se cumplían antes (`held_mates`) se cumplen. Una de antes que ya no se
    puede medir (borrada, referencia perdida) no cuenta."""
    if not joint_satisfied(joint):
        return False
    for j in held:
        try:
            if not joint_satisfied(j):
                return False
        except Exception:
            pass
    return True


def solve_joint(asm, joint, held=None):
    """
    Resolver después de crear o cambiar una relación de posición (#84). El solver de FreeCAD 1.1
    busca la posición en pasos chicos desde donde está la pieza y, desde algunos giros de arranque,
    se traba y da -1 aunque la relación tenga solución (Ángulo de 87° con un bloque girado 84°,
    Tangente con un perno girado 121°). SW la resuelve. Acá, si falla: la pieza libre de la relación
    se acerca (se la gira lo justo para que sus ejes ya formen el ángulo pedido) y se resuelve de
    nuevo; si tampoco, se prueban arranques girados 90° y 180° alrededor de los ejes de la
    referencia, del giro más chico al más grande, y queda el primero que resuelve. Si ninguno, todo
    vuelve a donde estaba y devuelve el error del solver. Las piezas fijas no se mueven nunca.
    `held`: las relaciones que se cumplían antes del cambio (`held_mates`, por defecto las de
    ahora): "resuelto" rompiendo alguna de ellas no cuenta (#126).
    """
    if held is None:
        held = held_mates(asm, joint)
    result = solve(asm)
    if result == 0 and _all_hold(joint, held):
        return 0
    try:
        # "resuelto" sin cumplirla (caras justo a 90°) también se trata como trabado
        return _rescue(asm, joint, result if result != 0 else -1, held)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Resolver desde otro arranque: %s\n" % traceback.format_exc())
        return result if result != 0 else -1  # "resuelto" sin cumplirse no es éxito (revisión de #126)


def _rescue(asm, joint, result, held=()):
    import math

    extra = companions(joint)
    side = _free_side(asm, joint, extra)
    if side is None:
        return result
    moving, other, n = side
    parts = [moving]
    quiet = [joint] + extra
    old = [j.Suppressed for j in quiet]
    for j in quiet:
        j.Suppressed = True
    try:
        parts += [p for p in asm.getDownstreamParts(moving, joint) if p is not other and p is not moving]
    except Exception:
        pass
    finally:
        for j, s in zip(quiet, old):
            j.Suppressed = s
    before = {p: p.Placement for p in parts}
    origin, zm = _global_z(joint, n)
    _o, zo = _global_z(joint, 3 - n)
    plc = _jcs_global(joint, n)
    turns = []
    current = math.degrees(zm.getAngle(zo))
    target = _target_angle(getattr(joint, PROP, ""), joint, current)
    if target is not None and abs(current - target) > 1e-6:
        axis = zm.cross(zo)
        if axis.Length < 1e-9:  # ejes paralelos: cualquier eje de costado sirve
            axis = plc.Rotation.multVec(FreeCAD.Vector(1, 0, 0))
        turns.append(FreeCAD.Rotation(axis, current - target))
    for ang in (90, -90, 180):
        for local in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            turns.append(FreeCAD.Rotation(plc.Rotation.multVec(FreeCAD.Vector(*local)), ang))
    for rot in turns:
        turn = FreeCAD.Placement(FreeCAD.Vector(), rot, origin)
        for p, plc0 in before.items():
            p.Placement = turn.multiply(plc0)
        if solve(asm) == 0 and _all_hold(joint, held):
            return 0
    for p, plc0 in before.items():
        p.Placement = plc0
    solve(asm)
    return result


MATE_ERROR = "SWUI_MateError"  # nombre estable: no cambiar. Texto del error de la relación ("" = sin error)
OVERDEFINED = "Definida en exceso: choca con otras relaciones."


def mate_error(joint):
    """El error que SW mostraría en rojo para esta relación ("" si no tiene)."""
    return getattr(joint, MATE_ERROR, "") or ""


def set_mate_error(joint, text):
    """
    Marcar (o desmarcar, con "") una relación con error, como SW la muestra en rojo. Con error,
    la unión de FreeCAD y sus compañeras quedan suprimidas: si quedaran activas, el resolvedor no
    resuelve NADA del ensamblaje (SW sí resuelve el resto).
    """
    if not hasattr(joint, MATE_ERROR) and text:
        joint.addProperty("App::PropertyString", MATE_ERROR, "Relación SW",
                          "Error de la relación, como lo muestra SW (LikeSolidWorks UI)")
        try:
            joint.setEditorMode(MATE_ERROR, 1)  # solo lectura
        except Exception:
            pass
    if hasattr(joint, MATE_ERROR) and getattr(joint, MATE_ERROR) != text:
        setattr(joint, MATE_ERROR, text)
    for j in [joint] + companions(joint):
        j.Suppressed = bool(text)


def _parts_of(joint):
    _jo, ua = _assembly_modules()
    out = []
    for prop in ("Reference1", "Reference2"):
        try:
            part = ua.getMovingPart(getattr(joint, prop))
        except Exception:
            part = None
        if part is not None:
            out.append(part)
    return out


def joint_satisfied(joint, tol=1e-4):
    """
    ¿La relación se cumple de verdad? El resolvedor de FreeCAD a veces dice "resuelto" sin
    cumplirla (caras justo a 90°, relaciones que se contradicen). Se mide con los sistemas de la
    unión: planos (Coincidente, Distancia, Paralela, Perpendicular, Ángulo) y ejes (Concéntrica).
    Las demás se dan por cumplidas. Una suprimida no cuenta.
    """
    import math

    if getattr(joint, "Suppressed", False):
        return True
    key = getattr(joint, PROP, "")
    kinds = _joint_kinds(joint)
    planes = kinds == ["plane", "plane"]
    axes = len(kinds) == 2 and all(k in ("cylinder", "cone", "circle", "line") for k in kinds)
    # con otras entidades (arista contra cara, cilindro contra cara, vértices...) los sistemas de
    # la unión no dicen nada simple: se confía en el resolvedor (revisión del 14/11)
    if not (planes or (key == "concentric" and axes)):
        return True
    try:
        o1, z1 = _global_z(joint, 1)
        o2, z2 = _global_z(joint, 2)
    except Exception:
        return True
    c = abs(z1.dot(z2))
    gap = abs((o2 - o1).dot(z1))
    if key == "coincident":
        return c > 1 - tol and gap < 1e-3
    if key == "distance":
        want = abs(float(getattr(joint.Distance, "Value", joint.Distance)))
        return c > 1 - tol and abs(gap - want) < 1e-3
    if key == "parallel":
        return c > 1 - tol
    if key == "perpendicular":
        return c < tol
    if key == "angle":
        want = math.radians(float(getattr(joint.Angle, "Value", joint.Angle)))
        return abs(abs(math.cos(z1.getAngle(z2))) - abs(math.cos(want))) < 1e-3
    if key == "concentric":
        d = o2 - o1
        off = (d - z1 * d.dot(z1)).Length
        return c > 1 - tol and off < 1e-3
    return True


def _joint_kinds(joint):
    """Qué es cada referencia de la unión: "plane", "cylinder", "line", "point"... (o nada)."""
    from swui.fork import mate_refs

    out = []
    for prop in ("Reference1", "Reference2"):
        ref = getattr(joint, prop, None)
        try:
            obj = mate_refs._target(ref)
            shape = mate_refs.local_shape(obj)
            out.append(kind_of(shape.getElement(mate_refs.split_sub(list(ref[1])[0])[1])))
        except Exception:
            out.append(None)
    return out


def components_of(asm):
    """Los componentes del ensamblaje, también los que están en carpetas (para volverlos a su lugar)."""
    out = []
    todo = list(getattr(asm, "Group", []))
    while todo:
        o = todo.pop(0)
        if o in out or o.TypeId in ("Assembly::JointGroup", "App::Origin") or hasattr(o, "JointType"):
            continue
        if o.TypeId == "App::DocumentObjectGroup":  # carpeta: lo de adentro
            todo.extend(getattr(o, "Group", []))
            continue
        if hasattr(o, "Placement") and (hasattr(o, "Shape") or o.TypeId.startswith("App::Link")
                                        or o.TypeId == "Assembly::AssemblyLink"):
            out.append(o)
    return out


def conflicting_mates(asm, joint):
    """
    Las relaciones que hay que romper para que se cumpla `joint` (la opción "Agregar esta relación
    y romper otras" de SW). Se prueban, de la más nueva a la más vieja, las relaciones activas que
    tocan alguna de sus piezas: primero de a una; si ninguna sola alcanza, se van sumando. Devuelve
    la lista (vacía si no hace falta romper nada) o None si ni rompiéndolas todas se cumple. No
    deja nada cambiado: cada relación vuelve a como estaba.
    """
    parts = set(_parts_of(joint))
    own = [joint] + companions(joint)
    candidates = []
    for j in reversed(joints_of(asm)):
        if j in own or getattr(j, PROP, "") == "tangent_axis" or j.Suppressed or hasattr(j, "ObjectToGround"):
            continue
        if parts & set(_parts_of(j)):
            candidates.append(j)
    placements = {p: p.Placement for p in components_of(asm)}

    def works(group):
        quiet = [x for j in group for x in [j] + companions(j)]
        old = [x.Suppressed for x in quiet]
        for x in quiet:
            x.Suppressed = True
        try:
            if solve_joint(asm, joint) != 0:  # con la ayuda de #84 (caras justo a 90°)
                return False
            # "resuelto" no alcanza: que se cumplan de verdad la nueva y las que siguen activas
            return all(joint_satisfied(j) for j in [joint] + candidates if j not in group)
        finally:
            for x, o in zip(quiet, old):
                x.Suppressed = o
            for p, plc in placements.items():
                p.Placement = plc

    try:
        if works([]):
            return []
        for j in candidates:
            if works([j]):
                return [j]
        for n in range(2, len(candidates) + 1):
            if works(candidates[:n]):
                return candidates[:n]
        return None
    finally:
        solve(asm)


def apply_overdefined(asm, joint, mode):
    """
    Lo que SW pregunta al aceptar una relación que sobredefine el ensamblaje:
    - "break": se cumple la nueva y las que chocan quedan con error (suprimidas, en rojo);
    - "error": la nueva queda con error ("definida en exceso") y el resto como estaba.
    Devuelve las relaciones rotas (con "break"). Si ni rompiendo se puede, queda como "error".
    """
    broken = []
    held = held_mates(asm, joint)  # antes de probar: las que se cumplen con la nueva apagada (#126)
    if mode == "break":
        set_mate_error(joint, "")
        found = conflicting_mates(asm, joint)
        if found is None:
            mode = "error"
        else:
            for j in found:
                set_mate_error(j, "Rota por la relación «%s»." % joint.Label)
            broken = found
    if mode == "break":
        if solve_joint(asm, joint, held) != 0 or not joint_satisfied(joint):
            for j in broken:  # no alcanzó: como "definir en exceso" (revisión del 14/11)
                set_mate_error(j, "")
            broken = []
            mode = "error"
    if mode == "error":
        set_mate_error(joint, OVERDEFINED)
        solve(asm)
    return broken


def try_unsuppress(asm, joint):
    """
    Quitar la supresión de una relación. Si tenía error (rota o definida en exceso), primero se
    prueba: si ahora se cumple, pierde el error; si no, queda suprimida y con su error (si quedara
    activa, el resolvedor no resolvería nada del ensamblaje, #76). True si quedó activa.
    """
    if not mate_error(joint):
        for j in [joint] + companions(joint):
            j.Suppressed = False
        return True
    start = {p: p.Placement for p in components_of(asm)}
    for j in [joint] + companions(joint):
        j.Suppressed = False
    if solve_joint(asm, joint) == 0 and joint_satisfied(joint):
        set_mate_error(joint, "")
        return True
    for j in [joint] + companions(joint):
        j.Suppressed = True
    for p, plc in start.items():
        p.Placement = plc
    solve(asm)
    return False


def ask_overdefined():
    """La pregunta de SW 2018 al aceptar una relación que no se puede cumplir. "break", "error" o
    None (Cancelar). Las pruebas la reemplazan por una respuesta fija."""
    import os

    auto = os.environ.get("FREEWORKS_SOBREDEFINE", "")
    if auto:  # corridas automáticas (pruebas de noche, la IA): sin ventanita; "error" o "cancelar"
        return "error" if auto == "error" else "break" if auto == "break" else None
    box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
    box.setWindowTitle("Relación de posición")
    box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
    box.setText("La relación de posición seleccionada no se ha podido crear correctamente. ¿Qué desea hacer?")
    brk = box.addButton("Agregar esta relación y romper otras relaciones para cumplirla",
                        QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    err = box.addButton("Agregar esta relación y definir en exceso el ensamblaje",
                        QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("Cancelar", QtWidgets.QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setInformativeText("Romper: las otras quedan con error. Definir en exceso: esta queda con error.")
    box.exec()
    clicked = box.clickedButton()
    return "break" if clicked is brk else "error" if clicked is err else None


def _jcs_global(joint, n):
    _jo, ua = _assembly_modules()
    return ua.getJcsGlobalPlc(getattr(joint, "Placement%d" % n), getattr(joint, "Reference%d" % n))


@contextlib.contextmanager
def quiet_solver():
    """
    Sin los errores en inglés del resolvedor de FreeCAD en el informe mientras FreeWorks resuelve
    (#76). Una relación que contradice a otra (la cara +Y del bloque contra la placa y, además, su
    cara -X paralela a la misma dirección) hace fallar al resolvedor con "Solve failed: invalid
    vector subscript" (o "iterNo > iterMax"), y la ayuda de #84 lo vuelve a probar desde otros
    arranques. SW no escribe nada: avisa en el panel que la relación sobredefine el ensamblaje. El
    que llama decide qué decir (devuelve el resultado del resolvedor).
    """
    changed = []
    try:
        for name in FreeCAD.Console.GetObservers():
            try:
                if FreeCAD.Console.GetStatus(name, "Err"):
                    FreeCAD.Console.SetStatus(name, "Err", False)
                    changed.append(name)
            except Exception:
                pass
        yield
    finally:
        for name in changed:
            try:
                FreeCAD.Console.SetStatus(name, "Err", True)
            except Exception:
                pass


def solve(asm):
    """Resolver el ensamblaje sin que se mueva ninguna pieza fija (#62): si el solver la movió y no
    se puede resolver de otra forma, devuelve -1 (como un error del solver)."""
    fixed = _grounded_placements(asm)
    try:
        with quiet_solver():
            result = asm.solve()
    except Exception:
        result = -1
    if not keep_grounded(asm, fixed):
        return -1
    return result


# --- Panel ---------------------------------------------------------------


class _SelObserver:
    def __init__(self, panel):
        from swui.fork import panel_guard

        self.panel = panel
        panel_guard.track(panel)

    def _notify(self):
        from swui.fork import panel_guard

        if not panel_guard.orphaned(self):  # FreeCAD cerró el panel sin avisar: ignorar
            self.panel.schedule()

    def addSelection(self, *_a):
        self._notify()

    def removeSelection(self, *_a):
        self._notify()

    def setSelection(self, *_a):
        self._notify()

    def clearSelection(self, *_a):
        self._notify()


class MatePanel:
    """PropertyManager 'Relación de posición'."""

    def __init__(self, asm, key=None, joint=None):
        self.asm = asm
        self.doc = asm.Document
        self.key = key
        self.joint = joint
        self.editing = joint is not None
        self.follow = not self.editing  # en edición, la selección no cambia las entidades
        self.entities = []  # [(comp, sub, kind, shape)]
        self.added = []
        self.flipped = False
        self.busy = False
        self.problem = ""  # aviso del último intento (relación que no se puede resolver)
        self.overdefined = False  # la pendiente sobredefine: al aceptar se pregunta (como SW)
        self.value = {"distance": None, "angle": None}
        if self.editing:
            for prop in ("Reference1", "Reference2"):
                ref = getattr(joint, prop)
                sub = ref[1][0] if ref[1] else ""
                shape = _global(ref[0], sub)
                self.entities.append((ref[0], sub, kind_of(shape) if sub.rsplit(".", 1)[-1] else "part", shape))
            self.key = key_of(joint) or "coincident"
            if self.key == "distance":
                self.value["distance"] = float(joint.Distance)
            elif self.key == "angle":
                self.value["angle"] = float(joint.Angle)
            self.doc.openTransaction("Editar relación de posición")
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self._selection_changed)
        self._build()
        self.observer = _SelObserver(self)
        try:
            FreeCADGui.Selection.addObserver(self.observer, FreeCADGui.Selection.ResolveMode.NoResolve)
        except Exception:
            FreeCADGui.Selection.addObserver(self.observer)
        try:
            FreeCADGui.Selection.setSelectionStyle(FreeCADGui.Selection.SelectionStyle.GreedySelection)
        except Exception:
            pass
        if self.follow:
            self._selection_changed()
        self._refresh()

    # --- interfaz

    def _build(self):
        from swui import paths
        from swui.compat import QtGui

        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(self.joint.Label if self.editing else LABEL)
        icon = paths.icon("sketch/m_coincident")
        if icon:
            self.form.setWindowIcon(QtGui.QIcon(icon))
        box = QtWidgets.QVBoxLayout(self.form)

        sel = QtWidgets.QGroupBox("Selecciones de relaciones de posición")
        sl = QtWidgets.QVBoxLayout(sel)
        from swui.fork import dress_up_panel as dp

        self.list = dp.pick_list(self.remove_current, self.clear, 44)
        self.list.setMaximumHeight(48)
        sl.addWidget(self.list)
        # arriba, a la vista (en SW el ✓ aparece junto al mouse)
        self.add_button = QtWidgets.QPushButton("Agregar relación (✓)")
        self.add_button.clicked.connect(self.add)
        sl.addWidget(self.add_button)
        box.addWidget(sel)

        std = QtWidgets.QGroupBox("Relaciones de posición estándar")
        # la elegida se ve hundida y celeste, como el botón apretado de SW
        std.setStyleSheet("QToolButton:checked { background: #cfe3f6; border: 1px solid #5b9bd5; }")
        grid = QtWidgets.QGridLayout(std)
        grid.setVerticalSpacing(1)
        self.buttons = {}
        for row, key in enumerate(ORDER):
            text, svg, _jt = MATES[key]
            b = QtWidgets.QToolButton()
            b.setText(text)
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
            path = paths.icon(svg)
            if path:
                b.setIcon(QtGui.QIcon(path))
            b.clicked.connect(lambda _on=False, k=key: self.set_key(k))
            grid.addWidget(b, row, 0)
            self.buttons[key] = b
        self.dist = self._spin(" mm", 0, 1e6)
        self.dist.valueChanged.connect(lambda v: self._value("distance", v))
        grid.addWidget(self.dist, ORDER.index("distance"), 1)
        self.angle = self._spin(" °", 0, 180)
        self.angle.valueChanged.connect(lambda v: self._value("angle", v))
        grid.addWidget(self.angle, ORDER.index("angle"), 1)
        box.addWidget(std)

        align = QtWidgets.QHBoxLayout()
        align.addWidget(QtWidgets.QLabel("Alineación:"))
        self.aligned = QtWidgets.QToolButton()
        self.aligned.setText("Alineada")
        self.anti = QtWidgets.QToolButton()
        self.anti.setText("Antialineada")
        for b, flip in ((self.aligned, False), (self.anti, True)):
            b.setCheckable(True)
            b.clicked.connect(lambda _on=False, f=flip: self.set_flipped(f))
            align.addWidget(b)
        align.addStretch(1)
        self.align_row = QtWidgets.QWidget()
        self.align_row.setLayout(align)
        box.addWidget(self.align_row)

        self.limits = QtWidgets.QGroupBox("Límites (concéntrica)")
        ll = QtWidgets.QGridLayout(self.limits)
        self.limit_boxes = {}
        rows = (("EnableLengthMin", "LengthMin", "Distancia mínima", " mm", -1e6, 1e6),
                ("EnableLengthMax", "LengthMax", "Distancia máxima", " mm", -1e6, 1e6),
                ("EnableAngleMin", "AngleMin", "Ángulo mínimo", " °", -360, 360),
                ("EnableAngleMax", "AngleMax", "Ángulo máximo", " °", -360, 360))
        for r, (enable, prop, text, suffix, low, high) in enumerate(rows):
            check = QtWidgets.QCheckBox(text)
            spin = self._spin(suffix, low, high)
            check.toggled.connect(lambda on, e=enable, p=prop, s=spin: self._limit(e, p, s, on))
            spin.valueChanged.connect(lambda v, e=enable, p=prop, c=check: self._limit(e, p, None, c.isChecked(), v))
            ll.addWidget(check, r, 0)
            ll.addWidget(spin, r, 1)
            self.limit_boxes[prop] = (check, spin, enable)
        box.addWidget(self.limits)

        done = QtWidgets.QGroupBox("Relaciones de posición agregadas")
        dl = QtWidgets.QVBoxLayout(done)
        self.done_list = QtWidgets.QListWidget()
        self.done_list.setMinimumHeight(40)
        dl.addWidget(self.done_list)
        self.done_group = done
        box.addWidget(done)

        self.message = QtWidgets.QLabel()
        self.message.setWordWrap(True)
        box.addWidget(self.message)
        box.addStretch(1)

    @staticmethod
    def _spin(suffix, low, high):
        s = QtWidgets.QDoubleSpinBox()
        s.setDecimals(2)
        s.setRange(low, high)
        s.setSuffix(suffix)
        s.setKeyboardTracking(False)
        return s

    def _refresh(self):
        kinds = [e[2] for e in self.entities]
        keys = applicable(kinds) if len(self.entities) == 2 else []
        self.list.clear()
        for comp, _sub, kind, _shape in self.entities:
            self.list.addItem(describe(kind, comp.Label))
        for key, b in self.buttons.items():
            b.setEnabled(key in keys)
            b.setChecked(key == self.key and self.joint is not None)
        self._quiet(self.dist, self.value["distance"] if self.value["distance"] is not None else 0)
        self._quiet(self.angle, self.value["angle"] if self.value["angle"] is not None else 0)
        self.dist.setEnabled(self.key == "distance" and self.joint is not None)
        self.angle.setEnabled(self.key == "angle" and self.joint is not None)
        flip = self.joint is not None and self.key in FLIPPABLE
        self.align_row.setVisible(flip)
        self.aligned.setChecked(not self.flipped)
        self.anti.setChecked(self.flipped)
        self.limits.setVisible(self.joint is not None and self.key == "concentric")
        if self.joint is not None and self.key == "concentric":
            for prop, (check, spin, enable) in self.limit_boxes.items():
                check.blockSignals(True)
                check.setChecked(bool(getattr(self.joint, enable, False)))
                check.blockSignals(False)
                try:
                    self._quiet(spin, float(getattr(self.joint, prop)))
                except Exception:
                    pass
        self.add_button.setVisible(not self.editing)
        self.add_button.setEnabled(self.joint is not None)
        self.done_group.setVisible(bool(self.added))
        self.done_list.clear()
        self.done_list.addItems(self.added)
        self._hint(kinds)

    @staticmethod
    def _quiet(spin, value):
        spin.blockSignals(True)
        spin.setValue(value)
        spin.blockSignals(False)

    def _hint(self, kinds, problem=""):
        problem = problem or getattr(self, "problem", "")  # el último aviso sigue hasta que cambie algo
        if problem:
            text = problem
        elif not self.entities:
            text = "Elija dos caras, aristas o vértices de dos componentes distintos."
        elif len(self.entities) == 1:
            text = "Elija la segunda entidad, en otro componente."
        elif len(self.entities) > 2:
            text = "Hay más de dos entidades elegidas: quite las que sobran."
        elif self.entities[0][0] is self.entities[1][0]:
            text = "Las dos entidades son del mismo componente: elija una de otro."
        elif "attached" in kinds:
            text = ("Ese plano/eje está apoyado en una pieza y FreeCAD no lo toma en relaciones: elija la "
                    "cara de la pieza y use Distancia (o un plano hecho sobre el origen del ensamblaje).")
        elif self.joint is not None and not self.editing:
            text = "Revise la vista y presione Agregar (o elija otra relación)."
        else:
            text = ""
        self.message.setText(text)
        self.message.setVisible(bool(text))

    # --- selección

    def schedule(self):
        if not self.busy:
            self.timer.start()

    def _selection_changed(self):
        from swui.fork import panel_guard

        # el aviso diferido puede llegar con el panel ya cerrado por otro comando: refrescaba una
        # lista borrada (RuntimeError en el informe, #33)
        if self.busy or not self.follow or panel_guard.orphaned(self.observer):
            return
        entities = entities_from_selection(self.asm)
        same = [(e[0].Name, e[1]) for e in entities] == [(e[0].Name, e[1]) for e in self.entities]
        if same:
            return
        if self.joint is not None:
            self._discard()
        self.problem = ""
        self.entities = entities
        self.flipped = False
        self.value = {"distance": None, "angle": None}
        if self.key is not None and len(entities) == 2:
            keys = applicable([e[2] for e in entities])
            if self.key not in keys:
                self.key = None
        self._try_build()
        self._refresh()

    def _ready(self):
        return len(self.entities) == 2 and self.entities[0][0] is not self.entities[1][0]

    def _try_build(self):
        if not self._ready():
            return
        keys = applicable([e[2] for e in self.entities])
        if not keys:
            return
        if self.key not in keys:
            self.key = keys[0]
        self._build_joint()

    def _build_joint(self, label=None):
        key = self.key
        if key in ("distance", "angle") and self.value[key] is None:
            self.value[key] = current_value(key, [e[3] for e in self.entities])
        self.busy = True
        problem = self.problem = ""
        self.overdefined = False
        try:
            if not self.editing:
                self.doc.openTransaction(LABEL)
            start = {o: o.Placement for o in components_of(self.asm)}
            held = held_mates(self.asm)  # antes de crearla: FreeCAD ya resuelve al crearla (#126)
            self.joint = create_joint(self.asm, key, [(e[0], e[1]) for e in self.entities],
                                      self.value.get(key), label, rescue=False)
            if self.flipped and key in FLIPPABLE:
                flip_one_part(self.asm, self.joint)
            if solve_joint(self.asm, self.joint, held) != 0 or not joint_satisfied(self.joint):
                # nueva o editada, como SW: "Definido en exceso" mientras se elige; al aceptar pregunta qué hacer.
                # Hasta entonces queda suprimida (si quedara activa, el resolvedor no resuelve
                # nada y cada recálculo vuelve a fallar, #76)
                problem = ("Esta relación sobredefine el ensamblaje (definido en exceso): choca con "
                           "otra relación o con una pieza fija. Al aceptar se pregunta qué hacer, "
                           "como en SW; o elija otro tipo de relación u otras entidades.")
                for j in [self.joint] + companions(self.joint):
                    j.Suppressed = True
                self.overdefined = True
                for o, plc in start.items():  # como SW: mientras se elige no se mueve nada
                    o.Placement = plc
                solve(self.asm)
            with quiet_solver():  # el recálculo vuelve a resolver (#76)
                self.doc.recompute()
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Relación de posición:\n%s\n" % traceback.format_exc())
            problem = "No se pudo crear la relación."
        finally:
            self.busy = False
        self.problem = problem
        self._hint([e[2] for e in self.entities], problem)

    def _discard(self):
        """Saca la relación pendiente (en edición: la reemplazada se recupera al cancelar)."""
        self.busy = True
        try:
            if self.editing:
                if self.joint is not None and self.doc.getObject(self.joint.Name) is not None:
                    self.doc.removeObject(self.joint.Name)
            else:  # aunque no haya cambios: si no, el paso queda abierto (#60)
                safe_ops.end_step(self.doc, abort=True)
        finally:
            self.joint = None
            self.busy = False

    # --- botones

    def set_key(self, key):
        if not self._ready() or key == self.key and self.joint is not None:
            self._refresh()
            return
        label = self.joint.Label if (self.editing and self.joint is not None) else None
        if label and key != self.key:
            label = next_label({j.Label for j in joints_of(self.asm) if j is not self.joint}, MATES[key][0])
        self._discard()
        self.key = key
        self._build_joint(label)
        self._refresh()

    def set_flipped(self, flipped):
        if self.joint is None or flipped == self.flipped:
            self._refresh()
            return
        self.flipped = flipped
        if self.overdefined:  # suprimida: se arma de nuevo con la otra alineación
            self._rebuild()
            return
        try:
            held = held_mates(self.asm, self.joint)
            start = {o: o.Placement for o in components_of(self.asm)}
            flip_one_part(self.asm, self.joint)
            if solve_joint(self.asm, self.joint, held) != 0:
                # con la otra alineación choca con otra relación: las piezas, donde estaban, y se arma de
                # nuevo: queda "definida en exceso" como al crearla (revisión de #126)
                for o, plc in start.items():
                    o.Placement = plc
                self._rebuild()
                return
            with quiet_solver():
                self.doc.recompute()
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Alineación:\n%s\n" % traceback.format_exc())
        self._refresh()

    def _rebuild(self):
        label = self.joint.Label if (self.editing and self.joint is not None) else None
        self._discard()
        self._build_joint(label)
        self._refresh()

    def _value(self, key, value):
        self.value[key] = value
        if self.joint is None or self.key != key:
            return
        if self.overdefined:  # suprimida: con el valor nuevo quizás ya se cumple
            self._rebuild()
            return
        try:
            prop = "Distance" if key == "distance" else "Angle"
            before = getattr(self.joint, prop)
            held = held_mates(self.asm, self.joint)
            start = {o: o.Placement for o in components_of(self.asm)}
            with quiet_solver():  # cambiar el valor ya resuelve (lo nativo, #76)
                setattr(self.joint, prop, value)
            problem = ""
            if solve_joint(self.asm, self.joint, held) != 0:
                # como SW: un valor imposible no se aplica; vuelve el anterior (#76)
                problem = "FreeCAD no puede resolver ese valor; quedó el anterior."
                with quiet_solver():
                    setattr(self.joint, prop, before)
                for o, plc in start.items():  # las piezas, donde estaban (revisión de #126)
                    o.Placement = plc
                solve_joint(self.asm, self.joint, held)
                self.value[key] = float(getattr(before, "Value", before))
                self._refresh()
            with quiet_solver():
                self.doc.recompute()
            self.problem = problem
            self._hint([e[2] for e in self.entities], problem)
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Valor de la relación:\n%s\n" % traceback.format_exc())

    def _limit(self, enable, prop, spin, on, value=None):
        if self.joint is None:
            return
        try:
            setattr(self.joint, enable, bool(on))
            if value is not None:
                setattr(self.joint, prop, value)
            elif spin is not None and on:
                setattr(self.joint, prop, spin.value())
            solve(self.asm)
            self.doc.recompute()
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Límites:\n%s\n" % traceback.format_exc())

    def remove_current(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.entities):
            comp, sub = self.entities[row][0], self.entities[row][1]
            self._start_following()
            try:
                FreeCADGui.Selection.removeSelection(self.doc.Name, self.asm.Name, "%s.%s" % (comp.Name, sub))
            except Exception:
                pass
            self.schedule()

    def clear(self):
        self._start_following()
        FreeCADGui.Selection.clearSelection()
        self.schedule()

    def _start_following(self):
        """En edición, borrar las selecciones deja elegir entidades nuevas."""
        if not self.follow:
            self.follow = True
            self._discard()
            self.entities = []

    def _settle_overdefined(self, answer="ask"):
        """Si la pendiente sobredefine: la pregunta de SW. False si el usuario eligió Cancelar (se
        saca la pendiente y la selección y el panel sigue, como SW)."""
        if not (self.overdefined and self.joint is not None):
            return True
        if answer == "ask":
            answer = ask_overdefined()
        if answer is None:
            self._discard()
            self.overdefined = False
            self.problem = ""
            self.entities = []
            self.busy = True
            try:
                FreeCADGui.Selection.clearSelection()
            finally:
                self.busy = False
            self._refresh()
            return False
        broken = apply_overdefined(self.asm, self.joint, answer)
        self.overdefined = False
        self.problem = ""
        if broken:
            FreeCAD.Console.PrintWarning("Relación de posición «%s»: quedaron con error %s.\n" % (
                self.joint.Label, ", ".join("«%s»" % j.Label for j in broken)))
        return True

    def add(self):
        """✓: confirma la pendiente y deja el panel listo para la siguiente."""
        if self.joint is None or self.editing:
            return
        if not self._settle_overdefined():
            return
        self.busy = True
        try:
            safe_ops.end_step(self.doc)
            self.added.append(self.joint.Label)
            self.joint = None
            self.entities = []
            self.key = None
            self.flipped = False
            self.value = {"distance": None, "angle": None}
            FreeCADGui.Selection.clearSelection()
        finally:
            self.busy = False
        self._refresh()

    # --- diálogo de tareas

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel

    def accept(self):
        answer = "ask"
        if self.editing and self.overdefined and self.joint is not None and self._ready():
            answer = ask_overdefined()
            if answer is None:  # al editar, Cancelar deja la relación como estaba (revisión 14/11)
                return self.reject()
        if self.joint is not None and self._ready() and not self._settle_overdefined(answer):
            return False  # Cancelar en la pregunta de SW: el panel sigue abierto
        self.busy = True
        if self.joint is not None and not self._ready():
            self._discard()
        safe_ops.end_step(self.doc)  # aunque no haya cambios (#60)
        self._close()
        return True

    def reject(self):
        self.busy = True
        if self.editing:
            safe_ops.end_step(self.doc, abort=True)
        else:
            self._discard()
        self._close()
        return True

    def _close(self):
        global _panel
        try:
            FreeCADGui.Selection.removeObserver(self.observer)
        except Exception:
            pass
        try:
            FreeCADGui.Selection.setSelectionStyle(FreeCADGui.Selection.SelectionStyle.NormalSelection)
        except Exception:
            pass
        try:
            self.asm.recompute(True)
        except Exception:
            pass
        FreeCADGui.Control.closeDialog()
        FreeCADGui.Selection.clearSelection()
        _panel = None


def start(key=None, joint=None):
    """Abre el panel (key: relación elegida de antemano, joint: relación a editar)."""
    global _panel
    asm = ensure_active()
    if asm is None:
        FreeCAD.Console.PrintWarning("[SWUI] Relación de posición: abra o active un ensamblaje primero.\n")
        return None
    try:
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    try:
        _panel = MatePanel(asm, key, joint)
        FreeCADGui.Control.showDialog(_panel)
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Panel de relaciones:\n%s\n" % traceback.format_exc())
        _panel = None
    return _panel


# --- Doble clic sobre una relación y botones del panel del original ---------------


def _wrap_double_click():
    try:
        jo, _ua = _assembly_modules()
    except Exception:
        return
    vp = jo.ViewProviderJoint
    if getattr(vp.doubleClicked, "_swui_mates", False):
        return
    original = vp.doubleClicked

    def doubleClicked(self, vobj, _original=original):
        try:
            joint = vobj.Object
            if key_of(joint) is not None and _in_swui() and tools_on():  # apagado: el diálogo de FreeCAD
                # cerrar sin cancelar: cancelar deshacía también lo pendiente de antes (al salir de
                # un croquis del que dependen piezas, FreeCAD las vuelve a mostrar; cancelando,
                # quedaban ocultas: visto 2026-10-30 con el croquis de un taladro de ensamblaje)
                FreeCAD.closeActiveTransaction()
                asm = joint.Proxy.getAssembly(joint)
                if asm is not None and active_assembly() != asm:
                    vobj.Document.setEdit(asm)
                if start(joint=joint) is not None:
                    return True
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Editar relación:\n%s\n" % traceback.format_exc())
        return _original(self, vobj)

    doubleClicked._swui_mates = True
    vp.doubleClicked = doubleClicked


# claves del panel del original -> las nuestras (las demás siguen con el diálogo de FreeCAD)
ORIGINAL_KEYS = {"coincident": "coincident", "parallel": "parallel", "perpendicular": "perpendicular",
                 "concentric": "concentric", "distance": "distance", "angle": "angle", "tangent": "tangent"}


def _wrap_original_panel():
    from swui import assembly_mates as am

    if getattr(am.run_mate, "_swui_mates", False):
        return
    # (el test lee las tuplas "Comando", "texto" como botones de la cinta: esta va armada aparte)
    am.MATES.setdefault("tangent", tuple(["Assembly_CreateJointDistance", "Tangente", "sketch/rel_tangent"]))
    original_run, original_suggest = am.run_mate, am.suggest

    def run_mate(key, _original=original_run):
        if key in ORIGINAL_KEYS and _in_swui() and tools_on():
            start(ORIGINAL_KEYS[key])
            return
        _original(key)

    def suggest(elements, _original=original_suggest):
        keys = _original(elements)
        if len(elements) == 2 and "tangent" in applicable([e.kind for e in elements]) and "tangent" not in keys:
            keys = list(keys)
            keys.insert(1 if keys and keys[0] == "concentric" else 0, "tangent")
            if "coincident" in keys and "plane" in {e.kind for e in elements}:
                keys.remove("coincident")  # cara plana con cilindro: coincidente no existe en SW
        return keys

    run_mate._swui_mates = suggest._swui_mates = True
    am.run_mate, am.suggest = run_mate, suggest


def _in_swui():
    try:
        from swui.fork import feature_tree

        return feature_tree._in_workbench()
    except Exception:
        return True


# --- Clic derecho: Fijar / Flotar / Ver relaciones ----------------------------------


def selected_component():
    """(ensamblaje, componente) si lo elegido es un componente del ensamblaje activo."""
    asm = active_assembly()
    if asm is None:
        return None, None
    try:
        sels = FreeCADGui.Selection.getSelectionEx("", 0)
    except Exception:
        return asm, None
    _jo, ua = _assembly_modules()
    for sel in sels:
        subs = list(sel.SubElementNames or []) or [""]
        for sub in subs:
            try:
                comp, _rel = ua.getComponentReference(asm, sel.Object, sub)
            except Exception:
                comp = None
            if comp is None and sel.Object in asm.Group and hasattr(sel.Object, "LinkedObject"):
                comp = sel.Object
            if comp is not None and comp.TypeId != "App::FeaturePython":
                return asm, comp
    return asm, None


def selected_components():
    """(ensamblaje, [componentes]) de todo lo elegido, sin repetir (varios elegidos: E1, 15/11)."""
    asm = active_assembly()
    if asm is None:
        return None, []
    try:
        sels = FreeCADGui.Selection.getSelectionEx("", 0)
    except Exception:
        return asm, []
    _jo, ua = _assembly_modules()
    out = []
    for sel in sels:
        for sub in (list(sel.SubElementNames or []) or [""]):
            try:
                comp, _rel = ua.getComponentReference(asm, sel.Object, sub)
            except Exception:
                comp = None
            if comp is None and sel.Object in asm.Group and hasattr(sel.Object, "LinkedObject"):
                comp = sel.Object
            if comp is not None and comp.TypeId != "App::FeaturePython" and comp not in out:
                out.append(comp)
    return asm, out


def set_grounded(asm, comps, flag):
    """
    Fija (flag True) o suelta los componentes que hagan falta, en un solo paso de deshacer (E1).
    Usa Fijar de FreeCAD (Assembly_ToggleGrounded) sobre los que cambian; la selección queda como
    estaba. Devuelve los que cambiaron.
    """
    todo = [c for c in comps if (grounded_joint(asm, c) is None) == bool(flag)]
    if not todo:
        return []
    before = [(s.DocumentName, s.ObjectName, list(s.SubElementNames))
              for s in FreeCADGui.Selection.getSelectionEx("", 0)]
    doc = asm.Document
    try:
        # el comando de FreeCAD abre su propio paso de deshacer para todo lo elegido
        FreeCADGui.Selection.clearSelection()
        for c in todo:
            FreeCADGui.Selection.addSelection(doc.Name, asm.Name, c.Name + ".")
        FreeCADGui.runCommand("Assembly_ToggleGrounded")
    finally:
        FreeCADGui.Selection.clearSelection()
        for d, o, subs in before:
            for s in (subs or [""]):
                FreeCADGui.Selection.addSelection(d, o, s)
    return todo


class _CompCommand:
    menu = ""
    tip = ""

    def GetResources(self):
        return {"MenuText": self.menu, "ToolTip": self.tip}

    def IsActive(self):
        return tools_on() and self.applies()

    def applies(self):
        asm, comp = selected_component()
        return comp is not None


class _FixCommand(_CompCommand):
    menu = "Fijar"
    tip = "Fija el componente en su lugar (como Fijar de SW)"

    def applies(self):
        asm, comps = selected_components()
        if len(comps) > 1:  # varios (E1): si falta fijar alguno
            return any(grounded_joint(asm, c) is None for c in comps)
        asm, comp = selected_component()
        return comp is not None and grounded_joint(asm, comp) is None

    def Activated(self):
        asm, comps = selected_components()
        if len(comps) > 1:
            set_grounded(asm, comps, True)
            return
        FreeCADGui.runCommand("Assembly_ToggleGrounded")


class _FloatCommand(_CompCommand):
    menu = "Flotar"
    tip = "Libera el componente fijo para que se mueva con sus relaciones (como Flotar de SW)"

    def applies(self):
        asm, comps = selected_components()
        if len(comps) > 1:
            return any(grounded_joint(asm, c) is not None for c in comps)
        asm, comp = selected_component()
        return comp is not None and grounded_joint(asm, comp) is not None

    def Activated(self):
        asm, comps = selected_components()
        if len(comps) > 1:
            set_grounded(asm, comps, False)
            return
        FreeCADGui.runCommand("Assembly_ToggleGrounded")


class _ViewMatesCommand(_CompCommand):
    menu = "Ver relaciones de posición"
    tip = "Selecciona en el árbol las relaciones de posición del componente"

    def Activated(self):
        asm, comps = selected_components()  # con varios (E1): las de todos
        if not comps:
            return
        found = []
        for comp in comps:
            found += [j for j in mates_of(asm, comp) if j not in found]
        FreeCADGui.Selection.clearSelection()
        for j in found:
            FreeCADGui.Selection.addSelection(j)
        if not found:
            FreeCAD.Console.PrintMessage("[SWUI] %s no tiene relaciones de posición.\n"
                                         % ", ".join(c.Label for c in comps))


class _MateCommand:
    def GetResources(self):
        from swui import paths

        return {"MenuText": "Relación de posición",
                "ToolTip": "Relaciones de posición como SW: elija dos entidades, revise y Agregar; "
                           "el panel queda abierto para la siguiente",
                "Pixmap": paths.icon("sketch/m_coincident") or ""}

    def IsActive(self):
        doc = FreeCAD.ActiveDocument
        return doc is not None and tools_on() and bool(_assemblies(doc))

    def Activated(self):
        start()


class _Manipulator:
    def modifyContextMenu(self, recipient):
        try:
            from swui.fork import context_menus as cm

            anchor = cm.context_anchor(recipient)
            if anchor is None or not _in_swui() or not tools_on():
                return []
            asm, comp = selected_component()
            if comp is None:
                return []
            commands = [FLOAT if grounded_joint(asm, comp) is not None else FIX, VIEW_MATES, "Separator"]
            return [{"insert": c, "menuItem": anchor} for c in commands]
        except Exception:
            return []


# --- Cinta ----------------------------------------------------------------


def install_ribbon():
    """Botón grande 'Relación de posición' y las uniones de FreeCAD en un menú al lado."""
    from swui import ribbon_layout

    groups = ribbon_layout.BAUGRUPPE[1]
    for group in groups:
        if any(isinstance(e, tuple) and e[0] == COMMAND for e in group):
            return
    for gi, group in enumerate(groups):
        natives = [e for e in group if isinstance(e, tuple) and e[0].startswith("Assembly_CreateJoint")]
        if not natives:
            continue
        rest = [e for e in group if e not in natives]
        flyouts = [e for e in rest if isinstance(e, dict) and "flyout" in e]
        first = flyouts[0]["flyout"] if flyouts else []
        merged = {"flyout": natives + [e for e in first if e not in natives]}
        groups[gi] = [("SWUI_Mate", "Relación de\nposición", {"svg": "sketch/m_coincident"}), merged] + flyouts[1:]
        return


def install():
    global _installed
    if _installed:
        return
    for name, cmd in ((COMMAND, _MateCommand()), (FIX, _FixCommand()), (FLOAT, _FloatCommand()),
                      (VIEW_MATES, _ViewMatesCommand())):
        try:
            FreeCADGui.addCommand(name, cmd)
        except Exception:
            pass  # ya registrado
    install_ribbon()
    try:
        _wrap_original_panel()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Panel de relaciones del original:\n%s\n" % traceback.format_exc())
    _wrap_double_click()
    FreeCAD.addDocumentObserver(_CompanionObserver())
    try:
        _hook_joint_delete()
    except ImportError:
        # sin el banco Ensamblaje cargado todavía (o en la prueba de carga): se engancha al crear
        # la primera Tangente (`_tangent_axis`)
        FreeCAD.Console.PrintLog("[SWUI fork] Borrar relaciones: Ensamblaje no disponible todavía.\n")
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Borrar relaciones:\n%s\n" % traceback.format_exc())
    if hasattr(FreeCADGui, "addWorkbenchManipulator"):
        FreeCADGui.addWorkbenchManipulator(_Manipulator())
    _installed = True
