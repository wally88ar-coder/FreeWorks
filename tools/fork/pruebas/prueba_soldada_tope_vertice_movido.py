# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Caso que encontró la prueba al azar de soldadas (7/12): marco en paralelogramo con caño
redondo 1" x 0,7 a tope; mover el vértice 0 hacia el centro y recalcular tiene que dar cada caño
igual que armar el marco de cero con el esqueleto nuevo y los mismos caños pasantes."""
TIPO = "rapida"
# OpenCASCADE: recortar un cilindro con otro del mismo radio es inestable (decenas de mm³)
CONOCIDO = "#168"
ESPERA = "no quedó como armado de cero"

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402

V = FreeCAD.Vector
PTS = [V(0.0, 0.0, 0.0), V(633.5, 0.0, 0.0), V(794.84, 759.04, 0.0), V(161.34, 759.04, 0.0)]
F = 0.9578796294159397
TIPO_PERFIL, MEDIDA = "Caño redondo", '1" (25,4 mm) x 0,7'


def _w():
    from swui.fork import weldments as w
    return w


def armar(pts):
    import Part
    w = _w()
    doc = FreeCAD.newDocument("Soldada")
    sk = doc.addObject("Sketcher::SketchObject", "Esqueleto")
    for i in range(len(pts)):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % len(pts)]))
    doc.recompute()
    cuerpos = w.create_members(doc, [(sk, "Edge%d" % (i + 1)) for i in range(len(pts))], TIPO_PERFIL, MEDIDA)
    w.apply_corners(cuerpos, "tope")
    doc.recompute()
    return doc, sk, cuerpos


def _cdm(forma):
    vol = sum(s.Volume for s in forma.Solids) or 1.0
    c = V()
    for s in forma.Solids:
        c = c + s.CenterOfMass * (s.Volume / vol)
    return c


def prueba():
    w = _w()
    doc, sk, cuerpos = armar(PTS)
    try:
        c = sum(PTS, V()) * (1.0 / len(PTS))
        nuevo = c + (PTS[0] - c) * F
        nuevo = V(round(nuevo.x, 2), round(nuevo.y, 2), 0)
        g = sk.Geometry
        g[0].StartPoint = nuevo
        g[-1].EndPoint = nuevo
        sk.Geometry = g
        for o in doc.Objects:
            o.touch()
        doc.recompute()
        pts2 = list(PTS)
        pts2[0] = nuevo
        doc2, _sk2, cuerpos2 = armar(pts2)
        try:
            idx = {b.Name: k for k, b in enumerate(cuerpos)}
            for c2 in w.find_corners(cuerpos2):
                k2 = [cuerpos2.index(c2["a"]), cuerpos2.index(c2["b"])]
                c1 = [x for x in w.find_corners(cuerpos)
                      if sorted([idx[x["a"].Name], idx[x["b"].Name]]) == sorted(k2)]
                estado = w.corner_state(c1[0]) if c1 else None
                traza("  esquina %s: editado %s / cero %s" % (
                    k2, estado and estado[1] and estado[1].Label, w.corner_state(c2)[1].Label))
                if estado and estado[1] is not None:
                    w.apply_corner(c2, "tope", cuerpos2[idx[estado[1].Name]])
            doc2.recompute()
            malos = []
            for a, b in zip(cuerpos, cuerpos2):
                va, vb = a.Shape.Volume, b.Shape.Volume
                d = (_cdm(a.Shape) - _cdm(b.Shape)).Length
                traza("  %s: %.2f vs %.2f mm³, centro %.3f mm" % (a.Label, va, vb, d))
                if abs(va - vb) > max(0.5, 1e-5 * vb) or d >= 0.01:
                    malos.append("%s (%.1f vs %.1f mm³, centro %.2f mm)" % (a.Label, va, vb, d))
            assert not malos, "no quedó como armado de cero: " + "; ".join(malos)
        finally:
            FreeCAD.closeDocument(doc2.Name)
    finally:
        FreeCAD.closeDocument(doc.Name)
    return 1


from _base import ejecutar  # noqa: E402
ejecutar(globals())
