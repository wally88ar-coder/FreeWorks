# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#163: con ventana, la chapa de 3 pliegues que encontró prueba_ventana_azar_chapa (06/12, K 0,25) daba el
desarrollo vacío: SheetMetal 0.8.27 busca la cara de arriba del desarrollo con tolerancia 1e-12 rad y por ruido
numérico queda a ~2e-8. Se prueba, con el desarrollo de esa misma chapa:
- que la búsqueda del addon sola sigue fallando (si un día no falla, avisa: patch_top_face sobra);
- que con el arreglo de FreeWorks encuentra la cara de arriba y el contorno tiene el área del desarrollo;
- que con una normal de verdad distinta (0,01 rad) sigue sin encontrar nada (no elige una cara equivocada);
- que el chequeo "chapa_sheetmetal" da bien con el arreglo puesto."""

import FreeCAD  # noqa: E402
import Part  # noqa: E402

from _base import traza  # noqa: E402

V = FreeCAD.Vector
PTS = [V(0, 0, 0), V(22, 0, 0), V(13.593, 29.318, 0), V(-87.821, 39.262, 0), V(-168.226, -36.243, 0)]
ESPESOR, K = 1.5, 0.25
AREA = 5292.455  # la del desarrollo (prueba_ventana_azar_chapa: volumen/espesor − pliegues según SW)


def prueba():
    import SheetMetalBaseCmd
    import SheetMetalNewUnfolder

    from swui.fork import compat_check
    from swui.fork import fc_internals as fci
    from swui.fork import sheet_metal as sm

    doc = FreeCAD.newDocument("CaraArriba")
    try:
        body = doc.addObject("PartDesign::Body", "Cuerpo")
        sk = body.newObject("Sketcher::SketchObject", "Perfil")
        sk.AttachmentSupport = [([f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0], "")]
        sk.MapMode = "FlatFace"
        for a, b in zip(PTS, PTS[1:]):
            sk.addGeometry(Part.LineSegment(a, b))
        doc.recompute()
        base = doc.addObject("PartDesign::FeaturePython", "BaseBend")
        SheetMetalBaseCmd.SMBaseBend(base, sk)
        body.addObject(base)
        base.Thickness = ESPESOR
        base.Radius = ESPESOR
        base.Length = 20.0
        base.BendSide = "Outside"
        body.Tip = base
        doc.recompute()
        sm.ensure_k(base)
        setattr(base, sm.K_PROP, K)
        flat = sm.ensure_flat(body, sketches=False)  # sin croquis: el desarrollo sale (sin ventana funciona)
        doc.recompute()
        desarrollo = flat.Shape
        assert desarrollo.Faces, "el desarrollo sin croquis salió vacío"
        normal = body.Shape.getElement(flat.baseObject[1][0]).normalAt(0, 0)  # como SheetMetal: root_normal

        assert sm.patch_sketch_names(), "no se pudieron poner los arreglos de SheetMetal"
        tools = SheetMetalNewUnfolder.SketchExtraction
        arreglada = tools.extract_manually
        original = getattr(arreglada, "_swui_original", None)
        assert getattr(arreglada, "_swui", False) and original is not None, "patch_top_face no quedó puesto"

        try:
            original(desarrollo, normal)
            traza("  AVISO: SheetMetal ya encuentra solo la cara de arriba en este caso (patch_top_face sobra)")
        except IndexError:
            traza("  SheetMetal solo: no encuentra la cara de arriba (#163), como se esperaba")

        perfil, interiores, agujeros = arreglada(desarrollo, normal)
        area = Part.Face(perfil).Area
        assert abs(area - AREA) < 0.05, "contorno de %.3f mm², el desarrollo es de %.3f" % (area, AREA)
        assert not interiores and not agujeros, "aparecieron contornos interiores: %d, %d" % (
            len(interiores), len(agujeros))

        torcida = FreeCAD.Rotation(V(1, 0, 0), 0.01 * 180 / 3.141592653589793).multVec(normal)
        try:
            arreglada(desarrollo, torcida)
            raise AssertionError("con una normal a 0,01 rad eligió una cara igual")
        except IndexError:
            pass

        # sin ventana faltan las partes de pantalla de SheetMetal (ViewProvider): mirar solo lo de este arreglo
        compat_check.reset("chapa_sheetmetal")
        r = fci.check_sheetmetal()
        detalle = r[2] if isinstance(r, tuple) else ""
        assert r is True or "extract_manually" not in detalle, "chequeo chapa_sheetmetal: %r" % (r,)
        assert fci.positional_params(original) == fci.SM_EXTRACT_PARAMS, "extract_manually cambió de forma"
        assert "SketchExtraction.extract_manually" in fci.SHEETMETAL_API["SheetMetalNewUnfolder"]
        traza("  cara de arriba encontrada: contorno %.3f mm²; con normal torcida, sigue sin elegir" % area)
    finally:
        FreeCAD.closeDocument(doc.Name)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
