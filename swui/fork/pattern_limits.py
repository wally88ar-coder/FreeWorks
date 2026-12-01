# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Cuántas copias puede calcular FreeCAD en una matriz lineal o circular sin quedarse colgado (#90, #142).

Medido en esta PC (30/11, FreeCAD 1.1.4): una matriz circular de un agujero Ø6 cuyas copias se pisan
entre sí tarda 2,7 s con 50 instancias, 25 s con 100, 723 s con 200 y no termina con 500. Con copias
separadas (una chapa perforada) cientos andan bien. Por eso hay dos topes:
- MAX_INSTANCES: nunca más que esto (#90);
- MAX_OVERLAPPING: si las copias se pisan entre sí, no más que esto (#142).
Decisión del usuario (30/11): frenar solo cuando las copias se superponen, no bajar el tope general.

Si no se puede saber la dirección, el eje o el tamaño de lo copiado, no se frena (como antes).

Funciones públicas (las usa el panel y la IA; se pueden llamar desde un guion):
- `copies_problem(...)`: el aviso para una matriz descrita con sus datos, sin tocar nada;
- `problem_for(obj)`: lo mismo para una operación de matriz que ya existe (lee sus propiedades).
Todo en las coordenadas del Cuerpo (las de las operaciones y sus referencias).
"""

import math

import FreeCAD

MAX_INSTANCES = 1000
MAX_OVERLAPPING = 50
TOL = 1e-6

LINEAR = "PartDesign::LinearPattern"
POLAR = "PartDesign::PolarPattern"


def too_many_message(n):
    return ("Son demasiadas instancias (%d): FreeCAD tardaría muchísimo en calcularlas. Use "
            "hasta %d." % (n, MAX_INSTANCES))


def overlapping_message(n):
    return ("Las %d instancias se pisan entre sí: FreeCAD tardaría minutos en calcularlas (o no "
            "terminaría). Use hasta %d instancias que se pisen, o sepárelas más." % (n, MAX_OVERLAPPING))


# --- Geometría (sin documento) ---------------------------------------------------------


def _local_box(shape, rotation, origin=None):
    """Caja de la forma vista en otro sistema (girado con `rotation`, que lleva sus ejes X/Y/Z a la pieza, y
    con el origen en `origin`): así el ancho a lo largo de una dirección oblicua no sale agrandado."""
    s = shape.copy()
    move = FreeCAD.Placement(-(origin or FreeCAD.Vector()), FreeCAD.Rotation())
    s.transformShape((FreeCAD.Placement(FreeCAD.Vector(), rotation.inverted()) * move).toMatrix())
    try:
        return s.optimalBoundingBox()
    except Exception:
        return s.BoundBox


def _shapes(shapes):
    if shapes is None:
        return []
    return [shapes] if hasattr(shapes, "isNull") else [s for s in shapes if s is not None and not s.isNull()]


def linear_overlap(shapes, direction, step):
    """¿Dos copias seguidas de alguna de las formas, corridas `step` mm en la dirección, se pisan? Cada
    forma (cada operación copiada) por separado: dos agujeros separados copiados se intercalan."""
    if direction is None:
        return False
    d = FreeCAD.Vector(direction)
    if d.Length < TOL:
        return False
    d.normalize()
    rot = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), d)  # X -> d
    return any(abs(step) < _local_box(s, rot).XLength - TOL for s in _shapes(shapes))


def polar_step(angle, count, equal):
    """Ángulo entre copias, como lo calcula FreeCAD: 'Separación igual' reparte el ángulo total
    (360° entre `count`; otro ángulo, entre `count - 1`); sin tildar, el ángulo ya es entre copias."""
    if not equal:
        return angle
    if abs(angle - 360.0) < TOL:
        return angle / count
    return angle / (count - 1) if count > 1 else angle


def polar_overlap(shapes, point, axis, step, count):
    """¿Dos copias seguidas de alguna de las formas, giradas `step` grados alrededor del eje, se pisan?
    Se mide con la punta más cercana al eje (unas aletas radiales se pisan adentro aunque afuera no) y el
    ancho de la forma en la dirección del giro. También si la matriz da más de una vuelta (las copias caen
    unas sobre otras) o si la forma toca el eje."""
    if axis is None or point is None:
        return False
    a = FreeCAD.Vector(axis)
    if a.Length < TOL:
        return False
    a.normalize()
    shapes = _shapes(shapes)
    if not shapes:
        return False
    if count > 1 and abs(step) * (count - 1) >= 360.0 - TOL:
        return True
    p = FreeCAD.Vector(point)
    s = abs(step) % 360.0
    s = min(s, 360.0 - s)
    for shape in shapes:
        rel = shape.BoundBox.Center - p
        radial = rel - a * rel.dot(a)
        if radial.Length < TOL:
            return True
        x = FreeCAD.Vector(radial).normalize()
        y = a.cross(x)
        box = _local_box(shape, FreeCAD.Rotation(x, y, a, "ZXY"), p)  # X hacia afuera, Y en el giro, Z el eje
        r_min = box.XMin
        if r_min <= TOL:
            return True
        if 2.0 * r_min * math.sin(math.radians(s) / 2.0) < box.YLength - TOL:
            return True
    return False


def copies_problem(total, overlap):
    """El aviso (texto en castellano) o "" si se puede calcular."""
    if total > MAX_INSTANCES:
        return too_many_message(total)
    if total > MAX_OVERLAPPING and overlap:
        return overlapping_message(total)
    return ""


# --- Del documento ---------------------------------------------------------------------


def base_of(obj):
    """La pieza de antes de la matriz: su BaseFeature, o (recién creada, antes de recalcular, cuando
    FreeCAD todavía no la puso) la operación anterior del Cuerpo."""
    base = getattr(obj, "BaseFeature", None)
    if base is not None:
        return base
    try:
        group = list(obj.getParentGeoFeatureGroup().Group)
        i = group.index(obj)
    except Exception:
        return None
    for prev in reversed(group[:i]):
        if prev.isDerivedFrom("PartDesign::Feature"):
            return prev
    return None


def originals_shapes(originals, base=None, whole=False):
    """Lo que se copia, en coordenadas del Cuerpo: la pieza entera (Sólidos / Whole shape) o cada operación
    (su forma agregada o quitada, ubicada con su Placement). None si no se sabe."""
    if whole:
        try:
            shape = base.Shape if base is not None else None
        except Exception:
            shape = None
        return [shape] if shape is not None and not shape.isNull() else None
    out = []
    for f in originals or []:
        try:
            shape = f.AddSubShape
        except Exception:
            return None  # algo que no es una operación de agregar/quitar: no se sabe su tamaño
        if shape is None or shape.isNull():
            return None
        shape = shape.copy()
        shape.transformShape(f.Placement.toMatrix())
        out.append(shape)
    return out or None


def _sketch_axis(obj, sub):
    local = {"H_Axis": FreeCAD.Vector(1, 0, 0), "V_Axis": FreeCAD.Vector(0, 1, 0),
             "N_Axis": FreeCAD.Vector(0, 0, 1)}.get(sub)
    if local is None:
        return None
    pl = obj.Placement
    return pl.Base, pl.Rotation.multVec(local)


def ref_line(ref):
    """(punto, dirección) de una referencia de matriz: arista recta (su dirección), arista circular (su
    eje), cara o plano (su normal), eje del origen o de un croquis. None si no se sabe."""
    try:
        obj, subs = ref
    except Exception:
        return None
    if obj is None:
        return None
    sub = subs[0] if subs else ""
    if sub in ("H_Axis", "V_Axis", "N_Axis"):
        return _sketch_axis(obj, sub)
    import Part

    try:
        shape = Part.getShape(obj, sub, needSubElement=True) if sub else Part.getShape(obj)
    except Exception:
        return None
    if shape is None or shape.isNull():
        return None
    if shape.ShapeType in ("Compound", "Shell", "Wire") and len(shape.Edges) == 1 and not shape.Faces:
        shape = shape.Edges[0]
    if shape.ShapeType in ("Compound", "Shell") and len(shape.Faces) == 1:
        shape = shape.Faces[0]
    try:
        if shape.ShapeType == "Edge":
            curve = shape.Curve
            kind = type(curve).__name__
            if kind in ("Line", "LineSegment"):
                if len(shape.Vertexes) >= 2:
                    p0, p1 = shape.Vertexes[0].Point, shape.Vertexes[-1].Point
                    return p0, p1 - p0
                return curve.Location, curve.Direction  # eje del origen: recta infinita, sin puntas
            if kind in ("Circle", "ArcOfCircle"):
                return curve.Center, curve.Axis
            return None
        if shape.ShapeType == "Face":
            surface = shape.Surface
            if type(surface).__name__ == "Plane":  # también los planos del origen (infinitos)
                return surface.Position, surface.Axis
            u0, u1, v0, v1 = shape.ParameterRange
            uv = ((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            return shape.valueAt(*uv), shape.normalAt(*uv)
    except Exception:
        return None
    return None


def problem_for(obj):
    """El aviso para una matriz lineal o circular que ya existe (con sus propiedades puestas, antes o
    después de recalcular), o "" si se puede calcular o si no es una matriz."""
    kind = getattr(obj, "TypeId", "")
    if kind not in (LINEAR, POLAR):
        return ""
    whole = getattr(obj, "TransformMode", "") == "Whole shape"
    shapes = originals_shapes(list(obj.Originals), base_of(obj), whole)
    if kind == LINEAR:
        dirs = [(obj.Direction, obj.Mode, obj.Offset.Value, obj.Length.Value, int(obj.Occurrences))]
        if int(obj.Occurrences2) > 1:
            dirs.append((obj.Direction2, obj.Mode2, obj.Offset2.Value, obj.Length2.Value, int(obj.Occurrences2)))
        total = 1
        overlap = False
        for ref, mode, offset, length, n in dirs:
            total *= max(n, 1)
            step = offset if mode != "Extent" else (length / (n - 1) if n > 1 else length)
            line = ref_line(ref) if ref else None
            if n > 1 and line is not None and linear_overlap(shapes, line[1], step):
                overlap = True
        return copies_problem(total, overlap)
    n = int(obj.Occurrences)
    equal = obj.Mode == "Extent"
    step = polar_step(obj.Angle.Value if equal else obj.Offset.Value, n, equal)
    line = ref_line(obj.Axis) if obj.Axis else None
    overlap = line is not None and polar_overlap(shapes, line[0], line[1], step, n)
    return copies_problem(n, overlap)
