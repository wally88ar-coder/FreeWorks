# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Relaciones de posición que no saltan cuando cambia una pieza (como SW).

FreeCAD 1.1.4 guarda en cada unión la cara o arista por su número en la pieza terminada
("Pad.Edge15"; el "Pad." no cuenta, UtilsAssembly.getObject se queda con el Cuerpo). Al agregar
una operación a la pieza (un taladro de ensamblaje, por ejemplo) los números cambian y la
relación pasa a tomar otra arista: los componentes saltan (visto con el mouse, 2026-10-30).

Acá cada unión guarda, además, cómo era lo elegido (tipo, centro, eje, normal, radio...) en
coordenadas de la pieza, en la propiedad SWUI_MateGeom (nombre estable, ver docs/ESTADO.md).
Cuando una pieza se recalcula (o antes de recalcular el ensamblaje), si el número guardado ya no
corresponde a esa geometría se busca en la pieza la entidad más parecida y se corrige la
referencia; después se vuelve a resolver el ensamblaje. Si la entidad cambió de verdad (agujero
movido o agrandado) se toma la más parecida y se avisa en la vista de informe; si ya no hay
ninguna del mismo tipo, se avisa y la relación queda como estaba.

Es un asistente: las uniones siguen siendo las nativas y el archivo abre sin el addon (sin la
corrección, como FreeCAD solo).
"""

import json
import math
import traceback

import FreeCAD

PROP = "SWUI_MateGeom"  # nombre estable: no cambiar
REFS = ("Reference1", "Reference2")
SAME = 1e-4  # costo por debajo del cual es la misma entidad
CLOSE = 0.5  # por encima: cambió de verdad, se avisa
# Peso de la orientación (por radián). Con configuraciones una cara se corre mucho (largo 60 -> 100):
# con 1000, la cara de la punta corrida 40 mm "se parecía" menos que una de costado girada 90° y
# Mover cara movía la de costado (probado 01/11). Así un giro de 90° pesa como correrse 1,5 m.
ANGLE = 1e5

_state = {"busy": False, "installed": False}


# --- Cuentas sin FreeCAD (probables en el test) ---------------------------------


def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def _norm(a):
    return math.sqrt(_dot(a, a))


def _dist(a, b):
    return _norm(_sub(a, b))


def _angle(a, b, either_sense=False):
    """Ángulo entre dos direcciones (radianes); con either_sense, sin importar el sentido."""
    na, nb = _norm(a), _norm(b)
    if na < 1e-12 or nb < 1e-12:
        return 0.0
    c = max(-1.0, min(1.0, _dot(a, b) / (na * nb)))
    if either_sense:
        c = abs(c)
    return math.acos(c)


def _line_gap(p, d, q):
    """Distancia del punto q a la recta (p, d)."""
    v = _sub(q, p)
    n = _norm(d) or 1.0
    t = _dot(v, d) / (n * n)
    return _norm([v[i] - t * d[i] for i in range(3)])


def cost(a, b):
    """
    Cuánto se parecen dos firmas (0 = la misma entidad). None si no son del mismo tipo.
    Pesa primero la orientación y la posición que define a la entidad (plano, eje, centro),
    después el tamaño, y lo último el centro de gravedad (cambia si se agujerea una cara).
    """
    if not a or not b or a.get("t") != b.get("t") or a.get("g") != b.get("g"):
        return None
    g = a["g"]
    if g == "plane":
        offset = abs(_dot(a["n"], a["p"]) - _dot(b["n"], b["p"]))
        return ANGLE * _angle(a["n"], b["n"]) + 100 * offset + _dist(a["p"], b["p"]) \
            + abs(a["s"] - b["s"]) / max(a["s"], b["s"], 1e-9)
    if g in ("cylinder", "cone", "circle"):
        # "p" solo desempata: en un círculo entero es la costura, que OpenCASCADE corre al
        # recalcular la pieza; sola no llega a CLOSE (daba "Revisala" sin motivo, 2026-10-31)
        return ANGLE * _angle(a["d"], b["d"], True) + 100 * _line_gap(a["c"], a["d"], b["c"]) \
            + 100 * abs(a["r"] - b["r"]) + 10 * _dist(a["c"], b["c"]) \
            + min(0.1 * _dist(a["p"], b["p"]), 0.9 * CLOSE)
    if g == "line":
        return ANGLE * _angle(a["d"], b["d"], True) + 100 * _line_gap(a["c"], a["d"], b["c"]) \
            + _dist(a["c"], b["c"]) + abs(a["s"] - b["s"])
    if g == "sphere":
        return 10 * _dist(a["c"], b["c"]) + 100 * abs(a["r"] - b["r"])
    # vértice y cualquier otra forma: posición y tamaño
    return 10 * _dist(a["p"], b["p"]) + abs(a.get("s", 0) - b.get("s", 0))


TURNED = math.radians(45)  # una cara o un eje girado más que esto ya no es "la misma" (#85)


def too_turned(a, b):
    """
    ¿La candidata está girada demasiado respecto de lo elegido para tomarla como la misma? (#85)
    Una relación contra la cara del frente de una placa pasó a la cara de arriba (90°) al cancelar
    un corte de ensamblaje: "la más parecida" siempre encontraba alguna. SW no cambia la relación de
    cara: la marca con error. Acá queda como estaba (con aviso) y la geometría guardada no se toca.
    """
    if not a or not b or a.get("t") != b.get("t") or a.get("g") != b.get("g"):
        return False  # de otro tipo: `cost` ya la descarta (un cilindro no tiene normal)
    g = a.get("g")
    if g == "plane":
        return _angle(a["n"], b["n"]) > TURNED
    if g in ("cylinder", "cone", "circle", "line"):
        return _angle(a["d"], b["d"], True) > TURNED
    return False


def best_match(want, candidates):
    """(nombre, costo) de la candidata más parecida a `want`; (None, None) si no hay del mismo tipo."""
    best, best_cost = None, None
    for name, sig in candidates:
        if too_turned(want, sig):
            continue
        c = cost(want, sig)
        if c is not None and (best_cost is None or c < best_cost - 1e-9):
            best, best_cost = name, c
    return best, best_cost


def split_sub(sub):
    """
    'Pad.Edge15' -> ('Pad.', 'Edge15'); el elemento es lo que va después del último punto. Sin el
    '?' que FreeCAD antepone cuando da la referencia por perdida ('Pad.?Face5'), y sin el nombre
    interno que trae la selección ('Pad.;#1a:2;:U;XTR;:H1f4:7,V.Vertex6': también lleva puntos).
    """
    if not sub:
        return "", ""
    i = sub.rfind(".")
    name = sub[i + 1:] if i >= 0 else sub
    mapped = sub.find(";")
    if mapped >= 0:
        cut = sub.rfind(".", 0, mapped)
        prefix = sub[:cut + 1] if cut >= 0 else ""
    else:
        prefix = sub[:i + 1] if i >= 0 else ""
    return prefix, name.lstrip("?")


def is_broken(sub):
    return "?" in (sub or "")


def plain_sub(obj, sub):
    """
    'Extruir1.Face5' -> 'Face5' cuando la referencia es de un Cuerpo. El número es de la forma final
    del Cuerpo, pero con el nombre de la operación adelante FreeCAD sigue a la cara dentro de ESA
    operación y, al agregar otra al Cuerpo, la renombra mal y resuelve con eso (la base fija
    quedaba torcida después de un taladro de ensamblaje, 2026-10-30). Sin el prefijo la sigue en la
    forma del Cuerpo, y bien (probado: Face7 -> Face5 al agujerear).
    """
    try:
        body = obj.getLinkedObject(True) if obj is not None else None
    except Exception:
        body = obj
    if not sub or getattr(body, "TypeId", "") != "PartDesign::Body" or is_broken(sub):
        return sub
    prefix, name = split_sub(sub)
    if not prefix or element_type(name) is None:
        return sub
    parts = prefix.rstrip(".").split(".")
    if not any(o.Name == parts[-1] for o in body.Group):
        return sub
    rest = ".".join(parts[:-1])
    return (rest + "." if rest else "") + name


def plain_ref(ref):
    """La referencia [objeto, [sub, sub]] con plain_sub en cada sub (o la misma si no se puede)."""
    if not ref or len(ref) != 2 or not ref[1]:
        return ref
    try:
        obj = _target(ref)
    except Exception:
        return ref
    return [ref[0], [plain_sub(obj, s) for s in ref[1]]]


def element_type(name):
    for t in ("Face", "Edge", "Vertex"):
        if name.startswith(t) and name[len(t):].isdigit():
            return t
    return None


# --- Firmas de la geometría ------------------------------------------------------


def _v(vec):
    return [round(vec.x, 6), round(vec.y, 6), round(vec.z, 6)]


def signature(shape):
    """Firma de una cara, arista o vértice (coordenadas de la pieza)."""
    t = shape.ShapeType
    if t == "Vertex":
        return {"t": "Vertex", "g": "point", "p": _v(shape.Point)}
    if t == "Edge":
        curve = shape.Curve
        kind = curve.TypeId
        mid = shape.valueAt((shape.FirstParameter + shape.LastParameter) / 2)
        if kind in ("Part::GeomCircle", "Part::GeomArcOfCircle") or hasattr(curve, "Radius") \
                and hasattr(curve, "Axis") and hasattr(curve, "Center"):
            return {"t": "Edge", "g": "circle", "c": _v(curve.Center), "d": _v(curve.Axis),
                    "r": round(curve.Radius, 6), "p": _v(mid)}
        if kind in ("Part::GeomLine", "Part::GeomLineSegment"):
            return {"t": "Edge", "g": "line", "c": _v(mid), "d": _v(shape.tangentAt(shape.FirstParameter)),
                    "s": round(shape.Length, 6)}
        return {"t": "Edge", "g": "other", "p": _v(shape.CenterOfMass), "s": round(shape.Length, 6)}
    if t == "Face":
        surf = shape.Surface
        kind = surf.TypeId
        cog = shape.CenterOfGravity if hasattr(shape, "CenterOfGravity") else shape.CenterOfMass
        if kind == "Part::GeomPlane":
            u0, u1, v0, v1 = shape.ParameterRange
            n = shape.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
            return {"t": "Face", "g": "plane", "n": _v(n), "p": _v(cog), "s": round(shape.Area, 6)}
        if kind == "Part::GeomCylinder":
            return {"t": "Face", "g": "cylinder", "c": _v(surf.Center), "d": _v(surf.Axis),
                    "r": round(surf.Radius, 6), "p": _v(cog)}
        if kind == "Part::GeomCone":
            return {"t": "Face", "g": "cone", "c": _v(surf.Apex), "d": _v(surf.Axis),
                    "r": round(math.degrees(surf.SemiAngle), 6), "p": _v(cog)}
        if kind == "Part::GeomSphere":
            return {"t": "Face", "g": "sphere", "c": _v(surf.Center), "r": round(surf.Radius, 6)}
        return {"t": "Face", "g": "other", "p": _v(cog), "s": round(shape.Area, 6)}
    return None


def _target(ref):
    """Objeto cuya forma usa FreeCAD para la referencia (lo mismo que UtilsAssembly.findPlacement)."""
    import UtilsAssembly

    return UtilsAssembly.getObject(ref)


def local_shape(obj):
    """
    Forma del componente en sus propias coordenadas (no cambia cuando el ensamblaje lo mueve).
    Se lee del objeto enlazado: la del vínculo queda vieja hasta que se recalcula el ensamblaje.
    """
    try:
        obj = obj.getLinkedObject(True) or obj
    except Exception:
        pass
    shape = getattr(obj, "Shape", None)
    if shape is None:
        import Part

        shape = Part.getShape(obj)
    if shape is None or shape.isNull():
        return None
    shape = shape.copy()
    shape.Placement = FreeCAD.Placement()
    return shape


def _elements(shape, kind):
    return {"Face": shape.Faces, "Edge": shape.Edges, "Vertex": shape.Vertexes}[kind]


def ref_signatures(ref):
    """[firma del elemento, firma del vértice] de una referencia; None si no se puede leer."""
    if not ref or len(ref) != 2 or len(ref[1]) < 1:
        return None
    obj = _target(ref)
    shape = local_shape(obj) if obj is not None else None
    if shape is None:
        return None
    out = []
    for sub in list(ref[1])[:2]:
        _prefix, name = split_sub(sub)
        if element_type(name) is None:
            out.append(None)
            continue
        try:
            out.append(dict(signature(shape.getElement(name)), name=name))
        except Exception:
            out.append(None)
    return out


# --- Guardar y corregir ----------------------------------------------------------------


def _read(joint):
    try:
        return json.loads(getattr(joint, PROP, "") or "{}")
    except Exception:
        return {}


def _write(joint, data):
    if not hasattr(joint, PROP):
        joint.addProperty("App::PropertyString", PROP, "Relación SW",
                          "Geometría elegida en cada referencia, para volver a encontrarla si la pieza "
                          "cambia (LikeSolidWorks UI)")
        joint.setEditorMode(PROP, 2)  # oculta
    text = json.dumps(data, sort_keys=True)
    if getattr(joint, PROP) != text:
        setattr(joint, PROP, text)


def is_joint(obj):
    return hasattr(obj, "Reference1") and hasattr(obj, "Reference2") and hasattr(obj, "JointType")


def snapshot(joint):
    """Guardar la geometría actual de las dos referencias (al crear o cambiar la relación)."""
    data = {}
    for prop in REFS:
        sigs = ref_signatures(getattr(joint, prop, None))
        if sigs:
            data[prop] = sigs
    if data:
        _write(joint, data)


_deferred_flips = []  # (unión, referencia): dar vuelta al terminar el recálculo (#80, revisión)


def check(joint, defer_flip=False):
    """
    Corregir las referencias de una unión si la pieza renumeró. Devuelve True si cambió algo.
    Una referencia sin firma guardada (archivo anterior al arreglo) se toma como buena y se guarda
    su firma. Los cambios hechos a mano ya guardaron la suya (_Observer); un nombre distinto del
    guardado es un cambio automático de FreeCAD y se corrige con la geometría guardada.
    """
    # también las suprimidas (#131): FreeCAD recalcula igual su unión y, con la cara perdida, avisa "Broken link"
    # en cada recálculo; y al volver a activarla tiene que seguir mirando su cara (como en SW)
    if not is_joint(joint):
        return False
    data = _read(joint)
    changed = False
    fresh = {}
    for prop in REFS:
        ref = getattr(joint, prop, None)
        if not ref or len(ref) != 2 or len(ref[1]) < 1:
            continue
        plain = plain_ref(ref)
        if list(plain[1]) != list(ref[1]):  # también las de archivos anteriores (ver plain_sub)
            setattr(joint, prop, plain)
            ref = getattr(joint, prop, None)
            changed = True
        stored = data.get(prop)
        if not stored:
            if not any(is_broken(s) for s in ref[1]):
                fresh[prop] = ref_signatures(ref)
            continue
        new_ref, sigs = _fix_ref(joint, prop, ref, stored)
        fresh[prop] = sigs
        if new_ref is not None:
            _refresh_link(new_ref)
            setattr(joint, prop, new_ref)  # FreeCAD vuelve a ubicar la unión en el acto
            if _reversed(stored, sigs) and not getattr(joint, "Suppressed", False):
                # suprimida: NO se da vuelta el Offset. Cambiarlo pasa por el preSolve nativo (matchJCS), que la
                # vuelve a activar (Suppressed = False) y puede mover piezas (revisión del 29/11). Límite: una
                # concéntrica suprimida cuyo agujero se rehizo al revés puede pedir dar vuelta al reactivarla
                if defer_flip:  # adentro de un recálculo: el Offset resuelve todo de nuevo (#76)
                    _deferred_flips.append((joint, prop))
                else:
                    _flip_offset(joint, prop)
            changed = True
    fresh = {k: v for k, v in fresh.items() if v}
    if fresh:
        _write(joint, dict(data, **fresh))
    return changed


def _reversed(old, new):
    """
    ¿La entidad nueva tiene el eje al revés que la guardada? La comparación lo acepta (un agujero
    hecho de nuevo puede traer la arista dada vuelta), pero FreeCAD arma el sistema de la unión
    sobre ese eje: sin compensar, la concéntrica pide dar vuelta la pieza (visto 2026-10-30).
    """
    a = old[0] if old else None
    b = new[0] if new else None
    if not a or not b or a.get("g") not in ("circle", "cylinder", "cone", "line") or a.get("g") != b.get("g"):
        return False
    return _dot(a["d"], b["d"]) < 0


def _flip_offset(joint, prop):
    """Dar vuelta el sistema de la unión de esa referencia (Offset1/Offset2 de la unión nativa)."""
    name = "Offset1" if prop == "Reference1" else "Offset2"
    try:
        flip = FreeCAD.Placement(FreeCAD.Vector(), FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 180))
        setattr(joint, name, getattr(joint, name).multiply(flip))
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Dar vuelta %s:\n%s\n" % (name, traceback.format_exc()))


def _refresh_link(ref):
    """
    El vínculo del ensamblaje guarda una copia de la forma de la pieza que se pone al día recién al
    recalcular el ensamblaje: sin esto, FreeCAD busca la arista nueva en la forma vieja (error
    "Shape index out of bound").
    """
    obj = _target(ref)
    try:
        if obj is not None and obj.isDerivedFrom("App::Link"):
            obj.recompute()
    except Exception:
        pass


def _fix_ref(joint, prop, ref, stored):
    """(referencia nueva o None, firmas actualizadas)."""
    obj = _target(ref)
    shape = local_shape(obj) if obj is not None else None
    if shape is None:
        return None, stored
    subs = list(ref[1])
    new_subs = list(subs)
    sigs = []
    for i, sub in enumerate(subs[:2]):
        want = stored[i] if i < len(stored) else None
        prefix, name = split_sub(sub)
        kind = element_type(name)
        if want is None or kind is None:
            sigs.append(want)
            continue
        if i == 1 and sub == subs[0]:  # el vértice es el mismo elemento
            new_subs[1] = new_subs[0]
            sigs.append(sigs[0])
            continue
        try:
            current = None if is_broken(sub) else signature(shape.getElement(name))
        except Exception:
            current = None
        here = cost(want, current)
        if here is not None and here < SAME:
            sigs.append(dict(current, name=name))
            continue
        candidates = []
        for n, element in enumerate(_elements(shape, kind), 1):
            try:
                candidates.append(("%s%d" % (kind, n), signature(element)))
            except Exception:
                pass
        best, best_cost = best_match(want, candidates)
        if best is None:
            _warn(joint, obj, "ya no está la %s elegida; la relación quedó como estaba." % _what(want))
            sigs.append(want)
            continue
        if here is not None and here <= best_cost + 1e-9:
            best = name  # la misma sigue siendo la más parecida: solo cambió de forma
        elif best_cost >= CLOSE:
            _warn(joint, obj, "la %s elegida cambió; se tomó la más parecida (%s). Revísela."
                  % (_what(want), best))
        else:
            FreeCAD.Console.PrintLog("[SWUI fork] %s: %s -> %s\n" % (joint.Label, name, best))
        new_subs[i] = plain_sub(obj, prefix + best)
        sigs.append(dict(dict(candidates)[best], name=best))
    if new_subs == subs:
        return None, sigs
    return (ref[0], new_subs), sigs


WHAT = {"plane": "cara plana", "cylinder": "cara cilíndrica", "cone": "cara cónica", "sphere": "cara esférica",
        "circle": "arista circular", "line": "arista recta", "point": "vértice"}


def _what(sig):
    return WHAT.get(sig.get("g"), {"Face": "cara", "Edge": "arista"}.get(sig.get("t"), "entidad"))


def _warn(joint, obj, text):
    msg = "Relación de posición «%s» (%s): %s\n" % (joint.Label, getattr(obj, "Label", "?"), text)
    if _state.get("quiet") and "cambió" in text:
        # cambio de configuración de un componente: que la cara cambie es lo esperado (SW no avisa)
        FreeCAD.Console.PrintLog("[SWUI fork] " + msg)
        return
    FreeCAD.Console.PrintWarning(msg)


# --- Cuándo revisar ------------------------------------------------------------------


def _assemblies():
    for doc in FreeCAD.listDocuments().values():
        for obj in doc.Objects:
            if obj.TypeId == "Assembly::AssemblyObject":
                yield obj


def _joints(asm):
    out = []
    for child in asm.Group:
        if child.TypeId == "Assembly::JointGroup":
            out.extend(j for j in child.Group if is_joint(j))
    return out


def _uses(joint, docs):
    """¿Alguna referencia de la unión toca una pieza de estos documentos?"""
    for prop in REFS:
        ref = getattr(joint, prop, None)
        if not ref:
            continue
        try:
            obj = _target(ref)
            linked = obj.getLinkedObject(True) if obj is not None else None
        except Exception:
            continue
        if linked is not None and linked.Document.Name in docs:
            return True
    return False


def check_assemblies(docs=None, assembly_doc=None):
    """
    Revisar las uniones que usan piezas de `docs` (todas si None), o las de los ensamblajes del
    documento `assembly_doc`; volver a resolver el ensamblaje si hizo falta.
    """
    if _state["busy"]:
        return None  # no se revisó: quien pregunta "¿se reparó algo?" no puede dar por hecho que no
    _state["busy"] = True
    any_touched = False
    try:
        for asm in list(_assemblies()):
            if assembly_doc is not None and asm.Document.Name != assembly_doc:
                continue
            before = _placements(asm)  # antes de tocar nada: corregir una unión ya mueve piezas
            touched = False
            for joint in _joints(asm):
                if docs is not None and not _uses(joint, docs):
                    continue
                try:
                    touched = check(joint) or touched
                except Exception:
                    FreeCAD.Console.PrintLog("[SWUI fork] Revisar relación %s:\n%s\n"
                                             % (joint.Label, traceback.format_exc()))
            if touched:
                any_touched = True
                _solve_later(asm, before)
    finally:
        _state["busy"] = False
    return any_touched


def _components(asm):
    return [o for o in asm.Group if o.TypeId == "App::Link"]


def _grounded(asm):
    out = set()
    for child in asm.Group:
        if child.TypeId == "Assembly::JointGroup":
            for j in child.Group:
                obj = getattr(j, "ObjectToGround", None)
                if obj is not None:
                    out.add(obj.Name)
    return out


def _placements(asm):
    return {o.Name: FreeCAD.Placement(o.Placement) for o in _components(asm)}


def _solve_later(asm, before=None):
    """
    Resolver con las referencias ya corregidas. Al recalcular, FreeCAD vuelve a ubicar las uniones y
    resuelve mientras otras todavía apuntan a la numeración vieja: ese intento no converge y deja
    las piezas torcidas (también la fija), y desde ahí ya no vuelve (probado 2026-10-30 con un
    taladro de ensamblaje). Si pasa, se vuelve a las posiciones de antes y se resuelve otra vez.
    """
    doc_name, name = asm.Document.Name, asm.Name
    before = before if before is not None else _placements(asm)

    def run():
        try:
            a = FreeCAD.getDocument(doc_name).getObject(name)
            if a is None:
                return
            # uniones al día antes de resolver; sin recalcular el documento, que vuelve a resolver
            # con los nombres que FreeCAD reasigna solo (los equivocados que se acaban de corregir)
            for joint in _joints(a):
                try:
                    joint.Proxy.updateJCSPlacements(joint)
                except Exception:
                    pass
            from swui.fork.mates_sw import quiet_solver

            with quiet_solver():  # sin "Solve failed" en inglés: si falla, se vuelve abajo (#76)
                result = a.solve()
            fixed = _grounded(a)
            moved = [o for o in _components(a) if o.Name in fixed and o.Name in before
                     and not o.Placement.isSame(before[o.Name], 1e-7)]
            if result != 0 or moved:
                for o in _components(a):
                    if o.Name in before:
                        o.Placement = before[o.Name]
                with quiet_solver():
                    result = a.solve()
                FreeCAD.Console.PrintLog("[SWUI fork] Resolver ensamblaje desde las posiciones de antes: %s\n"
                                         % result)
            a.Document.recompute()
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Resolver ensamblaje:\n%s\n" % traceback.format_exc())

    if FreeCAD.GuiUp:
        from swui.compat import QtCore

        QtCore.QTimer.singleShot(0, run)
    else:
        run()


def _after_open(doc_name):
    try:
        doc = FreeCAD.getDocument(doc_name)
    except Exception:
        return
    if any(o.TypeId == "Assembly::AssemblyObject" for o in doc.Objects):
        from swui.fork import open_clean

        open_clean._opening.add(doc_name)  # lo mira `_settle`, no el escucha de vínculos
        touched = {o.Name for o in doc.Objects if open_clean.is_touched(o)}  # lo que dejó tocado la carga
        _repaired_docs.discard(doc_name)
        checked = check_assemblies(assembly_doc=doc_name)
        repaired = checked is None or checked or doc_name in _repaired_docs
        # sin cambios de verdad, que no quede "modificado" (#79): después de resolver (_solve_later)
        from swui.compat import QtCore

        QtCore.QTimer.singleShot(100, lambda n=doc_name, r=repaired, t=touched: _settle(n, r, t))


def _settle(doc_name, repaired, touched):
    try:
        from swui.fork import open_clean

        repaired = repaired or doc_name in _repaired_docs
        try:
            open_clean.settle_after_open(FreeCAD.getDocument(doc_name), repaired, touched)
        finally:
            open_clean._opening.discard(doc_name)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Marca de modificado al abrir:\n%s\n" % traceback.format_exc())


def _stale(ref):
    """¿La pieza de la referencia tiene algo por recalcular? (su forma no es la de ahora, #85)"""
    try:
        obj = _target(ref)  # la pieza (el Cuerpo), no el ensamblaje donde está la unión
        obj = obj.getLinkedObject(True) or obj
        return any("Touched" in o.State for o in obj.Document.Objects)
    except Exception:
        return False


def _recomputing():
    return any(getattr(d, "Recomputing", False) for d in FreeCAD.listDocuments().values())


def _on():
    """Reparar referencias usa el ensamblaje de FreeCAD por dentro (chequeo "ensamblaje_interno"): apagado, nada."""
    try:
        from swui.fork import compat_check

        return compat_check.enabled("ensamblaje_interno")
    except Exception:
        return True


class _Observer:
    def slotChangedObject(self, obj, prop):
        # relación nueva o cambiada a mano: lo elegido ahora es lo bueno. Los cambios que hace
        # FreeCAD solo (nombres de elementos al recalcular una pieza, o '?' si los da por perdidos)
        # no cuentan: esos son justamente los que hay que corregir.
        if prop not in REFS or _state["busy"] or not is_joint(obj) or not _on():
            return
        try:
            if obj.Document.Restoring or FreeCAD.isRestoring() or _recomputing():
                return
            # deshacer / Cancelar (abortar): la referencia vuelve a la de antes junto con su firma
            # guardada; la pieza todavía tiene la forma vieja (sin recalcular) y la firma tomada
            # ahora sería de OTRA cara con ese número (#85: la del frente quedaba como la de arriba)
            if any(getattr(d, "Transacting", False) for d in FreeCAD.listDocuments().values()):
                return
            ref = getattr(obj, prop, None)
            if ref and any(is_broken(s) for s in ref[1]):
                return
            if ref and _stale(ref):
                return
            snapshot(obj)
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Guardar relación:\n%s\n" % traceback.format_exc())

    def slotCreatedDocument(self, doc):
        # al abrir: guardar la firma de las relaciones de archivos anteriores, y corregir si una
        # pieza cambió con el ensamblaje cerrado (como SW al abrir el ensamblaje). FreeCAD 1.1.4 no
        # avisa a Python el fin de la carga (slotFinishRestoreDocument no llega): se mira apenas
        # termina de abrir, con la interfaz ya libre.
        if FreeCAD.GuiUp and _on():
            from swui.compat import QtCore

            QtCore.QTimer.singleShot(0, lambda n=doc.Name: _after_open(n))

    def slotRecomputedDocument(self, doc):
        # reparadas adentro del recálculo (#80): resolver ahora, con las posiciones de antes por si
        # ese recálculo las torció (revisión del 14/11)
        for joint, prop in [f for f in _deferred_flips if _doc_of(f[0]) == doc.Name]:
            _deferred_flips.remove((joint, prop))
            from swui.fork.mates_sw import quiet_solver

            with quiet_solver():
                _flip_offset(joint, prop)
        for key in [k for k in _repaired_in_recompute if k[0] == doc.Name]:
            before = _repaired_in_recompute.pop(key)
            _repaired_docs.add(doc.Name)
            asm = doc.getObject(key[1])
            if asm is not None:
                _solve_later(asm, before)
        # una pieza recalculada: las uniones que la usan; un ensamblaje: todas las suyas
        if any(o.TypeId == "Assembly::AssemblyObject" for o in doc.Objects):
            check_assemblies(assembly_doc=doc.Name)
        else:
            check_assemblies({doc.Name})


def _broken_refs(joint):
    for prop in REFS:
        ref = getattr(joint, prop, None)
        if ref and len(ref) == 2 and any(is_broken(s) for s in ref[1]):
            return True
    return False


_repaired_in_recompute = {}  # (documento, ensamblaje) -> posiciones de antes (#80)


def _doc_of(obj):
    try:
        return obj.Document.Name
    except Exception:
        return None
_repaired_docs = set()  # documentos donde se reparó algo al recalcular (para #79)


def _hook_joint_execute():
    """
    Reparar la referencia ANTES de que la unión nativa se recalcule (#80). Un corte en una pieza le
    cambia la numeración de caras; en el mismo recálculo FreeCAD marca la cara como perdida ('?') y
    `Joint.execute` avisa "Broken link in: Reference1" en el informe; recién después (al terminar el
    recálculo) FreeWorks la reparaba. Como en SW, la relación sigue a su cara sin errores: si la
    unión llega rota a su recálculo, primero se repara con la geometría guardada (`check`) y
    después sigue lo nativo (que avisa solo si no se pudo reparar).
    """
    from swui.fork import compat_check

    if not compat_check.use("ensamblaje_interno"):
        return  # otra versión de FreeCAD con el ensamblaje cambiado por dentro: el recálculo de FreeCAD tal cual
    try:
        import JointObject
    except Exception:
        return
    original = JointObject.Joint.execute
    if getattr(original, "_swui_fork", False):
        return

    def execute(self, joint, _original=original):
        if not _state["busy"] and _broken_refs(joint):
            _state["busy"] = True
            try:
                asm = self.getAssembly(joint)
                key = (asm.Document.Name, asm.Name) if asm is not None else None
                if key is not None and not getattr(asm.Document, "Recomputing", False):
                    key = None  # recálculo suelto de la unión: no hay fin de recálculo que lo resuelva
                if key is not None and key not in _repaired_in_recompute:
                    # las posiciones de antes de este recálculo, para `_solve_later` al terminar
                    _repaired_in_recompute[key] = _placements(asm)
                check(joint, defer_flip=key is not None)
            except Exception:
                FreeCAD.Console.PrintLog("[SWUI fork] Reparar antes de recalcular %s:\n%s\n"
                                         % (joint.Label, traceback.format_exc()))
            finally:
                _state["busy"] = False
        return _original(self, joint)

    execute._swui_fork = True
    execute._swui_original = original  # el chequeo de compatibilidad mira la forma del de FreeCAD
    JointObject.Joint.execute = execute


def install():
    if not _state["installed"]:
        _state["installed"] = True
        FreeCAD.addDocumentObserver(_Observer())
    _hook_joint_execute()
