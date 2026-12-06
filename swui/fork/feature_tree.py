# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Árbol de operaciones como el FeatureManager de SOLIDWORKS (etapa A).

Clic derecho sobre una operación (en el árbol o sobre una cara en la vista 3D),
arriba de todo, como en SW:
    Editar operación / Editar croquis
    Suprimir / Desactivar supresión / Desactivar supresión con dependientes
    Retroceder / Avanzar / Avanzar hasta el final
    Mover arriba / Mover abajo (si no rompe dependencias; con su croquis)
    Padre/Hijo...

Por debajo, siempre lo nativo de FreeCAD:
- Retroceder/avanzar = la "punta" (Tip) del cuerpo: lo que queda debajo no se
  calcula y lo nuevo se inserta ahí. "Retroceder" deja la barra justo ANTES de
  la operación elegida, como en SW.
- Suprimir = la propiedad Suppressed de la operación (FreeCAD 1.0+). Como en
  SW, también se suprimen las que dependen de ella (croquis sobre sus caras,
  redondeos de sus aristas...). Un croquis o plano apoyado en una cara
  suprimida perdería su apoyo y daría error: se le apaga el apoyo
  (MapMode "Deactivated", queda donde estaba) y se guarda el modo anterior en
  la propiedad oculta SWUI_SuppressedMapMode para devolverlo al desactivar la
  supresión. NO usar "congelar" (Std_ToggleFreeze): en 1.1.4 cuelga FreeCAD
  al guardar el archivo (probado).
- Las dependencias "de verdad" son los vínculos de la operación MENOS
  BaseFeature (en Part Design cada operación toma el sólido de la anterior:
  eso no la hace hija en el sentido de SW).

Además:
- Al crear un cuerpo, el árbol muestra abiertos el cuerpo y su Origen (los
  planos Alzado/Planta/Vista lateral a la vista, como en SW).
- Al guardar una pieza retrocedida, aviso con "Avanzar hasta el final y guardar".

El menú se agrega con un "manipulador de banco" de FreeCAD (insertar antes de
"Colocación" en el árbol y antes de "Ajustar todo" en la vista); solo actúa
dentro de LikeSolidWorks UI.

NOMBRES INTERNOS ESTABLES: SWUI_SuppressedMapMode queda guardado en los
archivos del usuario. No cambiarlo nunca (ver docs/ESTADO.md, Decisiones).
"""

import os
import traceback

import FreeCAD
import FreeCADGui

WB_NAME = "LikeSolidWorksUIWorkbench"
FEATURE = "PartDesign::Feature"
SKETCH = "Sketcher::SketchObject"
BODY = "PartDesign::Body"
NOT_PARENTS = ("BaseFeature", "_Body")  # vínculos que no son "padre" en el sentido de SW
MAPMODE_PROP = "SWUI_SuppressedMapMode"  # NO CAMBIAR: queda en los archivos
# NO CAMBIAR (queda en los archivos): operaciones suprimidas que se llevaron la arista o cara donde
# estaba apoyado un punto/plano/croquis ("Agujero,Redondeo1"); con alguna suprimida, sigue sin apoyo
LOST_WITH_PROP = "SWUI_SuppressedWith"
OFF = "Deactivated"

EDIT = "SWUI_EditFeature"
EDIT_SKETCH = "SWUI_EditSketch"
SUPPRESS = "SWUI_Suppress"
UNSUPPRESS = "SWUI_Unsuppress"
UNSUPPRESS_ALL = "SWUI_UnsuppressWithChildren"
ROLLBACK = "SWUI_Rollback"
ROLL_FORWARD = "SWUI_RollForward"
ROLL_END = "SWUI_RollToEnd"
PARENT_CHILD = "SWUI_ParentChild"
MOVE_UP = "SWUI_MoveUp"
MOVE_DOWN = "SWUI_MoveDown"
REPAIR = "SWUI_RepairReferences"  # repair_refs.COMMAND (solo en el menú si la operación tiene error)

# Ancla del menú (lo nuestro va antes de ese comando): vive en fc_internals.CONTEXT_ANCHOR (fase 6); se usa con
# context_menus.context_anchor(), que da None si el chequeo del ancla dijo que no funciona.
FREEZE = "Std_ToggleFreeze"

_menu = None
_menu_show = None
_observer = None


# --- Lógica (sin interfaz, probable en el test) ----------------------


def is_feature(obj):
    """Operación de sólido de Part Design (Extruir, Corte, Redondeo...). Croquis y planos no."""
    try:
        return bool(obj.isDerivedFrom(FEATURE))
    except Exception:
        return False


def is_sketch(obj):
    try:
        return bool(obj.isDerivedFrom(SKETCH))
    except Exception:
        return False


def body_of(obj):
    try:
        group = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    return group if group is not None and getattr(group, "TypeId", "") == BODY else None


def features(body):
    """Operaciones de sólido del cuerpo, en orden."""
    return [o for o in body.Group if is_feature(o)]


def rollback_target(feats, selected):
    """Retroceder: la punta pasa a la operación anterior a la elegida (None = antes de todo)."""
    i = feats.index(selected)
    return feats[i - 1] if i > 0 else None


def forward_target(feats, tip):
    """Avanzar una operación. None si ya está al final."""
    if not feats:
        return None
    if tip is None:
        return feats[0]
    i = feats.index(tip) if tip in feats else len(feats) - 1
    return feats[i + 1] if i + 1 < len(feats) else None


def rolled_back(feats, tip):
    """¿La barra no está al final?"""
    return bool(feats) and tip is not feats[-1]


def _objects_in(value):
    """Objetos dentro del valor de una propiedad de vínculo (obj, (obj, subs), listas)."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        if len(value) == 2 and hasattr(value[0], "Name") and not hasattr(value[1], "Name"):
            return [value[0]]  # (obj, subs)
        out = []
        for item in value:
            out.extend(_objects_in(item))
        return out
    return [value] if hasattr(value, "Name") else []


def links(obj):
    """Objetos a los que apunta obj, sin BaseFeature ni el cuerpo."""
    out = []
    for name in getattr(obj, "PropertiesList", []):
        if name in NOT_PARENTS:
            continue
        try:
            if "Link" not in obj.getTypeIdOfProperty(name):
                continue
            targets = _objects_in(getattr(obj, name))
        except Exception:
            continue
        for target in targets:
            if target is not obj and target not in out:
                out.append(target)
    return out


def _is_container(obj):
    return getattr(obj, "TypeId", "") in (BODY, "App::Origin", "App::Part")


def _is_dress_up(obj):
    try:
        return bool(obj.isDerivedFrom(DRESS_UP))
    except Exception:
        return False


def parents(obj):
    """
    Padres en el sentido de SW. En un redondeo/chaflán, Base es siempre el sólido
    anterior (como BaseFeature): su padre real es la operación que creó las aristas.
    """
    if _is_dress_up(obj):
        out = [o for o in links(obj) if not _is_container(o) and not _is_base_of(obj, o)]
        return out + [c for c in dress_up_creators(obj) if c not in out]
    if _profile_on_base(obj):
        # Extruir/Cortar con una cara del sólido anterior como perfil (Mover cara): igual que un
        # redondeo, el padre real es la operación que creó la cara, no la anterior. Si no, suprimir
        # un agujero hecho antes suprimía también el Mover cara de la punta (probado 01/11).
        out = [o for o in links(obj) if not _is_container(o) and o is not obj.BaseFeature]
        return out + [c for c in profile_creators(obj) if c not in out]
    return [o for o in links(obj) if not _is_container(o)]


def _profile_on_base(obj):
    """¿Es un Extruir/Cortar cuyo perfil son caras del sólido anterior (no un croquis)?"""
    try:
        target, subs = obj.Profile
        return target is not None and target is obj.BaseFeature and any(s.lstrip("?").startswith("Face") for s in subs)
    except Exception:
        return False


def _is_base_of(dress_up, obj):
    try:
        return dress_up.Base[0] is obj
    except Exception:
        return False


def children(obj):
    cands = list(getattr(obj, "InList", []))
    body = body_of(obj)
    if body is not None:
        cands += [f for f in features(body) if _is_dress_up(f) and f not in cands]
    return [o for o in cands if not _is_container(o) and o is not obj and obj in parents(o)]


def dependents(obj):
    """Todo lo que depende de obj (hijos, nietos...), sin repetir."""
    seen, todo = [], list(children(obj))
    while todo:
        o = todo.pop(0)
        if o in seen or o is obj:
            continue
        seen.append(o)
        todo.extend(children(o))
    return seen


def _attached_to(obj):
    """Objetos a los que está apoyado un croquis o plano (su AttachmentSupport)."""
    try:
        return _objects_in(obj.AttachmentSupport)
    except Exception:
        return []


def _suppressed(obj):
    return bool(getattr(obj, "Suppressed", False))


def _lost_with_suppressed(obj):
    """¿Alguna de las operaciones que se llevaron su apoyo sigue suprimida?"""
    names = getattr(obj, LOST_WITH_PROP, "") if LOST_WITH_PROP in getattr(obj, "PropertiesList", []) else ""
    if not names:
        return False
    doc = obj.Document
    return any(_suppressed(doc.getObject(n)) for n in names.split(",") if n and doc.getObject(n) is not None)


def _detach_lost(obj, gone_with):
    """Como SW con un hijo de lo suprimido: sin apoyo (queda donde está) hasta que vuelvan."""
    if not gone_with or MAPMODE_PROP in obj.PropertiesList:
        return
    obj.addProperty("App::PropertyString", MAPMODE_PROP, "SWUI",
                    "Apoyo del croquis antes de suprimir (LikeSolidWorks UI)")
    obj.addProperty("App::PropertyString", LOST_WITH_PROP, "SWUI",
                    "Operaciones suprimidas que se llevaron su apoyo (LikeSolidWorks UI)")
    for prop in (MAPMODE_PROP, LOST_WITH_PROP):
        try:
            obj.setPropertyStatus(prop, "Hidden")
        except Exception:
            pass
    setattr(obj, MAPMODE_PROP, obj.MapMode)
    setattr(obj, LOST_WITH_PROP, ",".join(f.Name for f in gone_with))
    obj.MapMode = OFF


def sync_attachments(objs):
    """
    Croquis/planos apoyados en una operación suprimida: apagar el apoyo (y
    guardar el modo). Los que ya no tienen nada suprimido debajo: devolverlo.
    Devuelve (apagados, devueltos).
    """
    off, back = [], []
    for obj in objs:
        if is_feature(obj) or not hasattr(obj, "MapMode"):
            continue
        support_gone = any(_suppressed(t) for t in _attached_to(obj)) or _lost_with_suppressed(obj)
        saved = getattr(obj, MAPMODE_PROP, None) if MAPMODE_PROP in getattr(obj, "PropertiesList", []) else None
        if support_gone and saved is None and obj.MapMode != OFF:
            if MAPMODE_PROP not in obj.PropertiesList:
                obj.addProperty("App::PropertyString", MAPMODE_PROP, "SWUI",
                                "Apoyo del croquis antes de suprimir (LikeSolidWorks UI)")
                try:
                    obj.setPropertyStatus(MAPMODE_PROP, "Hidden")
                except Exception:
                    pass
            setattr(obj, MAPMODE_PROP, obj.MapMode)
            obj.MapMode = OFF
            off.append(obj)
        elif not support_gone and saved:
            obj.MapMode = saved
            obj.removeProperty(MAPMODE_PROP)
            if LOST_WITH_PROP in obj.PropertiesList:
                obj.removeProperty(LOST_WITH_PROP)
            back.append(obj)
    return off, back


_suppressed_picks = {}  # (documento, nombre) -> lo elegido por un redondeo cuando se lo suprimió


def _live_picks(body):
    """{nombre: [(sub, forma)]} de los redondeos/chaflanes del cuerpo: los activos, con lo que
    eligen hoy; los suprimidos, con lo que elegían cuando se los suprimió (si se sabe: mientras
    FreeCAD siga abierto). Un redondeo suprimido no se recalcula y sus nombres quedan viejos."""
    if body is None:
        return {}
    out = {}
    for f in _dress_ups(body):
        if not _suppressed(f):
            out[f.Name] = _picked(f)
        elif (f.Document.Name, f.Name) in _suppressed_picks:
            out[f.Name] = _suppressed_picks[(f.Document.Name, f.Name)]
    return out


def _attach_picks(body):
    """{nombre: [(objeto, sub, forma)]} de lo apoyado en aristas/caras de operaciones del cuerpo
    (puntos, ejes, planos y croquis de referencia), para volver a encontrarlas por su forma."""
    out = {}
    if body is None:
        return out
    for o in body.Group:
        if is_feature(o) or not hasattr(o, "AttachmentSupport") or getattr(o, "MapMode", OFF) == OFF:
            continue
        refs = []
        for target, subs in (o.AttachmentSupport or []):
            for sub in (subs if isinstance(subs, (list, tuple)) else [subs]):
                plain = sub.split(".")[-1].lstrip("?")
                if not is_feature(target) or not plain.startswith(("Edge", "Face")):
                    continue
                try:
                    refs.append((target, sub, target.Shape.getElement(plain).copy()))
                except Exception:
                    pass
        if refs:
            out[o.Name] = refs
    return out


def reattach(body, picks, gone_with=()):
    """
    Lo apoyado en una arista o cara de una operación, sobre la MISMA arista o cara aunque FreeCAD
    la haya renumerado (#87: al suprimir un agujero, un Punto en el centro de una arista de un
    redondeo quedó sobre una recta, "infinite radius of curvature"). Lo apoyado en algo suprimido
    lo maneja sync_attachments.
    """
    if not picks:
        return
    doc = body.Document
    for name, refs in picks.items():
        o = doc.getObject(name)
        if o is None or getattr(o, "MapMode", OFF) == OFF:
            continue
        support = list(o.AttachmentSupport or [])
        changed = False
        for target, sub, geo in refs:
            if _suppressed(target):
                continue
            target.recompute(True)
            plain = sub.split(".")[-1].lstrip("?")
            names = remap([(plain, geo)], target.Shape)
            if not names:  # la arista o cara ya no está: se la llevó lo suprimido
                _detach_lost(o, gone_with)
                changed = False
                break
            if len(names) != 1 or names[0] == plain:
                continue  # igual que antes, o no se sabe cuál (no se toca)
            new = []
            for t, subs in support:
                subs = list(subs) if isinstance(subs, (list, tuple)) else [subs]
                if t is target:  # FreeCAD pudo haberla marcado ya como perdida ("?Edge16")
                    subs = [names[0] if x.split(".")[-1].lstrip("?") == plain else x for x in subs]
                new.append((t, subs))
            support = new
            changed = True
        if changed and getattr(o, "MapMode", OFF) != OFF:
            o.AttachmentSupport = support


def _remember(dress_ups):
    for f in dress_ups:
        if f.isDerivedFrom(DRESS_UP):
            _suppressed_picks[(f.Document.Name, f.Name)] = _picked(f)


def repick(body, picked, after=None):
    """
    Volver a elegir, por su forma, las aristas/caras de cada redondeo o chaflán activo (en orden,
    cada uno sobre el sólido ya recalculado). Devuelve [(operación, aristas no encontradas)].
    Al mover, suprimir o volver a activar una operación, FreeCAD renombra las aristas del sólido y
    un redondeo puede quedar apuntando a un nombre que ya no existe aunque la arista siga ahí: una
    arista de la caja que FreeCAD nombra a través del corte de un agujero queda con "Invalid edge
    link" al suprimir el agujero (mono de piezas, 14/11). SW sigue a la arista.
    """
    lost = []
    feats = features(body)
    start = feats.index(after) + 1 if after in feats else 0
    for f in _dress_ups(body):
        if _suppressed(f) or feats.index(f) < start:
            continue  # los de antes de la operación tocada no cambian (revisión del 14/11)
        old = picked.get(f.Name) or []
        if not old:
            continue
        base = f.Base[0]
        base.recompute(True)
        names = remap(old, base.Shape)
        # solo si de verdad cambió (otro orden de los mismos nombres no es un cambio: se dejaba
        # de lado lo que FreeCAD sabe de esos nombres)
        if names and set(names) != set(f.Base[1]):
            f.Base = (base, names)
        if not names:
            lost.append((f, [s for s, _g in old]))
        f.recompute(True)
    return lost


def suppress(obj):
    """Suprimir obj y lo que depende de él, como SW. Devuelve las operaciones suprimidas."""
    body = body_of(obj)
    picked = _live_picks(body)
    attached = _attach_picks(body)
    done = []
    for o in [obj] + dependents(obj):
        if is_feature(o) and not _suppressed(o):
            o.Suppressed = True
            done.append(o)
    _remember(done)
    # primero los croquis apoyados en lo suprimido (si no, el recálculo los ubica sobre caras que
    # ya no están), después los redondeos que quedan, sobre las mismas aristas, y lo apoyado en
    # aristas o caras que FreeCAD renumeró (#87)
    sync_attachments(body.Group if body is not None else [obj] + dependents(obj))
    if body is not None:
        repick(body, picked, after=obj)
        reattach(body, attached, done)
    return done


def unsuppress(obj, with_children=False):
    """
    Desactivar supresión de obj (y de sus dependientes si with_children). Con
    dependientes se va por tandas, recalculando entre una y otra: mientras algo está
    suprimido no se sabe bien qué depende de él (p. ej. qué arista usa un redondeo).
    """
    done = []
    body = body_of(obj)
    todo = [obj]
    while todo:
        picked = _live_picks(body)
        attached = _attach_picks(body)
        for o in todo:
            if is_feature(o) and _suppressed(o):
                o.Suppressed = False
                done.append(o)
        if body is not None:
            repick(body, picked, after=obj)
            reattach(body, attached)
        # Recalcular ANTES de devolver el apoyo a los croquis: al cambiar MapMode, FreeCAD
        # los ubica en el acto, y la operación recién devuelta todavía tendría su forma
        # vacía ("subshape not found").
        _recompute(obj)
        if sync_attachments(body.Group if body is not None else [obj] + dependents(obj))[1]:
            _recompute(obj)
        if not with_children:
            break
        todo = [o for o in dependents(obj) if is_feature(o) and _suppressed(o) and o not in done]
    return done


def _recompute(obj):
    try:
        obj.Document.recompute()
    except Exception:
        pass


def ancestors(obj):
    """Todo aquello de lo que depende obj (padres, abuelos...), sin repetir."""
    seen, todo = [], list(parents(obj))
    while todo:
        o = todo.pop(0)
        if o in seen or o is obj:
            continue
        seen.append(o)
        todo.extend(parents(o))
    return seen


def move_blocker(feature, direction):
    """
    Por qué no se puede mover una operación (None = se puede). direction: 'up' / 'down'.
    No puede quedar arriba de algo de lo que depende, ni abajo de algo que depende de ella.
    """
    feats = features(body_of(feature))
    i = feats.index(feature)
    j = i - 1 if direction == "up" else i + 1
    if j < 0 or j >= len(feats):
        return "Ya está %s de todo." % ("arriba" if direction == "up" else "abajo")
    other = feats[j]
    if direction == "up" and other in ancestors(feature):
        return "%s depende de %s (usa su geometría)." % (feature.Label, other.Label)
    if direction == "down" and feature in ancestors(other):
        return "%s depende de %s (usa su geometría)." % (other.Label, feature.Label)
    return None


DRESS_UP = "PartDesign::DressUp"  # redondeo, chaflán, ángulo de salida, vaciado


def _dress_ups(body):
    return [f for f in features(body) if f.isDerivedFrom(DRESS_UP)]


def _picked(feature):
    """[(sub, forma)] de las aristas/caras elegidas en un redondeo, chaflán..."""
    try:
        base, subs = feature.Base
        shape = base.Shape
    except Exception:
        return []
    out = []
    for sub in subs:
        try:
            out.append((sub, shape.getElement(sub).copy()))
        except Exception:
            out.append((sub, None))
    return out


def _vertex(point):
    import Part

    return Part.Vertex(point)


def _mid(shape):
    """Un punto en el medio de la arista (o el centro de la cara)."""
    if shape.ShapeType == "Edge":
        return _vertex(shape.valueAt((shape.FirstParameter + shape.LastParameter) / 2.0))
    return _vertex(shape.CenterOfMass)


def same_curve(e1, e2):
    """¿Las dos aristas están sobre la misma recta / circunferencia / curva?"""
    try:
        c1, c2 = e1.Curve, e2.Curve
    except Exception:
        return False
    kind = type(c1).__name__
    if kind != type(c2).__name__:
        return False
    try:
        if kind == "Line":
            d1 = c1.Direction
            return _parallel(d1, c2.Direction) and _on_axis(c2.Location, c1.Location, d1)
        if kind == "Circle":
            return (_parallel(c1.Axis, c2.Axis) and (c1.Center - c2.Center).Length < TOL * 1000
                    and abs(c1.Radius - c2.Radius) < TOL * 1000)
    except Exception:
        return False
    return True  # otras curvas: alcanza con que se superpongan


def _overlap(a, b):
    """¿Las dos aristas (o caras) se superponen? (el medio de una está sobre la otra)"""
    try:
        return a.distToShape(_mid(b))[0] < TOL * 1000 or b.distToShape(_mid(a))[0] < TOL * 1000
    except Exception:
        return False


def remap(old, shape):
    """
    Dónde quedó cada arista/cara elegida en la forma nueva: [nombres]. Una arista
    partida en pedazos da todos los pedazos; una que desapareció no da nada.
    """
    names = []
    for _sub, geo in old:
        if geo is None:
            continue
        if geo.ShapeType == "Edge":
            pool, prefix, same = shape.Edges, "Edge", same_curve
        else:
            pool, prefix, same = shape.Faces, "Face", same_surface
        for i, cand in enumerate(pool):
            name = "%s%d" % (prefix, i + 1)
            if name not in names and same(geo, cand) and _overlap(geo, cand):
                names.append(name)
    return names


def _same_extent(a, b, tol=1e-6):
    """Mismo tamaño: largo en aristas, área en caras (relativo)."""
    if a.ShapeType == "Edge":
        x, y = a.Length, b.Length
    else:
        x, y = a.Area, b.Area
    return abs(x - y) <= tol * max(1.0, abs(x))


def dress_up_creators(dress_up):
    """Operaciones que crearon las aristas/caras elegidas en un redondeo, chaflán..."""
    try:
        base = dress_up.Base[0]
    except Exception:
        return []
    return _creators(dress_up, base, _picked(dress_up))


def profile_creators(feature):
    """Operaciones que crearon las caras usadas como perfil (Extruir/Cortar de una cara: Mover cara)."""
    try:
        base, subs = feature.Profile
        shape = base.Shape
    except Exception:
        return []
    picked = []
    for sub in subs:
        try:
            picked.append((sub, shape.getElement(sub.lstrip("?")).copy()))
        except Exception:
            picked.append((sub, None))
    return _creators(feature, base, picked)


def _creators(feature, base, picked):
    try:
        feats = features(body_of(feature))
        before = feats[:feats.index(base)]
    except Exception:
        return []
    out = []
    for _sub, geo in picked:
        if geo is None:
            continue
        found = base
        for f in reversed(before):
            if _suppressed(f):
                continue
            try:
                hit = remap([(None, geo)], f.Shape)
            except Exception:
                hit = []
            # tiene que estar ENTERA (mismo largo o área): una arista que una operación acortó (un
            # chaflán recorta las de al lado) es de esa operación; si no, suprimirla dejaba con
            # error al redondeo hecho sobre la arista acortada (#81)
            if not any(_same_extent(geo, f.Shape.getElement(n)) for n in hit):
                break
            found = f
        if found not in out:
            out.append(found)
    return out


def move(feature, direction):
    """
    Mover una operación (con su croquis) un lugar arriba o abajo, sin perder la barra.
    Los redondeos/chaflanes se apoyan en el sólido anterior por número de arista: al
    cambiar el orden, esos números cambian y FreeCAD redondearía otra arista (o daría
    error). Acá se vuelven a buscar las mismas aristas por su forma, como en SW.
    Devuelve [(operación, aristas que no se encontraron)].
    """
    body = body_of(feature)
    feats = features(body)
    other = feats[feats.index(feature) + (-1 if direction == "up" else 1)]
    at_end, tip = not rolled_back(feats, body.Tip), body.Tip
    picked = {f.Name: _picked(f) for f in _dress_ups(body)}
    sketch = _profile_sketch(feature)
    body.removeObject(feature)
    body.insertObject(feature, other, direction == "down")
    if sketch is not None and sketch in body.Group:
        body.removeObject(sketch)
        body.insertObject(sketch, feature, False)  # el croquis queda justo antes de su operación
    feats = features(body)
    set_tip(body, feats[-1] if at_end else tip)
    return repick(body, picked)  # en orden: cada uno sobre el sólido ya recalculado


# --- Cara -> operación que la creó --------------------------------------

TOL = 1e-6


def _parallel(a, b):
    return abs(abs(a.dot(b)) - a.Length * b.Length) < TOL * max(1.0, a.Length * b.Length)


def _on_axis(point, origin, axis):
    d = point - origin
    return (d - axis * (d.dot(axis) / axis.dot(axis))).Length < TOL * 1000


def same_surface(f1, f2):
    """¿Las dos caras están sobre la misma superficie (mismo plano, mismo cilindro...)?"""
    try:
        s1, s2 = f1.Surface, f2.Surface
    except Exception:
        return False
    kind = type(s1).__name__
    if kind != type(s2).__name__:
        return False
    try:
        if kind == "Plane":
            return _parallel(s1.Axis, s2.Axis) and abs((s2.Position - s1.Position).dot(s1.Axis)) < TOL * 1000
        if kind in ("Cylinder", "Cone"):
            same = _parallel(s1.Axis, s2.Axis) and _on_axis(s2.Center, s1.Center, s1.Axis)
            if kind == "Cylinder":
                return same and abs(s1.Radius - s2.Radius) < TOL * 1000
            return same and abs(s1.SemiAngle - s2.SemiAngle) < TOL and (s1.Apex - s2.Apex).Length < TOL * 1000
        if kind == "Sphere":
            return (s1.Center - s2.Center).Length < TOL * 1000 and abs(s1.Radius - s2.Radius) < TOL * 1000
        if kind == "Toroid":
            return (_parallel(s1.Axis, s2.Axis) and (s1.Center - s2.Center).Length < TOL * 1000
                    and abs(s1.MajorRadius - s2.MajorRadius) < TOL * 1000
                    and abs(s1.MinorRadius - s2.MinorRadius) < TOL * 1000)
    except Exception:
        return False
    # Otras superficies (splines...): la misma cara sin cambios
    try:
        return abs(f1.Area - f2.Area) < TOL * 1000 and (f1.CenterOfMass - f2.CenterOfMass).Length < TOL * 1000
    except Exception:
        return False


def creator(feature, face):
    """
    Operación que creó la cara elegida (como SW marca en el árbol): se va hacia
    atrás mientras la operación anterior ya tenía una cara sobre la misma
    superficie. Ej.: la tapa de un bloque con un agujero -> la extrusión del
    bloque; la pared del agujero -> el corte.
    """
    body = body_of(feature)
    if body is None or not is_feature(feature):
        return None
    feats = features(body)
    found = feature
    for f in reversed(feats[:feats.index(feature)]):
        if _suppressed(f):
            continue  # deja pasar el sólido de la anterior
        try:
            faces = f.Shape.Faces
        except Exception:
            break
        if any(same_surface(face, g) for g in faces):
            found = f
        else:
            break
    return found


def _sketch3d(obj):
    """El Croquis 3D de lo elegido (la carpeta, una línea o sus cotas), o None."""
    try:
        from swui.fork import sketch3d

        return sketch3d.sketch_of(obj)
    except Exception:
        return None


def menu_commands(objs):
    """Comandos del clic derecho para lo seleccionado (vacío si no es de un cuerpo)."""
    from swui.fork import dress_up_panel as dp

    if objs and _sketch3d(objs[0]) is not None:
        return [EDIT_SKETCH]  # Croquis 3D (fuera de los Cuerpos), como SW
    if objs and dp.opener(objs[0]) is not None:
        return [EDIT]  # Mover/Copiar o Eliminar sólidos (fuera de los Cuerpos)
    objs = [o for o in objs if body_of(o) is not None and (is_feature(o) or is_sketch(o))]
    if not objs:
        return []
    obj = objs[0]
    out = []
    if is_feature(obj):
        out.append(EDIT)
    if is_sketch(obj) or _profile_sketch(obj) is not None:
        out.append(EDIT_SKETCH)
    if is_feature(obj):
        if _suppressed(obj):
            out += [UNSUPPRESS, UNSUPPRESS_ALL]
        else:
            out.append(SUPPRESS)
        out += [ROLLBACK, MOVE_UP, MOVE_DOWN]
    body = body_of(obj)
    if rolled_back(features(body), body.Tip):
        out += [ROLL_FORWARD, ROLL_END]
    out.append(PARENT_CHILD)
    if "Invalid" in list(getattr(obj, "State", [])):
        out.append(REPAIR)
    return out


def _profile_sketch(obj):
    try:
        profile = _objects_in(obj.Profile)
    except Exception:
        return None
    return profile[0] if profile and is_sketch(profile[0]) else None


# --- Acciones sobre el documento --------------------------------------


def _in_workbench():
    try:
        return FreeCADGui.activeWorkbench().name() == WB_NAME
    except Exception:
        return False


def selected():
    """Objetos elegidos (una cara en la vista 3D cuenta como su operación)."""
    try:
        return [s.Object for s in FreeCADGui.Selection.getSelectionEx()]
    except Exception:
        return []


def _first(test):
    for obj in selected():
        if test(obj) and body_of(obj) is not None:
            return obj
    return None


def _transaction(doc, name, fn):
    """Un paso de deshacer; con un panel abierto se suma al suyo (pieza común, Issue #3)."""
    from swui.fork import safe_ops

    try:
        with safe_ops.undo_step(doc, name):
            result = fn()
            doc.recompute()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] %s:\n%s\n" % (name, traceback.format_exc()))
        return None
    return result


def set_tip(body, tip):
    """Mover la barra: nueva punta del cuerpo; se ve solo la punta, como hace Part Design."""
    body.Tip = tip
    for f in features(body):
        try:
            f.ViewObject.Visibility = f is tip
        except Exception:
            pass


def roll_to(body, where):
    """where: 'end' o 'forward'."""
    feats = features(body)
    target = feats[-1] if where == "end" and feats else forward_target(feats, body.Tip)
    if target is not None:
        _transaction(body.Document, "Avanzar", lambda: set_tip(body, target))


def check_saved(doc):
    """
    Después de guardar: si alguna pieza quedó retrocedida, ofrecer avanzar y volver
    a guardar. Devuelve True si se volvió a guardar.
    """
    bodies = [o for o in doc.Objects if getattr(o, "TypeId", "") == BODY and rolled_back(features(o), o.Tip)]
    if not bodies or not _in_workbench():
        return False
    from swui.compat import QtWidgets

    names = ", ".join(b.Label for b in bodies)
    box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
    box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
    box.setWindowTitle("Pieza retrocedida")
    box.setText("Se guardó con la barra de retroceso a mitad del árbol (%s).\n"
                "Al abrirla, las operaciones de abajo van a seguir sin calcular." % names)
    go = box.addButton("Avanzar hasta el final y guardar", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Dejar así", QtWidgets.QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is go:
        for body in bodies:
            roll_to(body, "end")
        doc.save()
        return True
    return False


def expand_body(doc_name, body_name):
    """Abrir en el árbol el cuerpo y su Origen (los planos a la vista, como en SW)."""
    try:
        doc = FreeCAD.getDocument(doc_name)
        body = doc.getObject(body_name)
        gdoc = FreeCADGui.getDocument(doc_name)
        gdoc.toggleTreeItem(body, 2)  # 2 = abrir
        if getattr(body, "Origin", None) is not None:
            gdoc.toggleTreeItem(body.Origin, 2)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Árbol: no se pudo abrir el cuerpo.\n")


class _Observer:
    """Cuerpos nuevos (abrir en el árbol) y documentos guardados (aviso de retroceso)."""

    def slotCreatedObject(self, obj):
        from swui.fork import safe_ops

        # al abrir un archivo (o deshacer) no: se abrían todos los Cuerpos del árbol (#24)
        if getattr(obj, "TypeId", "") != BODY or not _in_workbench() or safe_ops.doc_busy(obj.Document):
            return
        from swui.compat import QtCore

        doc_name, name = obj.Document.Name, obj.Name
        QtCore.QTimer.singleShot(300, lambda: expand_body(doc_name, name))

    def slotFinishSaveDocument(self, doc, filename):
        from swui.compat import QtCore

        # FreeCAD 1.1.4 avisa también con saveCopy (una copia, p. ej. un respaldo): ahí no va el
        # aviso de retroceso ni la copia STEP, que son del archivo del usuario (01/11)
        if filename and doc.FileName and os.path.normcase(os.path.abspath(filename)) != \
                os.path.normcase(os.path.abspath(doc.FileName)):
            return
        name = doc.Name
        QtCore.QTimer.singleShot(0, lambda: _check_saved_later(name, filename))


def _check_saved_later(name, filename=""):
    if name in FreeCAD.listDocuments():  # guardado al cerrar: ya no está (no hay aviso que dar)
        try:
            if check_saved(FreeCAD.getDocument(name)):
                return  # se volvió a guardar: el STEP sale de ese segundo guardado
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Aviso de retroceso:\n%s\n" % traceback.format_exc())
    from swui.fork import step_copy

    step_copy.after_save(name, filename)


# Opciones del clic derecho que FreeCAD 1.1.4 deja en inglés con el idioma en castellano
MENU_ES = {
    "Set Face Colors": "Colores de caras",
    "Show Selection": "Mostrar selección",
    "Hide Selection": "Ocultar selección",
    "Toggle Selectability": "Alternar si se puede seleccionar",
    "Toggle Transparency": "Alternar transparencia",
    "Show Items Hidden in Tree View": "Mostrar en el árbol lo oculto",
    "Toggle Visibility in Tree View": "Alternar visibilidad en el árbol",
    "Add Dependent Objects to Selection": "Agregar dependientes a la selección",
    "Active Body": "Cuerpo activo",
    "Edit Sketch": "Editar croquis",  # antes de la regla "Edit X" (daba "Editar Sketch")
    "Go to Linked Object": "Ir a la pieza",
    # medidos con el sondeo del clic derecho (15/11): quedaban en inglés
    "Fit All": "Zoom para ajustar",
    "Draw Style": "Estilo de visualización",
    "Standard Views": "Vistas estándar",
    "Go to Selection": "Ir a la selección en el árbol",
    "Rotate Left": "Girar a la izquierda",
    "Rotates Right": "Girar a la derecha",
    "Rotate Right": "Girar a la derecha",
    "Link Group": "Grupo de vínculos",
    "Make Link": "Crear vínculo",
    "Make Sub-Link": "Crear subvínculo",
    "Select All Links": "Seleccionar todos los vínculos",
    "Docked": "Acoplada",
}


def menu_text_es(text):
    """Texto de una opción en castellano, o None si no hay que cambiarlo ("&" = letra subrayada)."""
    plain = text.replace("&", "")
    if plain in MENU_ES:
        return MENU_ES[plain]
    if plain.startswith("Edit ") and len(plain) > 5:  # "Edit Pad": el "Editar ..." de FreeCAD
        return "Editar " + plain[5:]
    return None


def translate_menu(menu):
    """Pasa al castellano las opciones en inglés de FreeCAD. Devuelve True si cambió algo."""
    changed = False
    for action in menu.actions():
        new = menu_text_es(action.text())
        if new is not None and new != action.text():
            action.setText(new)
            changed = True
    return changed


def arrange_menu(menu):
    """
    FreeCAD pone arriba del menú del árbol las opciones propias de la operación
    ("Editar vaciado", "Suprimido", "Toggle Freeze"...). Lo nuestro sube arriba
    de todo, como en SW, y se oculta "Toggle Freeze" (cuelga FreeCAD 1.1.4 al
    guardar). Devuelve True si cambió algo.
    """
    actions = menu.actions()
    names = [n for n, _c in COMMANDS]
    ours = [a for a in actions if a.objectName() in names]
    changed = False
    native_sup = bool(ours) and any(a.objectName() in (SUPPRESS, UNSUPPRESS) for a in ours)
    for action in actions:
        if action.objectName() == FREEZE and action.isVisible():
            action.setVisible(False)
            changed = True
        # La casilla "Suprimido" de FreeCAD repite nuestro Suprimir pero saltea las configuraciones
        # y los croquis apoyados en la operación: con lo nuestro en el menú, se oculta (SW tiene uno solo)
        elif (native_sup and action.text().replace("&", "") in ("Suprimido", "Suppressed")
              and action.isCheckable() and action.isVisible()):
            action.setVisible(False)
            changed = True
    if not ours or actions[0] is ours[0]:
        return changed
    after = actions.index(ours[-1]) + 1
    move = ours + ([actions[after]] if after < len(actions) and actions[after].isSeparator() else [])
    menu.insertActions(actions[0], move)
    return True


# Clic derecho de un componente del ensamblaje: lo que queda a mano (el resto va a "Más opciones")
COMPONENT_KEEP = ("Ocultar selección", "Mostrar selección", "Alternar visibilidad", "Eliminar",
                  "Renombrar", "Propiedades", "Hide Selection", "Show Selection", "Toggle visibility",
                  "Delete", "Rename", "Properties", "Suprimido", "Suppressed",
                  "Editar operación", "Fijar", "Flotar", "Fijar / Flotar", "Ver relaciones de posición",
                  "Abrir pieza", "Editar pieza", "Ir a la pieza")
MORE = "Más opciones"


def is_component_selection():
    """¿Lo elegido es un solo componente (vínculo dentro de un ensamblaje)?"""
    try:
        sel = FreeCADGui.Selection.getSelection()
    except Exception:
        return False
    if len(sel) != 1 or sel[0].TypeId not in ("App::Link", "Assembly::AssemblyLink"):
        return False
    return any(p.TypeId == "Assembly::AssemblyObject" for p in sel[0].InList)


def fold_component_menu(menu):
    """
    El clic derecho de un componente trae el menú largo de FreeCAD (unas 30 opciones). Como SW: a
    mano lo nuestro y lo de todos los días; lo demás, en el submenú "Más opciones". True si cambió.
    """
    from swui.compat import QtWidgets

    actions = menu.actions()
    if any(a.menu() is not None and a.text() == MORE for a in actions) or len(actions) < 14:
        return False
    names = [n for n, _c in COMMANDS]
    keep = lambda a: (a.objectName() in names or a.objectName().startswith("SWUI_")
                      or a.text().replace("&", "") in COMPONENT_KEEP)
    rest = [a for a in actions if not a.isSeparator() and not keep(a)]
    if len(rest) < 4:
        return False
    sub = QtWidgets.QMenu(MORE, menu)
    for a in rest:
        menu.removeAction(a)
        sub.addAction(a)
    menu.addSeparator()
    menu.addMenu(sub)
    # separadores sueltos que quedaron juntos o al principio/final
    last_sep = True
    for a in menu.actions():
        if a.isSeparator():
            if last_sep:
                menu.removeAction(a)
            last_sep = True
        else:
            last_sep = False
    return True


class _MenuShow:
    """Filtro de la aplicación: arreglar cada menú contextual al mostrarse."""

    def __init__(self):
        from swui.compat import QtCore, QtWidgets

        T = QtCore.QEvent.Type
        PRESS, CONTEXT, DRAG_MOVE, DROP, LEAVE = T.MouseButtonPress, T.ContextMenu, T.DragMove, T.Drop, T.DragLeave

        class Filter(QtCore.QObject):
            def eventFilter(self, obj, event):
                t = event.type()
                try:
                    if t == PRESS or t == CONTEXT:
                        # clic derecho como SW: elige lo de abajo y anota dónde fue (context_menus)
                        from swui.fork import context_menus

                        context_menus.on_event(obj, event)
                    elif t == DRAG_MOVE or t == DROP or t == LEAVE:
                        # reordenar arrastrando en el árbol, como SW (tree_drag)
                        from swui.fork import tree_drag

                        return bool(tree_drag.on_event(obj, event))
                    elif t == T.Show and isinstance(obj, QtWidgets.QMenu):
                        top = not isinstance(obj.parent(), (QtWidgets.QMenu, QtWidgets.QMenuBar))
                        handled = False
                        from swui.fork import context_menus

                        if top:
                            try:
                                handled = context_menus.arrange(obj)
                            except Exception:
                                FreeCAD.Console.PrintLog("[SWUI fork] Clic derecho:\n%s\n" % traceback.format_exc())
                        # sin el ancla del menú (chequeo de compatibilidad, #151) el clic derecho queda el de
                        # FreeCAD: ni se reordena ni se pliega
                        native = not context_menus.menu_ok()
                        changed = translate_menu(obj) | (False if handled or native else arrange_menu(obj))
                        # el menú del árbol no tiene padre; un submenú tiene de padre otro menú y los
                        # de arriba (Archivo, Editar...) la barra de menús: con un componente elegido,
                        # Archivo quedaba en "Más opciones" (visto con el mouse 01/11)
                        if not handled and not native and top and is_component_selection():
                            changed = fold_component_menu(obj) or changed
                        if changed or handled:
                            obj.adjustSize()
                except Exception:
                    pass
                return False

        self.filter = Filter()
        self.on = False

    def set(self, on):
        from swui.compat import QtWidgets

        if on != self.on:
            app = QtWidgets.QApplication.instance()
            (app.installEventFilter if on else app.removeEventFilter)(self.filter)
            self.on = on


class _MenuManipulator:
    """Agrega lo nuestro arriba del clic derecho (solo dentro de LikeSolidWorks UI)."""

    def modifyContextMenu(self, recipient):
        try:
            from swui.fork import context_menus as cm

            anchor = cm.context_anchor(recipient)
            if anchor is None or not _in_workbench():
                return []
            commands = menu_commands(selected())
            if not commands:
                return []
            return [{"insert": c, "menuItem": anchor} for c in commands + ["Separator"]]
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Menú del árbol:\n%s\n" % traceback.format_exc())
            return []


# --- Comandos ----------------------------------------------------------


class _Command:
    menu = ""
    tip = ""

    def GetResources(self):
        return {"MenuText": self.menu, "ToolTip": self.tip}

    def IsActive(self):
        return self.target() is not None

    def target(self):
        return None


def _picked_face_creator():
    """
    Con una cara elegida en la vista, la operación que la creó (la que el árbol marca en celeste),
    como SW. Sin esto, Editar operación abría la última del sólido: con la tapa de una placa con
    agujero elegida abría el corte (visto con el mouse desde Edición > Definición, 01/11).
    """
    try:
        sels = FreeCADGui.Selection.getSelectionEx()
    except Exception:
        return None
    for sel in sels:
        obj = sel.Object
        faces = [s for s in sel.SubElementNames if s.startswith("Face")]
        if not faces:
            continue
        if obj.isDerivedFrom("PartDesign::Body"):
            obj = obj.Tip
        if obj is None or not is_feature(obj) or body_of(obj) is None:
            continue
        try:
            return creator(obj, obj.Shape.getElement(faces[0])) or obj
        except Exception:
            return obj
    return None


class _EditFeature(_Command):
    menu = "Editar operación"
    tip = "Abre el diálogo de la operación para cambiar sus valores"

    def target(self):
        from swui.fork import dress_up_panel as dp

        for obj in selected():  # las del fork viven fuera de los Cuerpos
            if dp.opener(obj) is not None:
                return obj
        return _picked_face_creator() or _first(is_feature)

    def Activated(self):
        from swui.fork import dress_up_panel as dp

        obj = self.target()
        own = dp.opener(obj)  # Mover/Copiar o Eliminar sólidos: panel propio del fork
        if own is not None:
            own[1](own[0])
        else:
            from swui.fork import edit_context as ec

            ec.set_edit(obj)  # también editando la pieza dentro de un ensamblaje


class _EditSketch(_Command):
    menu = "Editar croquis"
    tip = "Abre el croquis de la operación"

    def target(self):
        for o in selected():
            if _sketch3d(o) is not None:
                return _sketch3d(o)
        obj = _first(lambda o: is_sketch(o) or is_feature(o))
        if obj is None or is_sketch(obj):
            return obj
        maker = _picked_face_creator()  # cara elegida: el croquis de la operación que la creó, como SW
        if maker is not None and _profile_sketch(maker) is not None:
            return _profile_sketch(maker)
        return _profile_sketch(obj)

    def Activated(self):
        target = self.target()
        if _sketch3d(target) is not None:
            from swui.fork import sketch3d_panel

            sketch3d_panel.open_sketch(target, draw=False)
            return
        from swui.fork import edit_context as ec

        ec.set_edit(target)  # también editando la pieza dentro de un ensamblaje


class _Suppress(_Command):
    menu = "Suprimir"
    tip = "Deja de calcular la operación y las que dependen de ella (siguen en el árbol)"

    def target(self):
        objs = [o for o in selected() if is_feature(o) and body_of(o) is not None and not _suppressed(o)]
        return objs or None

    def Activated(self):
        objs = self.target()
        _transaction(objs[0].Document, "Suprimir", lambda: [suppress(o) for o in objs])


class _Unsuppress(_Command):
    menu = "Desactivar supresión"
    tip = "Vuelve a calcular la operación (las que dependen de ella siguen suprimidas)"
    with_children = False

    def target(self):
        objs = [o for o in selected() if is_feature(o) and body_of(o) is not None and _suppressed(o)]
        return objs or None

    def Activated(self):
        objs = self.target()
        _transaction(objs[0].Document, self.menu,
                     lambda: [unsuppress(o, self.with_children) for o in objs])


class _UnsuppressAll(_Unsuppress):
    menu = "Desactivar supresión con dependientes"
    tip = "Vuelve a calcular la operación y las que dependen de ella"
    with_children = True


class _Rollback(_Command):
    menu = "Retroceder"
    tip = "Lleva la barra de retroceso justo antes de esta operación"

    def target(self):
        return _first(is_feature)

    def Activated(self):
        obj = self.target()
        body = body_of(obj)
        _transaction(obj.Document, "Retroceder", lambda: set_tip(body, rollback_target(features(body), obj)))


class _RollForward(_Command):
    menu = "Avanzar"
    tip = "Lleva la barra de retroceso una operación más abajo"
    where = "forward"

    def target(self):
        for obj in selected():
            body = obj if getattr(obj, "TypeId", "") == BODY else body_of(obj)
            if body is not None and rolled_back(features(body), body.Tip):
                return body
        return None

    def Activated(self):
        roll_to(self.target(), self.where)


class _RollToEnd(_RollForward):
    menu = "Avanzar hasta el final"
    tip = "Lleva la barra de retroceso al final del árbol"
    where = "end"


class _MoveUp(_Command):
    menu = "Mover arriba"
    tip = "Cambia el orden: la operación se calcula antes que la de arriba"
    direction = "up"

    def target(self):
        return _first(is_feature)

    def Activated(self):
        from swui.compat import QtWidgets

        obj = self.target()
        why = move_blocker(obj, self.direction)
        mw = FreeCADGui.getMainWindow()
        if why:
            QtWidgets.QMessageBox.information(mw, "No se puede mover", why)
            return
        doc = obj.Document
        broken_before = set(_broken(doc))
        lost = _transaction(doc, self.menu, lambda: move(obj, self.direction)) or []
        broken = [doc.getObject(n).Label for n in _broken(doc) if n not in broken_before]
        lines = ["%s perdió las aristas o caras que tenía elegidas." % f.Label for f, _s in lost]
        lines += ["%s quedó con error." % label for label in broken
                  if label not in [f.Label for f, _s in lost]]
        if lines:
            answer = QtWidgets.QMessageBox.question(
                mw, "Mover", "\n".join(lines) + "\n\n¿Deshacer el cambio de orden?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No)
            if answer == QtWidgets.QMessageBox.StandardButton.Yes:
                doc.undo()
                doc.recompute()


def _broken(doc):
    """Nombres de las operaciones con error."""
    return [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]


class _MoveDown(_MoveUp):
    menu = "Mover abajo"
    tip = "Cambia el orden: la operación se calcula después que la de abajo"
    direction = "down"


class _ParentChild(_Command):
    menu = "Padre/Hijo..."
    tip = "De qué depende esta operación y qué depende de ella"

    def target(self):
        return _first(lambda o: is_feature(o) or is_sketch(o))

    def Activated(self):
        from swui.fork import tree_dialogs

        tree_dialogs.show_parent_child(self.target())


COMMANDS = (
    (EDIT, _EditFeature), (EDIT_SKETCH, _EditSketch),
    (SUPPRESS, _Suppress), (UNSUPPRESS, _Unsuppress), (UNSUPPRESS_ALL, _UnsuppressAll),
    (ROLLBACK, _Rollback), (ROLL_FORWARD, _RollForward), (ROLL_END, _RollToEnd),
    (MOVE_UP, _MoveUp), (MOVE_DOWN, _MoveDown), (PARENT_CHILD, _ParentChild),
)


def install():
    """Comandos, menú del clic derecho y observador de documentos."""
    global _menu, _observer
    for name, cls in COMMANDS:
        try:
            FreeCADGui.addCommand(name, cls())
        except Exception:
            pass  # ya registrado
    try:
        from swui.fork import context_menus

        context_menus.register_check()
    except Exception:
        pass
    if _menu is None and hasattr(FreeCADGui, "addWorkbenchManipulator"):
        _menu = _MenuManipulator()
        FreeCADGui.addWorkbenchManipulator(_menu)
    if _observer is None:
        _observer = _Observer()
        FreeCAD.addDocumentObserver(_observer)
    from swui import layout

    if getattr(layout.enter, "_swui_tree", False):
        return
    original_enter, original_leave = layout.enter, layout.leave

    def enter(_original=original_enter):
        result = _original()
        _menu_order(True)
        return result

    def leave(_original=original_leave):
        _menu_order(False)
        return _original()

    enter._swui_tree = leave._swui_tree = True
    layout.enter, layout.leave = enter, leave


def _menu_order(on):
    """Ordenar los menús contextuales solo dentro de LikeSolidWorks UI."""
    global _menu_show
    try:
        if _menu_show is None:
            _menu_show = _MenuShow()
        _menu_show.set(on)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Orden del menú:\n%s\n" % traceback.format_exc())
