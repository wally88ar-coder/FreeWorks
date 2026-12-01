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

Cómo se sabe si se pisan: se hace la copia siguiente de cada operación copiada (su forma agregada o quitada)
y se mide la distancia real a la original (y a las otras operaciones, que se intercalan); a menos de GAP, se
pisan o se tocan (las que se tocan también tardan). Exacto para la copia vecina, sin aproximar con cajas
(revisiones del 30/11: un engranaje o unos colisos en diagonal no se frenan; unas aletas radiales que se
juntan cerca del eje, sí). Tarda centésimas por operación.

Si no se puede saber la dirección, el eje o lo copiado, no se frena (como antes).

Funciones públicas (las usa el panel y la IA; se pueden llamar desde un guion):
- `copies_problem(...)`: el aviso para una matriz descrita con sus datos, sin tocar nada;
- `problem_for(obj)`: lo mismo para una operación de matriz que ya existe (lee sus propiedades).
Todo en las coordenadas del Cuerpo (las de las operaciones y sus referencias).
"""

import FreeCAD

MAX_INSTANCES = 1000
MAX_OVERLAPPING = 50
TOL = 1e-6
GAP = 0.01  # mm: a menos de esto, las copias se tocan

LINEAR = "PartDesign::LinearPattern"
POLAR = "PartDesign::PolarPattern"


def too_many_message(n):
    return ("Son demasiadas instancias (%d): FreeCAD tardaría muchísimo en calcularlas. Use "
            "hasta %d." % (n, MAX_INSTANCES))


def overlapping_message(n):
    return ("Las %d instancias se pisan entre sí: FreeCAD tardaría minutos en calcularlas (o no "
            "terminaría). Use hasta %d instancias que se pisen, o sepárelas más." % (n, MAX_OVERLAPPING))


# --- Geometría (sin documento) ---------------------------------------------------------


def _shapes(shapes):
    if shapes is None:
        return []
    return [shapes] if hasattr(shapes, "isNull") else [s for s in shapes if s is not None and not s.isNull()]


def _moved(shape, placement):
    s = shape.copy()
    s.transformShape(placement.toMatrix())
    return s


def _touch(a, b):
    """¿Se pisan o se tocan (a menos de GAP)? Las que apenas se tocan también tardan muchísimo."""
    try:
        return a.distToShape(b)[0] < GAP
    except Exception:
        return False  # si no se puede medir, no se frena


def copies_touch(shapes, step):
    """¿Alguna forma pisa (o toca) la copia siguiente de alguna (`step`: el Placement que lleva una copia a la
    siguiente)? Se hace la copia de verdad y se mide la distancia, sin aproximar con cajas: así un engranaje
    o unos colisos en diagonal que no se pisan pasan, y unas aletas que se juntan cerca del eje no."""
    shapes = _shapes(shapes)
    back = step.inverse()
    for i, a in enumerate(shapes):
        for j, b in enumerate(shapes):
            if _touch(a, _moved(b, step)):
                return True
            if i != j and _touch(a, _moved(b, back)):  # dos operaciones copiadas juntas se intercalan
                return True
    return False


def linear_overlap(shapes, direction, step):
    """¿Dos copias seguidas, corridas `step` mm en la dirección, se pisan?"""
    if direction is None:
        return False
    d = FreeCAD.Vector(direction)
    if d.Length < TOL:
        return False
    d.normalize()
    return copies_touch(shapes, FreeCAD.Placement(d * float(step), FreeCAD.Rotation()))


def polar_step(angle, count, equal):
    """Ángulo entre copias, como lo calcula FreeCAD: 'Separación igual' reparte el ángulo total
    (360° entre `count`; otro ángulo, entre `count - 1`); sin tildar, el ángulo ya es entre copias."""
    if not equal:
        return angle
    if abs(angle - 360.0) < TOL:
        return angle / count
    return angle / (count - 1) if count > 1 else angle


def polar_overlap(shapes, point, axis, step, count):
    """¿Dos copias seguidas, giradas `step` grados alrededor del eje, se pisan? También si la matriz da más
    de una vuelta (las copias caen unas sobre otras)."""
    if axis is None or point is None:
        return False
    a = FreeCAD.Vector(axis)
    if a.Length < TOL or not _shapes(shapes):
        return False
    a.normalize()
    if count > 1 and abs(step) * (count - 1) >= 360.0 - TOL:
        return True
    turn = FreeCAD.Placement(FreeCAD.Vector(), FreeCAD.Rotation(a, float(step)), FreeCAD.Vector(point))
    return copies_touch(shapes, turn)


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
            continue  # algo que no es una operación de agregar/quitar: no se mide (las demás sí)
        if shape is None or shape.isNull():
            continue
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
