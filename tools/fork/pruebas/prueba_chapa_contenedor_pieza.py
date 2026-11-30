# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#139: en una pieza de varios Cuerpos de chapa metida en el contenedor 'Pieza' (como queda al insertarla en
un ensamblaje), FreeCAD guarda el vínculo del desarrollo como (Pieza, 'Cuerpo.FaceN'). Tiene que pasar: cada
desarrollo se reconoce como el de su Cuerpo (Aplanar / DXF otra vez no crea otro); al agregar una brida o cambiar
el espesor la cara fija sigue al día (nunca '?FaceN', y el desarrollo sale); y uno que quedó apuntando a una cara
vieja o perdida ("?FaceN", como el Gabinete del buzón, visto al abrirlo) se arregla solo al recalcular; y el
desarrollo de antes de un corte (Editar croquis sobre el desarrollo) no se pisa."""

import FreeCAD  # noqa: E402
import Part  # noqa: E402

V = FreeCAD.Vector


def _placa(doc, sm, nombre, z):
    import SheetMetalBaseCmd
    body = doc.addObject("PartDesign::Body", nombre)
    sk = body.newObject("Sketcher::SketchObject", "Croquis" + nombre)
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk.MapMode = "FlatFace"
    sk.AttachmentOffset = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
    pts = [V(0, 0, 0), V(100, 0, 0), V(100, 40, 0), V(0, 40, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    doc.recompute()
    base = doc.addObject("PartDesign::FeaturePython", "BaseBend" + nombre)
    SheetMetalBaseCmd.SMBaseBend(base, sk)
    body.addObject(base)
    sm.ensure_k(base)
    base.Thickness = 2
    base.setExpression("Radius", "Thickness")
    doc.recompute()
    return body, base


def _desarrollos(doc, sm):
    return [o for o in doc.Objects if sm.kind(o) == "flat"]


def _cara(flat):
    """La cara a la que apunta el desarrollo, sin el camino del contenedor ('Cuerpo1.Face3' -> 'Face3')."""
    return [str(s).split(".")[-1] for s in flat.baseObject[1]]


def _al_dia(sm, flat, body, donde):
    caras = [str(s) for s in flat.baseObject[1]]
    assert not [c for c in caras if "?" in c], "%s: el desarrollo perdió la cara: %s (#139)" % (donde, caras)
    assert _cara(flat) == [sm.fixed_face(body)], "%s: apunta a %s, la cara fija es %s (#139)" % (
        donde, caras, sm.fixed_face(body))
    assert flat.isValid(), "%s: el desarrollo da error (%s) (#139)" % (donde, flat.State)


def prueba():
    import SheetMetalCmd
    from swui.fork import config_sheet as cs
    from swui.fork import part_container as pc
    from swui.fork import sheet_metal as sm
    assert sm.patch_unfold_document(), "no se pudo enganchar el desarrollo de SheetMetal"
    doc = FreeCAD.newDocument("ChapaContenedor")
    b1, base1 = _placa(doc, sm, "Cuerpo1", 0)
    b2, _base2 = _placa(doc, sm, "Cuerpo2", 50)
    part = pc.wrap(doc, save=False, transaction=False)
    assert b1.getParentGeoFeatureGroup() is part, "la placa tendría que estar en el contenedor"
    f1 = sm.ensure_flat(b1, sketches=False)
    f2 = sm.ensure_flat(b2, sketches=False)
    doc.recompute()
    # 1) se reconoce cada desarrollo y Aplanar / DXF otra vez no crea otro
    assert sm.flat_body(f1) is b1, "el desarrollo de Cuerpo1 no se reconoce (vínculo %s) (#139)" % (f1.baseObject,)
    assert sm.flat_of(b1) is f1 and sm.flat_of(b2) is f2, "flat_of no encuentra los desarrollos (#139)"
    again = sm.ensure_flat(b1, sketches=False)
    assert again is f1, "Aplanar otra vez creó otro desarrollo (%s) (#139)" % again.Label
    assert len(_desarrollos(doc, sm)) == 2, "hay %d desarrollos, tendría que haber 2 (#139)" % len(
        _desarrollos(doc, sm))
    _al_dia(sm, f1, b1, "1) recién hecho")
    # 2) una brida nueva rehace las caras: el desarrollo sigue a la pieza
    tip = b1.Tip
    arista = ["Edge%d" % (i + 1) for i, e in enumerate(tip.Shape.Edges)
              if e.Curve.__class__.__name__ == "Line" and e.Length > 50][0]
    w = doc.addObject("PartDesign::FeaturePython", "Bend")
    SheetMetalCmd.SMBendWall(w, tip, [arista])
    b1.addObject(w)
    w.setExpression("radius", "%s.Radius" % base1.Name)
    w.length = 20
    doc.recompute()
    assert w.isValid(), "la brida de prueba no salió"
    _al_dia(sm, f1, b1, "2) con una brida")
    base1.Thickness = 3
    doc.recompute()
    _al_dia(sm, f1, b1, "2) espesor 3")
    # el vínculo pasa por el contenedor y dice SU Cuerpo (no el otro)
    assert f1.baseObject[0] is part and str(f1.baseObject[1][0]).startswith(b1.Name + "."), (
        "el desarrollo de Cuerpo1 apunta a %s (#139)" % (f1.baseObject,))
    assert str(f2.baseObject[1][0]).startswith(b2.Name + "."), "el de Cuerpo2 apunta a %s" % (f2.baseObject,)
    # 3) un desarrollo que quedó apuntando a una cara vieja (otra cara de la pieza) se arregla al recalcular
    vieja = next("Face%d" % (i + 1) for i in range(len(b1.Shape.Faces)) if "Face%d" % (i + 1) != sm.fixed_face(b1))
    f1.baseObject = (part, ["%s.%s" % (b1.Name, vieja)])
    cs.refresh_flats(doc)
    _al_dia(sm, f1, b1, "3) cara vieja, después de poner al día")
    assert len(_desarrollos(doc, sm)) == 2, "poner al día creó otro desarrollo (#139)"
    # 4) y una cara perdida ("?FaceN", como quedó guardado el Gabinete): el recálculo la vuelve a buscar
    f1.baseObject = (part, ["%s.?Face99" % b1.Name])
    f1.touch()
    doc.recompute()
    _al_dia(sm, f1, b1, "4) cara perdida, después de recalcular")
    # 5) el desarrollo de antes de un corte (Editar croquis sobre el desarrollo: camino Cuerpo.Operación.Cara)
    # no se toma por el de la pieza entera ni se pisa al recalcular (revisión del 30/11)
    antes = (part, ["%s.%s.%s" % (b1.Name, base1.Name, sm.fixed_face(b1))])
    f1.baseObject = antes
    assert not sm.points_to_body(f1, b1), "el desarrollo de antes del corte se tomó por el de la pieza entera"
    sm._refresh_face(f1)
    assert f1.baseObject == antes, "el desarrollo de antes del corte se pisó: %s" % (f1.baseObject,)
    cs.refresh_flats(doc)
    assert f1.baseObject == antes, "poner al día pisó el desarrollo de antes del corte: %s" % (f1.baseObject,)
    FreeCAD.closeDocument(doc.Name)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
