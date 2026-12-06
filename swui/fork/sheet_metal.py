# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Chapa metálica (fase 1) sobre el addon SheetMetal: lo que no necesita interfaz.

Por debajo todo es de SheetMetal (no se reimplementa): la Brida base es su BaseBend
(SMBaseBend), la Brida de arista su Bend (SMBendWall) y el desarrollo su Unfold (SMUnfold,
desarrollador nuevo). El fork pone encima los nombres, paneles y flujo de SW:
- Parámetros de chapa en la Brida base (como la operación "Chapa-metálica" de SW): espesor,
  radio de plegado (de fábrica atado al espesor: el usuario usa radio = espesor) y factor K
  (propiedad `SWUI_KFactor`, nombre estable). Las bridas de arista atan su radio al de la
  Brida base con una ecuación ("Usar radio predeterminado") y el desarrollo su factor K.
- Desarrollo: un Unfold por Cuerpo, marcado con `SWUI_FlatOf` (nombre del Cuerpo, nombre
  estable). La cara fija es la cara grande de la Brida base, buscada en la punta del Cuerpo
  cada vez que se usa (así sigue a las bridas que se agregan después).
- DXF: escrito acá (R12, el más compatible): contorno y agujeros en la capa CONTORNO, líneas
  de plegado en PLEGADO con línea de trazos. El exportador de FreeCAD pone las capas según los
  grupos del documento y no lleva el tipo de línea (probado 2026-10-27).

- Desdoblar/Doblar (como SW): el desarrollo de SheetMetal queda en su lugar, apoyado en la cara
  fija; Desdoblar abre un croquis en el Cuerpo sobre la cara fija (marca `CUT_MARK`) y Doblar
  arma con él el "Wrap Cutout" de SheetMetal (SMSketchOnSheet), que enrolla sobre los pliegues lo
  que se dibujó encima del desarrollo. Verificado: ranura de 10x20 que cruza el pliegue -> saca
  400 mm³ y, vuelta a desplegar, aparece justo donde se dibujó.

Verificado en FreeCAD 1.1.4 + SheetMetal 0.8.26 sin GUI: placa 100x50x2 con brida de arista de
30 (exterior virtual), radio 2, K 0,5: desarrollo 76,712 = 46 + 26 + π/2·(2 + 0,5·2).
Los croquis del desarrollo los arma SheetMetal solo con interfaz (usa ViewObject).
"""

import json
import math
import re

import FreeCAD

SM_MODULES = ("SheetMetalTools", "SheetMetalBaseCmd", "SheetMetalCmd", "SheetMetalUnfoldCmd")
K_PROP = "SWUI_KFactor"  # factor K de la pieza, en la Brida base (nombre estable)
FLAT_PROP = "SWUI_FlatOf"  # en el desarrollo: Name del Cuerpo (nombre estable)
DEFAULT_K = 0.5  # como SW de fábrica
DEFAULT_THICKNESS = 2.0  # espesor al empezar una Brida base (siempre este: usuario, 2026-10-31)
DEFAULT_LENGTH = 20.0  # largo al empezar una Brida de arista (siempre este)
# Nombres en el árbol, los del SW 2018 del usuario (leídos en su SW, 2026-10-31). Solo el Label:
# los objetos viejos conservan el suyo ("Brida-Base1", "Desarrollo").
BASE_LABEL = "Brida base"
WALL_LABEL = "Brida de arista"
FLAT_LABEL = "Chapa desplegada"
PREFS = "User parameter:BaseApp/Preferences/Mod/LikeSolidWorksUI/Chapa"

OUTLINE_LAYER = "CONTORNO"
BEND_LAYER = "PLEGADO"
DASH = (5.0, 2.5)  # trazo y espacio de la línea de plegado (mm)

SHEET_PROP = "SWUI_Sheet"  # en un Cuerpo convertido (pieza importada): JSON con espesor, radio, K, cara fija (nombre estable)

CUT_MARK = "SWUI_UnfoldCut"  # en el croquis de Desdoblar: todavía sin doblar (nombre estable)

KINDS = {"SMBaseBend": "base", "SMBendWall": "wall", "SMHem": "hem", "SMUnfold": "flat",
         "SMSketchOnSheet": "wrap"}
TOL = 1e-6


def available():
    """¿Está instalado el addon SheetMetal?"""
    try:
        for name in SM_MODULES:
            __import__(name)
        return True
    except Exception:
        return False


def usable():
    """¿Funciona la chapa de FreeWorks con esta versión de SheetMetal y FreeCAD? (chequeo de compatibilidad
    "chapa_sheetmetal"; corre la primera vez)"""
    from swui.fork import compat_check

    return compat_check.use("chapa_sheetmetal")


OFF_TEXT = ("Con esta versión de SheetMetal o de FreeCAD, la chapa de FreeWorks quedó apagada: use los comandos "
            "del banco SheetMetal. El detalle está en FreeWorks > Compatibilidad con FreeCAD...")


MISSING_TEXT = ("Para la chapa hace falta el addon SheetMetal (Herramientas > Gestor de complementos > "
                "SheetMetal). Después reinicie FreeCAD.")


def kind(obj):
    """"base" (Brida base), "wall" (Brida de arista), "flat" (desarrollo) o None."""
    try:
        proxy = obj.Proxy
    except Exception:
        return None
    return KINDS.get(type(proxy).__name__)


def body_of(obj):
    try:
        body = getattr(obj, "_Body", None)
        if body is not None:
            return body
        parent = obj.getParentGeoFeatureGroup()
        return parent if parent is not None and parent.TypeId == "PartDesign::Body" else None
    except Exception:
        return None


def sheet_base(body):
    """La Brida base del Cuerpo (la primera), o None si el Cuerpo no es de chapa."""
    for obj in getattr(body, "Group", []):
        if kind(obj) == "base":
            return obj
    return None


def read_spec(text):
    """JSON de SHEET_PROP -> dict (o None si no hay o está roto)."""
    try:
        data = json.loads(text or "")
    except Exception:
        return None
    if not isinstance(data, dict) or "thickness" not in data:
        return None
    data.setdefault("k", DEFAULT_K)
    data.setdefault("radius", data["thickness"])
    # números de verdad, controlados al leer (un dato roto daba ValueError en thickness / radius:
    # Issue #56); espesor > 0, radio >= 0, K entre 0 y 1
    import math

    try:
        for key in ("thickness", "radius", "k"):
            data[key] = float(data[key])
            if not math.isfinite(data[key]):
                return None
    except (TypeError, ValueError):
        return None
    if data["thickness"] <= 0 or data["radius"] < 0 or not 0 <= data["k"] <= 1:
        return None
    return data


def spec(body):
    return read_spec(getattr(body, SHEET_PROP, "")) if body is not None else None


def write_spec(body, data):
    if SHEET_PROP not in body.PropertiesList:
        body.addProperty("App::PropertyString", SHEET_PROP, "SWUI", "Chapa convertida (fork de LikeSolidWorks UI)")
        body.setEditorMode(SHEET_PROP, 2)
    text = json.dumps(data, sort_keys=True)
    if getattr(body, SHEET_PROP) != text:
        setattr(body, SHEET_PROP, text)


def is_sheet_body(body):
    return body is not None and (sheet_base(body) is not None or spec(body) is not None)


def sheet_bodies(doc):
    return [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and is_sheet_body(o)]


def radius(body):
    base = sheet_base(body)
    if base is not None:
        return float(base.Radius.Value)
    data = spec(body)
    return float(data["radius"]) if data else 0.0


def body_k(body):
    base = sheet_base(body)
    if base is not None:
        return k_factor(base)
    data = spec(body)
    return float(data["k"]) if data else DEFAULT_K


def ensure_k(base):
    if K_PROP not in base.PropertiesList:
        base.addProperty("App::PropertyFloat", K_PROP, "Chapa", "Factor K (fork de LikeSolidWorks UI)")
        setattr(base, K_PROP, DEFAULT_K)


def k_factor(base):
    return float(getattr(base, K_PROP, DEFAULT_K))


def thickness(body):
    base = sheet_base(body)
    if base is not None:
        return float(base.Thickness.Value)
    data = spec(body)
    return float(data["thickness"]) if data else 0.0


# --- Preferencias (lo último usado: largo de un perfil abierto y del dobladillo) ---


def last(name, default):
    try:
        return FreeCAD.ParamGet(PREFS).GetFloat(name, default)
    except Exception:
        return default


def remember(name, value):
    try:
        FreeCAD.ParamGet(PREFS).SetFloat(name, float(value))
    except Exception:
        pass


# --- Nombres ------------------------------------------------------------------


def fmt_mm(value):
    """2 -> "2", 1.5 -> "1,5", 0.75 -> "0,75" (coma decimal, sin ceros de más)."""
    text = ("%.3f" % float(value)).rstrip("0").rstrip(".")
    return text.replace(".", ",")


def clean_name(text):
    return re.sub(r'[<>:"/\\|?*]+', "_", (text or "").strip()).strip(". ")


def dxf_filename(part, thick, material=None):
    """("Soporte", 1.5, "SAE 1010") -> "Soporte_1,5mm_SAE 1010.dxf" (pieza + espesor + material)."""
    parts = [clean_name(part) or "Pieza", fmt_mm(thick) + "mm"]
    if material and clean_name(material):
        parts.append(clean_name(material))
    return "_".join(parts) + ".dxf"


def next_label(prefix, used):
    """("Brida base", {"Brida base1"}) -> "Brida base2" (como SW)."""
    n = 1
    while "%s%d" % (prefix, n) in used:
        n += 1
    return "%s%d" % (prefix, n)


# --- DXF (sin FreeCAD) ------------------------------------------------------------


def _num(v):
    text = "%.6f" % v
    text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def dxf_text(entities):
    """
    Archivo DXF R12 de entidades ("LINE", capa, x1, y1, x2, y2), ("ARC", capa, cx, cy, r,
    ángulo_inicio, ángulo_fin) en grados y antihorario, ("CIRCLE", capa, cx, cy, r).
    Capas CONTORNO (continua) y PLEGADO (trazos); unidades mm.
    """
    out = []

    def put(code, value):
        out.append("%3d" % code)
        out.append(value if isinstance(value, str) else _num(value))

    put(0, "SECTION"); put(2, "HEADER")
    put(9, "$ACADVER"); put(1, "AC1009")
    put(9, "$INSUNITS"); out += [" 70", "4"]
    put(9, "$LTSCALE"); put(40, 1.0)
    put(0, "ENDSEC")
    put(0, "SECTION"); put(2, "TABLES")
    put(0, "TABLE"); put(2, "LTYPE"); out += [" 70", "2"]
    put(0, "LTYPE"); put(2, "CONTINUOUS"); out += [" 70", "0"]; put(3, "Solid line")
    out += [" 72", "65", " 73", "0"]; put(40, 0.0)
    put(0, "LTYPE"); put(2, "DASHED"); out += [" 70", "0"]; put(3, "__ __ __ __")
    out += [" 72", "65", " 73", "2"]; put(40, DASH[0] + DASH[1]); put(49, DASH[0]); put(49, -DASH[1])
    put(0, "ENDTAB")
    put(0, "TABLE"); put(2, "LAYER"); out += [" 70", "2"]
    for name, color, ltype in ((OUTLINE_LAYER, "7", "CONTINUOUS"), (BEND_LAYER, "1", "DASHED")):
        put(0, "LAYER"); put(2, name); out += [" 70", "0", " 62", color]; put(6, ltype)
    put(0, "ENDTAB")
    put(0, "ENDSEC")
    put(0, "SECTION"); put(2, "ENTITIES")
    for ent in entities:
        typ, layer = ent[0], ent[1]
        put(0, typ); put(8, layer)
        if layer == BEND_LAYER:
            put(6, "DASHED")  # también en la entidad: hay programas que no leen el de la capa
        if typ == "LINE":
            put(10, ent[2]); put(20, ent[3]); put(30, 0.0)
            put(11, ent[4]); put(21, ent[5]); put(31, 0.0)
        elif typ == "ARC":
            put(10, ent[2]); put(20, ent[3]); put(30, 0.0); put(40, ent[4])
            put(50, ent[5] % 360.0); put(51, ent[6] % 360.0)
        elif typ == "CIRCLE":
            put(10, ent[2]); put(20, ent[3]); put(30, 0.0); put(40, ent[4])
    put(0, "ENDSEC")
    put(0, "EOF")
    return "\n".join(out) + "\n"


def shift(entities, dx, dy):
    """Correr las entidades (p. ej. para que el desarrollo arranque en 0,0)."""
    out = []
    for ent in entities:
        if ent[0] == "LINE":
            out.append((ent[0], ent[1], ent[2] + dx, ent[3] + dy, ent[4] + dx, ent[5] + dy))
        else:
            out.append((ent[0], ent[1], ent[2] + dx, ent[3] + dy) + tuple(ent[4:]))
    return out


def merge_lines(entities, tol=1e-6):
    """
    Unir rectas seguidas sobre la misma línea (SheetMetal corta el contorno donde empieza y
    termina cada pliegue). Solo se unen dos rectas de la misma capa que comparten una punta a la
    que no llega nada más.
    """
    lines = [list(e) for e in entities if e[0] == "LINE"]
    rest = [e for e in entities if e[0] != "LINE"]

    def key(x, y):
        return (round(x / tol), round(y / tol)) if tol else (x, y)

    changed = True
    while changed:
        changed = False
        ends = {}
        for i, ln in enumerate(lines):
            for x, y in ((ln[2], ln[3]), (ln[4], ln[5])):
                ends.setdefault(key(x, y), []).append(i)
        for e in rest:  # un arco que llega a esa punta impide unir
            if e[0] == "ARC":
                for ang in (e[5], e[6]):
                    x = e[2] + e[4] * math.cos(math.radians(ang))
                    y = e[3] + e[4] * math.sin(math.radians(ang))
                    ends.setdefault(key(x, y), []).append(-1)
        for pt, users in ends.items():
            if len(users) != 2 or -1 in users or users[0] == users[1]:
                continue
            a, b = lines[users[0]], lines[users[1]]
            if a[1] != b[1]:
                continue
            pa = [(a[2], a[3]), (a[4], a[5])]
            pb = [(b[2], b[3]), (b[4], b[5])]
            fa = pa[1] if key(*pa[0]) == pt else pa[0]  # punta libre de cada una
            fb = pb[1] if key(*pb[0]) == pt else pb[0]
            ux, uy = fa[0] - fb[0], fa[1] - fb[1]
            length = math.hypot(ux, uy)
            if length <= tol:
                continue
            # la punta compartida sobre la recta entre las dos puntas libres
            sx, sy = pt[0] * tol, pt[1] * tol
            if abs((sx - fb[0]) * uy - (sy - fb[1]) * ux) / length > 1e-4:
                continue
            lines[users[0]] = ["LINE", a[1], fb[0], fb[1], fa[0], fa[1]]
            del lines[users[1]]
            changed = True
            break
    return [tuple(ln) for ln in lines] + rest


def extent(entities):
    """(xmin, ymin, xmax, ymax) aproximado (los arcos por su caja completa)."""
    xs, ys = [], []
    for ent in entities:
        if ent[0] == "LINE":
            xs += [ent[2], ent[4]]
            ys += [ent[3], ent[5]]
        else:
            xs += [ent[2] - ent[4], ent[2] + ent[4]]
            ys += [ent[3] - ent[4], ent[3] + ent[4]]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 0.0, 0.0)


# --- Muescas de plegado (decidido por el usuario el 01/11; hechas el 29/11) ---------------
# Para plegadoras sin control numérico: el plegador alinea el punzón con dos muescas en V, una en
# cada punta de la línea de plegado. Se calculan sobre las entidades del DXF (no en el 3D: un corte
# en la zona del doblez arriesga el desplegado de SheetMetal), así caen siempre en su lugar.

NOTCH_DEPTH = 2.0  # mm: profundidad de la V (de la abertura a la punta)
NOTCH_WIDTH = 2.0  # mm: abertura de la V en el borde, medida a través de la línea de plegado
NOTCH_PREF = "BendNotches"  # en PREFS: casilla "Muescas de plegado" (apagada por defecto)
_NOTCH_TOL = 0.01  # mm: la punta de la línea de plegado tiene que estar sobre el contorno


def notches_enabled():
    """¿Exportar DXF pone las muescas de plegado? (casilla de la pestaña Chapa, apagada por defecto)."""
    return FreeCAD.ParamGet(PREFS).GetBool(NOTCH_PREF, False)


def set_notches(on):
    FreeCAD.ParamGet(PREFS).SetBool(NOTCH_PREF, bool(on))


def bend_notches(entities, depth=NOTCH_DEPTH, width=NOTCH_WIDTH):
    """
    Agrega una muesca en V en cada punta de cada línea de plegado que termina sobre una recta del
    contorno: la V tiene `width` de abertura (a través de la línea de plegado) sobre ese borde y la
    punta `depth` hacia adentro, justo sobre la línea (centro del doblez). Va en la capa CONTORNO,
    para que la corte el láser. Devuelve (entidades nuevas, avisos): un aviso por cada punta sin
    muesca (la línea termina adentro de la chapa, en un arco, en una esquina o casi paralela al
    borde); esas puntas quedan como estaban.
    """
    out = list(entities)
    avisos = []
    bends = [e for e in out if e[0] == "LINE" and e[1] == BEND_LAYER]
    for n, bend in enumerate(bends, 1):
        ends = ((bend[2], bend[3], bend[4], bend[5]), (bend[4], bend[5], bend[2], bend[3]))
        for px, py, qx, qy in ends:
            length = math.hypot(qx - px, qy - py)
            if length <= 2 * depth:
                avisos.append("plegado %d: muy corto para muescas" % n)
                break
            dx, dy = (qx - px) / length, (qy - py) / length  # hacia adentro, por la línea de plegado
            where = "punta (%.1f; %.1f) del plegado %d" % (px, py, n)
            hit = None
            for i, ent in enumerate(out):
                if ent[1] != OUTLINE_LAYER:
                    continue
                if ent[0] == "LINE":
                    ax, ay, bx, by = ent[2:6]
                    seg = math.hypot(bx - ax, by - ay)
                    if seg <= _NOTCH_TOL:
                        continue
                    ux, uy = (bx - ax) / seg, (by - ay) / seg
                    s = (px - ax) * ux + (py - ay) * uy
                    if -_NOTCH_TOL <= s <= seg + _NOTCH_TOL and abs((px - ax) * uy - (py - ay) * ux) <= _NOTCH_TOL:
                        hit = (i, ax, ay, bx, by, ux, uy, s, seg)
                        break
                else:
                    r = math.hypot(px - ent[2], py - ent[3])
                    if abs(r - ent[4]) > _NOTCH_TOL:
                        continue
                    if ent[0] == "ARC":  # solo dentro del tramo del arco (antihorario de a1 a a2)
                        ang = math.degrees(math.atan2(py - ent[3], px - ent[2])) % 360.0
                        a1, a2 = ent[5] % 360.0, ent[6] % 360.0
                        span = (a2 - a1) % 360.0 or 360.0
                        holgura = math.degrees(_NOTCH_TOL / max(ent[4], 1e-9))
                        if (ang - a1) % 360.0 > span + holgura and (a1 - ang) % 360.0 > holgura:
                            continue
                    hit = (i, None)
                    break
            if hit is None:
                avisos.append("%s: termina adentro de la chapa, sin muesca" % where)
                continue
            if hit[1] is None:
                avisos.append("%s: termina sobre un arco, sin muesca" % where)
                continue
            i, ax, ay, bx, by, ux, uy, s, seg = hit
            sin_a = abs(dx * uy - dy * ux)  # seno del ángulo entre la línea de plegado y el borde
            if sin_a < 0.25:
                avisos.append("%s: el borde va casi a lo largo del plegado, sin muesca" % where)
                continue
            t = (width / 2.0) / sin_a  # a lo largo del borde, para abrir `width` a través del plegado
            if s - t < _NOTCH_TOL or s + t > seg - _NOTCH_TOL:
                avisos.append("%s: muy cerca de una esquina del contorno, sin muesca" % where)
                continue
            p1 = (ax + ux * (s - t), ay + uy * (s - t))
            p2 = (ax + ux * (s + t), ay + uy * (s + t))
            tip = (px + dx * depth, py + dy * depth)
            layer = out[i][1]
            out[i:i + 1] = [("LINE", layer, ax, ay, p1[0], p1[1]), ("LINE", layer, p1[0], p1[1], tip[0], tip[1]),
                            ("LINE", layer, tip[0], tip[1], p2[0], p2[1]), ("LINE", layer, p2[0], p2[1], bx, by)]
    return out, avisos


# --- Geometría (con FreeCAD) --------------------------------------------------------


def edges_to_entities(edges, layer):
    """Aristas planas (en el plano XY) -> entidades DXF; lo que no es recta o arco va en tramos."""
    out = []
    for edge in edges:
        curve = edge.Curve
        name = type(curve).__name__
        if name in ("Line", "LineSegment"):
            a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
            if a.distanceToPoint(b) > TOL:
                out.append(("LINE", layer, a.x, a.y, b.x, b.y))
            continue
        if name == "Circle":
            c, r = curve.Center, curve.Radius
            if edge.isClosed() or abs(edge.LastParameter - edge.FirstParameter - 2 * math.pi) < 1e-9:
                out.append(("CIRCLE", layer, c.x, c.y, r))
                continue
            p1, p2 = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
            if curve.Axis.z < 0:
                p1, p2 = p2, p1  # el arco gira al revés: en DXF siempre antihorario
            a1 = math.degrees(math.atan2(p1.y - c.y, p1.x - c.x))
            a2 = math.degrees(math.atan2(p2.y - c.y, p2.x - c.x))
            out.append(("ARC", layer, c.x, c.y, r, a1, a2))
            continue
        pts = edge.discretize(Deflection=0.01)
        for a, b in zip(pts, pts[1:]):
            if a.distanceToPoint(b) > TOL:
                out.append(("LINE", layer, a.x, a.y, b.x, b.y))
    return out


def _is_plane(face):
    try:
        return type(face.Surface).__name__ == "Plane"
    except Exception:
        return False


def fixed_face(body):
    """
    Cara fija del desarrollo (como la "cara fija" de SW): en la punta del Cuerpo, la cara plana
    más grande que está sobre la cara grande de la Brida base. Devuelve "FaceN" o None.
    """
    base, tip = sheet_base(body), body.Tip
    if tip is None:
        return None
    if base is None:
        data = spec(body)
        return face_at(tip.Shape, data["face"]) if data and data.get("face") else None
    planes = [f for f in base.Shape.Faces if _is_plane(f)]
    if not planes:
        return None
    # De las dos caras grandes (arriba y abajo), siempre la que mira para el lado del croquis:
    # así el desarrollo no sale espejado de una vez a la otra.
    try:
        up = base.BendSketch.getGlobalPlacement().Rotation.multVec(FreeCAD.Vector(0, 0, 1))
    except Exception:
        up = FreeCAD.Vector(0, 0, 1)
    top = max(f.Area for f in planes)
    ref = max(planes, key=lambda f: (f.Area > top * (1 - 1e-6), f.normalAt(0, 0).dot(up), f.Area))
    n = ref.normalAt(0, 0)
    p = ref.CenterOfMass
    best, area = None, 0.0
    for i, face in enumerate(tip.Shape.Faces):
        if not _is_plane(face):
            continue
        m = face.normalAt(0, 0)
        if abs(abs(m.dot(n)) - 1.0) > 1e-6 or abs((face.CenterOfMass - p).dot(n)) > 1e-4:
            continue
        try:
            overlap = face.common(ref).Area
        except Exception:
            overlap = 0.0
        if overlap > TOL and face.Area > area:
            best, area = "Face%d" % (i + 1), face.Area
    return best


def face_key(face):
    """Cara plana -> [x, y, z, nx, ny, nz] (un punto adentro y la normal) para volver a encontrarla."""
    u0, u1, v0, v1 = face.ParameterRange
    p = face.valueAt((u0 + u1) / 2, (v0 + v1) / 2)
    if not face.isInside(p, 1e-6, True):
        p = face.CenterOfMass
    n = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
    return [p.x, p.y, p.z, n.x, n.y, n.z]


def face_at(shape, key):
    """La cara plana de shape que pasa por el punto de key con la misma normal ("FaceN" o None)."""
    p = FreeCAD.Vector(*key[:3])
    n = FreeCAD.Vector(*key[3:6])
    vertex = None
    best, area = None, 0.0
    for i, face in enumerate(shape.Faces):
        if not _is_plane(face):
            continue
        m = face.normalAt(0, 0)
        if m.dot(n) < 1 - 1e-6 or abs((face.CenterOfMass - p).dot(m)) > 1e-4:
            continue
        try:
            import Part

            vertex = vertex or Part.Vertex(p)
            inside = face.distToShape(vertex)[0] < 1e-4
        except Exception:
            inside = False
        if inside and face.Area > area:
            best, area = "Face%d" % (i + 1), face.Area
    return best


def detect_thickness(shape, face_name):
    """Espesor de una chapa sin historia (pieza importada) desde una de sus caras grandes, o None."""
    try:
        index = int(face_name[4:]) - 1
        face = shape.Faces[index]
    except Exception:
        return None
    try:
        import SheetMetalNewUnfolder

        value = float(SheetMetalNewUnfolder.EstimateThickness.using_best_method(shape, index))
        if value > TOL:
            return value
    except Exception:
        pass
    # respaldo: la cara paralela de enfrente más cercana
    n = face.normalAt(0, 0)
    found = None
    for other in shape.Faces:
        if other.isSame(face) or not _is_plane(other):
            continue
        if abs(abs(other.normalAt(0, 0).dot(n)) - 1) > 1e-6:
            continue
        d = abs((other.CenterOfMass - face.CenterOfMass).dot(n))
        if d > TOL and (found is None or d < found):
            found = d
    return found


def detect_radius(shape, thick):
    """
    Radio interior de plegado, o None: el de la mayoría de los pliegues (cilindro con su par coaxial
    a radio + espesor), como SW. Un dobladillo de radio más chico no manda; si empatan, el mayor.
    """
    cyls = [f.Surface for f in shape.Faces if type(f.Surface).__name__ == "Cylinder"]
    count = {}
    for c in cyls:
        for o in cyls:
            if abs(o.Radius - c.Radius - thick) > 1e-3 or abs(abs(o.Axis.dot(c.Axis)) - 1) > 1e-6:
                continue
            if (o.Center - c.Center).cross(c.Axis).Length > 1e-3:
                continue
            r = round(c.Radius, 6)
            count[r] = count.get(r, 0) + 1
            break
    if not count:
        return None
    return max(count, key=lambda r: (count[r], r))


def flat_body(flat):
    """
    El Cuerpo de chapa de un desarrollo de FreeWorks (None si no es uno). Por el vínculo
    `baseObject` de SheetMetal, que FreeCAD lleva a la copia al copiar y pegar (#22): la marca
    FLAT_PROP guarda el nombre, y en una copia seguía diciendo el del original. La marca queda
    para reconocer los desarrollos de FreeWorks y para archivos sin vínculo.
    """
    if kind(flat) != "flat" or FLAT_PROP not in flat.PropertiesList:
        return None
    try:
        source = flat.baseObject[0] if flat.baseObject else None
    except Exception:
        source = None
    if source is not None:
        if source.TypeId == "PartDesign::Body":
            return source
        inner = _linked_body(flat)
        if inner is not None:
            return inner
        # archivos viejos: el desarrollo apuntaba a la punta del Cuerpo (ensure_flat los pasa)
        return body_of(source)
    return flat.Document.getObject(getattr(flat, FLAT_PROP, "") or "")


def _linked_body(flat):
    """
    Pieza de varios Cuerpos en el contenedor "Pieza" (part_container): el desarrollo queda en la raíz y FreeCAD
    guarda su vínculo al Cuerpo como (Pieza, ["Cuerpo.FaceN"]) (sale del alcance del grupo). El Cuerpo es el
    primer nombre del camino; None si no es eso (#139).
    """
    try:
        source, subs = flat.baseObject[0], list(flat.baseObject[1])
    except Exception:
        return None
    if source is None or source.TypeId == "PartDesign::Body" or not subs or "." not in str(subs[0]):
        return None
    obj = flat.Document.getObject(str(subs[0]).split(".")[0])
    return obj if obj is not None and obj.TypeId == "PartDesign::Body" else None


def flat_link(flat, body, face):
    """
    El vínculo del desarrollo a la cara fija del Cuerpo, como lo guarda FreeCAD: (Cuerpo, ["FaceN"]) o, si el
    Cuerpo está en un contenedor que el desarrollo no comparte, (contenedor, ["Cuerpo.FaceN"]). Poner
    (Cuerpo, [...]) en ese caso lo convierte FreeCAD solo y el desarrollo dejaba de reconocerse (#139).
    """
    try:
        scope = flat.getParentGeoFeatureGroup() if flat is not None else None
    except Exception:
        scope = None
    path, top = [], body
    while True:
        try:
            parent = top.getParentGeoFeatureGroup()
        except Exception:
            parent = None
        if parent is None or parent is scope:
            break
        path.insert(0, top.Name)
        top = parent
    if top is body:
        return (body, [face])
    return (top, [".".join(path + [face])])


def points_to_body(flat, body):
    """¿El desarrollo apunta a la pieza entera (el Cuerpo, directo o por su contenedor)? No a una operación."""
    try:
        source = flat.baseObject[0] if flat.baseObject else None
        subs = list(flat.baseObject[1]) if flat.baseObject else []
    except Exception:
        return False
    if source is body:
        return True
    # por el contenedor, solo "Cuerpo.Cara": "Cuerpo.Operación.Cara" es el desarrollo de antes de un corte
    # (Editar croquis sobre el desarrollo), que no se pisa (revisión del 30/11)
    return (source is not None and _linked_body(flat) is body and len(subs) == 1
            and len(str(subs[0]).split(".")) == 2)


def flat_of(body):
    for obj in body.Document.Objects:
        if kind(obj) == "flat" and flat_body(obj) is body:
            return obj
    return None


def flat_label(body):
    """"Chapa desplegada1", "Chapa desplegada2"... (como SW, uno por sólido de chapa)."""
    return next_label(FLAT_LABEL, set(o.Label for o in body.Document.Objects))


def sketch_object_name(name):
    """"Chapa desplegada1_Sketch" -> "Chapa_desplegada1_Sketch" (el Name que le da FreeCAD)."""
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def patch_sketch_names():
    """
    SheetMetal nombra los croquis del desarrollo con el Label ("<Label>_Sketch") y busca los de
    la vez anterior por ese texto entre los Name; con un espacio en el Label ("Chapa
    desplegada1") FreeCAD cambia el Name y no los encuentra: los borra y crea otros en cada
    recálculo. Paso el nombre ya como lo deja FreeCAD. Si SheetMetal cambia, queda como antes
    (funciona igual, solo rehace los croquis).
    """
    try:
        import SheetMetalNewUnfolder

        tools = SheetMetalNewUnfolder.SketchExtraction
        orig = tools.edges_to_sketch_object
    except Exception:
        return False
    if getattr(orig, "_swui", False):
        return True

    def edges_to_sketch_object(edges, object_name, *args, **kw):
        return orig(edges, sketch_object_name(object_name), *args, **kw)

    edges_to_sketch_object._swui = True
    tools.edges_to_sketch_object = staticmethod(edges_to_sketch_object) if isinstance(
        tools.__dict__.get("edges_to_sketch_object"), staticmethod) else edges_to_sketch_object
    patch_top_face()
    patch_unfold_document()
    return True


TOP_FACE_TOL = 1e-6  # rad: cara de arriba del desarrollo "paralela" a la cara fija (SheetMetal pide 1e-12)


def _top_face_normal(shape, normal):
    """La normal exacta de la cara del desarrollo alineada con `normal` (a menos de TOP_FACE_TOL); entre varias, la
    de mayor área (no un pedazo chico de la cara de arriba). Si no hay ninguna, `normal` tal cual."""
    best = None
    for f in shape.Faces:
        try:
            n = f.normalAt(0, 0)
            if n.getAngle(normal) >= TOP_FACE_TOL:
                continue
            area = f.Area
        except Exception:
            continue
        if best is None or area > best[0]:
            best = (area, n)
    return best[1] if best is not None else normal


def patch_top_face():
    """
    Para armar los croquis del desarrollo, SheetMetal (0.8.27) busca la cara de arriba entre las que tienen la
    normal de la cara fija con tolerancia 1e-12 rad; por ruido numérico a veces queda a 2e-8 y no encuentra
    ninguna: el desarrollo entero sale vacío y con error (prueba_ventana_azar_chapa, 06/12: 3 pliegues, K 0,25;
    con K 0,5 funciona). Si la estricta no encuentra nada, le paso la normal exacta de la cara más alineada (a menos
    de 1e-6 rad). Si SheetMetal cambia, queda como antes.
    """
    try:
        import SheetMetalNewUnfolder

        tools = SheetMetalNewUnfolder.SketchExtraction
        orig = tools.extract_manually
    except Exception:
        return False
    if getattr(orig, "_swui", False):
        return True

    def extract_manually(unfolded_shape, normal, *args, **kw):
        try:
            return orig(unfolded_shape, normal, *args, **kw)
        except IndexError:
            better = _top_face_normal(unfolded_shape, normal)
            if better is normal:
                raise
            return orig(unfolded_shape, better, *args, **kw)

    extract_manually._swui = True
    extract_manually._swui_original = orig  # el chequeo de compatibilidad mira la forma de la del addon
    tools.extract_manually = staticmethod(extract_manually) if isinstance(
        tools.__dict__.get("extract_manually"), staticmethod) else extract_manually
    return True


def _flat_sketches_visibility(flat):
    """
    Después de recalcular un desarrollo, la visibilidad de sus croquis. Plegada (desarrollo oculto): todos
    ocultos. SheetMetal arma los croquis nuevos visibles (las líneas de plegado y sus textos aparecen con el
    primer plegado): al aceptar una Brida de arista o un Dobladillo con la chapa plegada quedaban flotando sobre
    ella (#125). Con el desarrollo a la
    vista, la misma regla que Aplanar (sheet_panels._sketches_follow): solo las líneas de plegado, así un croquis
    recién creado por un recálculo (p. ej. los textos "90°" del primer plegado) no aparece (revisión del 25/11).
    """
    try:
        doc = flat.Document
        for name in getattr(flat, "UnfoldSketches", []) or []:
            sk = doc.getObject(name)
            if sk is None:
                continue
            want = bool(flat.Visibility) and "_Sketch_Bends" in name
            if bool(sk.Visibility) != want:
                sk.Visibility = want
    except Exception:
        import traceback

        FreeCAD.Console.PrintLog("[SWUI fork] croquis del desarrollo oculto (#125):\n%s\n" % traceback.format_exc())


def _refresh_face(flat):
    """
    Antes de que se recalcule un desarrollo de FreeWorks: la cara fija, buscada de nuevo en la
    pieza (como SW: el desarrollo sigue siempre a la pieza). El desarrollo guarda la cara por su
    número y FreeCAD la pierde ("?Face6") cuando una brida o un dobladillo nuevo rehace las caras;
    antes solo se ponía al día al Aplanar o exportar, y el desarrollo oculto quedaba con error
    después de Aplanar ida y vuelta (#43; reproducido sin ventana: 8 de 10 secuencias al azar).
    """
    body = flat_body(flat)
    if body is None or body.TypeId != "PartDesign::Body":
        return
    # Solo el desarrollo de la pieza entera (apunta al Cuerpo). "Editar croquis sobre el
    # desarrollo" lo apunta a propósito a la operación de antes del corte (sheet_panels.
    # edit_cut_sketch): ése se deja como está (lo encontró la revisión del 12/11).
    if not flat.baseObject or not points_to_body(flat, body):
        return
    face = fixed_face(body)
    if face is not None:
        link = flat_link(flat, body, face)
        if flat.baseObject != link:
            flat.baseObject = link


def patch_unfold_document():
    """
    SheetMetal arma los croquis del desarrollo en FreeCAD.ActiveDocument: si el desarrollo se
    recalcula estando activo OTRO documento, los croquis caen ahí, sueltos (visto con el mouse,
    2026-10-31: Croquis1..3 de ChapaMouse dentro de una pieza nueva). Mientras corre el desarrollo,
    el documento activo es el suyo (sm._active). Si SheetMetal cambia, queda como antes.
    """
    try:
        import SheetMetalUnfoldCmd

        cls = SheetMetalUnfoldCmd.SMUnfold
        orig = cls.execute
    except Exception:
        return False
    if getattr(orig, "_swui", False):
        return True

    def execute(self, fp):
        _refresh_face(fp)
        doc = getattr(fp, "Document", None)
        try:
            if doc is None or FreeCAD.ActiveDocument is doc:
                return orig(self, fp)
            with _active(doc):
                return orig(self, fp)
        finally:
            _flat_sketches_visibility(fp)

    execute._swui = True
    execute._swui_original = orig  # el chequeo de compatibilidad mira la forma del del addon
    cls.execute = execute
    return True


def ensure_flat(body, sketches=True):
    """
    El desarrollo del Cuerpo (lo crea si falta), con la cara fija al día y el factor K de la
    Brida base. sketches: que SheetMetal arme los croquis del desarrollo (solo con interfaz).
    """
    import SheetMetalUnfoldCmd

    patch_sketch_names()
    base = sheet_base(body)
    face = fixed_face(body)
    if face is None:
        raise ValueError("No se encontró la cara fija para desplegar la chapa.")
    if base is not None:
        ensure_k(base)
    flat = flat_of(body)
    doc = body.Document
    # El desarrollo apunta al Cuerpo (misma forma y nombres de caras que la punta): apuntando a la
    # punta, que está adentro del Cuerpo, FreeCAD avisaba en inglés "Link(s) to object(s) 'Bend' go
    # out of the allowed scope 'Unfold'" en cada recálculo (visto con el mouse, 2026-10-31).
    # Mismo desarrollo (probado: misma área y medidas).
    if flat is None:
        flat = doc.addObject("Part::FeaturePython", "Unfold")
        source, subs = flat_link(flat, body, face)  # con el contenedor "Pieza", a través de él (#139)
        SheetMetalUnfoldCmd.SMUnfold(flat, source, subs)
        if FreeCAD.GuiUp:
            SheetMetalUnfoldCmd.SMUnfoldViewProvider(flat.ViewObject)
        flat.addProperty("App::PropertyString", FLAT_PROP, "SWUI", "Desarrollo de (fork de LikeSolidWorks UI)")
        flat.setEditorMode(FLAT_PROP, 2)
        setattr(flat, FLAT_PROP, body.Name)
        flat.Label = flat_label(body)
        flat.Visibility = False
    elif flat.baseObject != flat_link(flat, body, face):
        flat.baseObject = flat_link(flat, body, face)  # también pasa los desarrollos viejos (apuntaban a la punta)
    if getattr(flat, FLAT_PROP) != body.Name:
        setattr(flat, FLAT_PROP, body.Name)  # copia pegada: que la marca diga su Cuerpo (#22)
    if base is not None:
        expr = "%s.%s" % (base.Name, K_PROP)
        if dict(flat.ExpressionEngine).get("KFactor") != expr:
            flat.setExpression("KFactor", expr)
    elif abs(flat.KFactor - body_k(body)) > 1e-9:
        flat.KFactor = body_k(body)  # pieza convertida: el K va en SWUI_Sheet del Cuerpo
    if flat.KFactorStandard != "ansi":
        flat.KFactorStandard = "ansi"  # K de SW: posición de la fibra neutra (0,5 = mitad)
    want = bool(sketches and FreeCAD.GuiUp)
    if flat.GenerateSketch != want:
        flat.GenerateSketch = want
    if want and not flat.SeparateSketchLayers:
        flat.SeparateSketchLayers = True
    with _active(doc):
        flat.recompute()
    return flat


class _active:
    """
    SheetMetal arma los croquis del desarrollo en el documento ACTIVO: desde un ensamblaje (DXF
    por lotes) caían en el ensamblaje y la pieza quedaba sin croquis ("SheetMetal no armó el
    croquis del desarrollo", visto con el mouse, 2026-10-29). Mientras tanto, activo el de la pieza.
    """

    def __init__(self, doc):
        self.doc = doc
        self.before = None

    def __enter__(self):
        self.before = FreeCAD.ActiveDocument
        if self.before is not self.doc:
            FreeCAD.setActiveDocument(self.doc.Name)
        return self

    def __exit__(self, *_exc):
        if self.before is not None and self.before is not self.doc:
            try:
                FreeCAD.setActiveDocument(self.before.Name)
                if FreeCAD.GuiUp:
                    import FreeCADGui

                    FreeCADGui.setActiveDocument(self.before.Name)
            except Exception:
                pass
        return False


def flat_sketches(flat):
    """(croquis de contorno/agujeros, croquis de plegado) del desarrollo."""
    doc = flat.Document
    cut, bends = [], []
    for name in getattr(flat, "UnfoldSketches", []) or []:
        sk = doc.getObject(name)
        if sk is None:
            continue
        if "_Sketch_Bend_Labels" in name:
            continue
        (bends if "_Sketch_Bends" in name else cut).append(sk)
    return cut, bends


def flat_entities(flat):
    """Entidades DXF del desarrollo, corridas para que arranque en 0,0."""
    cut, bends = flat_sketches(flat)
    if not cut:
        raise ValueError("SheetMetal no armó el croquis del desarrollo.")
    inv = cut[0].Placement.inverse().toMatrix()  # todo en el plano del croquis del contorno
    ents = []
    for sketches, layer in ((cut, OUTLINE_LAYER), (bends, BEND_LAYER)):
        for sk in sketches:
            ents += edges_to_entities(sk.Shape.transformed(inv).Edges, layer)
    ents = merge_lines(ents)
    x0, y0, _x1, _y1 = extent([e for e in ents if e[1] == OUTLINE_LAYER] or ents)
    return shift(ents, -x0, -y0)


def part_name(body):
    doc = body.Document
    name = doc.Label or doc.Name
    if len(sheet_bodies(doc)) > 1:
        name += "-" + body.Label
    return name


def material_name(body):
    try:
        from swui.fork import material

        info, _src = material.material_info(body)
        return (info or {}).get("name") or None
    except Exception:
        return None


def pending_cut(body):
    """El croquis de Desdoblar que todavía no se dobló (sin corte que lo use), o None."""
    for obj in getattr(body, "Group", []):
        if obj.TypeId == "Sketcher::SketchObject" and getattr(obj, CUT_MARK, False):
            if not any(kind(u) == "wrap" for u in obj.InList):
                return obj
    return None


def sheet_parts(doc):
    """
    Las chapas de un documento y de lo que tiene vinculado (piezas de un ensamblaje), una vez cada
    una aunque esté varias veces (por ahora un DXF por pieza, sin cantidad: pedido del usuario).
    """
    out, seen = [], set()

    def add(body):
        if body is None or not is_sheet_body(body):
            return
        key = (body.Document.Name, body.Name)
        if key not in seen:
            seen.add(key)
            out.append(body)

    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::Body":
            add(obj)
            continue
        try:
            linked = obj.getLinkedObject(True)
        except Exception:
            linked = None
        if linked is None or linked is obj:
            continue
        add(linked if linked.TypeId == "PartDesign::Body" else body_of(linked))
    return out


LAST_NOTCH_WARNINGS = []  # avisos de las muescas del último write_dxf (puntas que quedaron sin muesca)


def write_dxf(body, path, notches=None):
    """DXF del desarrollo. notches: muescas de plegado (None = la casilla de la pestaña Chapa)."""
    flat = ensure_flat(body, sketches=True)
    ents = flat_entities(flat)
    del LAST_NOTCH_WARNINGS[:]
    if notches_enabled() if notches is None else notches:
        ents, avisos = bend_notches(ents)
        LAST_NOTCH_WARNINGS.extend(avisos)
        for aviso in avisos:
            FreeCAD.Console.PrintWarning("[SWUI fork] Muescas de %s: %s\n" % (body.Label, aviso))
    text = dxf_text(ents)
    with open(path, "w", encoding="ascii", errors="replace", newline="\r\n") as fh:
        fh.write(text)
    return path
