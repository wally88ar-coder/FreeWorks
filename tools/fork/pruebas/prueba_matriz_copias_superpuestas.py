# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#142: una matriz con cientos de copias que se pisan entre sí congelaba FreeCAD (medido: 200 agujeros Ø6 en
círculo, 723 s), y el panel solo frenaba más de 1000. Tiene que pasar: con más de 50 instancias que se pisan, el
aviso en castellano ANTES de calcular (panel e IA, con la misma función); con copias separadas (chapa perforada:
Ø6 cada 10 mm) hasta 1000 siguen permitidas; más de 1000, siempre el aviso (#90). Se mide sin recalcular la
matriz (recalcularla es justamente lo que se cuelga)."""

import FreeCAD  # noqa: E402
import Part  # noqa: E402

V = FreeCAD.Vector


def _cerca(a, b, que, tol=1e-6):
    assert abs(a - b) < tol, "%s: %s, tendría que ser %s" % (que, a, b)


def _pieza(doc, largo, ancho, alto, x, y, r):
    body = doc.addObject("PartDesign::Body", "Cuerpo")
    caja = body.newObject("PartDesign::AdditiveBox", "Caja")
    caja.Length, caja.Width, caja.Height = largo, ancho, alto
    caja.Placement.Base = V(-largo / 2.0, -ancho / 2.0, 0)
    hueco = body.newObject("PartDesign::SubtractiveCylinder", "Agujero")
    hueco.Radius, hueco.Height = r, alto
    hueco.Placement.Base = V(x, y, 0)
    doc.recompute()
    return body, caja, hueco


def _eje(body, rol):
    return [f for f in body.Origin.OriginFeatures if f.Role == rol][0]


def prueba():
    from swui.fork import pattern_limits as pl
    doc = FreeCAD.newDocument("CopiasSuperpuestas")
    body, caja, hueco = _pieza(doc, 40, 30, 20, 10, 5, 3)
    # lo copiado, en coordenadas del Cuerpo (la forma del agujero va con su Placement)
    bb = pl.originals_shapes([hueco])[0].BoundBox
    for v, w, que in ((bb.XMin, 7, "XMin"), (bb.XMax, 13, "XMax"), (bb.YMin, 2, "YMin"), (bb.YMax, 8, "YMax")):
        _cerca(v, w, "caja del agujero " + que)
    # agujero hecho con croquis + Corte: su forma queda relativa al Placement del Corte
    sk = body.newObject("Sketcher::SketchObject", "Croquis")
    sk.AttachmentSupport = [(caja, "Face6")]
    sk.MapMode = "FlatFace"
    sk.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 2))  # el croquis arranca en la esquina de la caja
    doc.recompute()
    corte = body.newObject("PartDesign::Pocket", "Corte")
    corte.Profile = sk
    corte.Length = 5
    doc.recompute()
    real = hueco.Shape.cut(corte.Shape)  # lo que sacó el corte (la pieza de antes menos la de después)
    bc = pl.originals_shapes([corte])[0].BoundBox
    _cerca(bc.Center.x, real.BoundBox.Center.x, "centro del corte en X", 1e-3)
    _cerca(bc.Center.y, real.BoundBox.Center.y, "centro del corte en Y", 1e-3)
    # referencias: eje Z del origen y la arista circular del agujero (su eje)
    z = _eje(body, "Z_Axis")
    p, d = pl.ref_line((z, [""]))
    assert abs(abs(d.normalize().z) - 1) < 1e-6, "el eje Z da la dirección %s" % d
    tip = body.Tip
    borde = ["Edge%d" % (i + 1) for i, e in enumerate(tip.Shape.Edges)
             if type(e.Curve).__name__ == "Circle" and abs(e.Curve.Radius - 3) < 1e-6][0]
    p, d = pl.ref_line((tip, [borde]))
    _cerca(p.x, 10, "centro del borde del agujero X")
    _cerca(p.y, 5, "centro del borde del agujero Y")
    # matriz circular del agujero (a 11,2 mm del eje): 200 se pisan -> aviso; 8 y 50 -> sin aviso
    pp = body.newObject("PartDesign::PolarPattern", "Circular")
    pp.Originals = [hueco]
    pp.Axis = (z, [""])
    pp.Mode = "Extent"
    pp.Angle = 360
    for n, aviso in ((8, ""), (50, ""), (200, "se pisan"), (1001, "demasiadas")):
        pp.Occurrences = n
        if pp.Occurrences != n:
            continue  # FreeCAD 26.3 ya no deja pasar de su tope (1000 por omisión): lo trae nativo
        texto = pl.problem_for(pp)
        assert (aviso in texto) if aviso else not texto, (
            "circular de %d: el aviso es %r (#142)" % (n, texto))
    # sobre el borde del agujero como eje (el agujero queda sobre el eje): siempre se pisan
    pp.Axis = (tip, [borde])
    pp.Occurrences = 60
    assert "se pisan" in pl.problem_for(pp), "60 copias sobre su propio eje no dieron aviso"
    pp.Axis = (z, [""])
    # ángulo entre copias (sin 'Separación igual') con más de una vuelta: las copias caen unas sobre otras
    pp.Mode = "Spacing"
    pp.Offset = 30
    pp.Occurrences = 60
    assert "se pisan" in pl.problem_for(pp), "60 copias cada 30° (5 vueltas) no dieron aviso"
    pp.Mode = "Extent"
    pp.Angle = 360
    # (revisión del 30/11) las operaciones nuevas se crean primero y se recalcula con la matriz en 8 (sin
    # recalcular no tienen forma y no se mide nada; con cientos, recalcular es lo que se cuelga)
    lejos = body.newObject("PartDesign::SubtractiveCylinder", "Lejos")
    lejos.Radius, lejos.Height = 3, 20
    aleta = body.newObject("PartDesign::AdditiveBox", "Aleta")
    aleta.Length, aleta.Width, aleta.Height = 45, 1, 2
    aleta.Placement.Base = V(5, -0.5, 0)
    a1 = body.newObject("PartDesign::SubtractiveCylinder", "A1")
    a2 = body.newObject("PartDesign::SubtractiveCylinder", "A2")
    for a, x in ((a1, 0), (a2, 25)):
        a.Radius, a.Height = 1.5, 20
        a.Placement.Base = V(x, 40, 0)
    coliso = body.newObject("PartDesign::AdditiveBox", "Coliso")
    coliso.Length, coliso.Width, coliso.Height = 20, 2, 2
    coliso.Placement = FreeCAD.Placement(V(0, 60, 0), FreeCAD.Rotation(V(0, 0, 1), 45))
    recta30 = doc.addObject("Part::Line", "Recta30")
    recta30.X2, recta30.Y2 = 8.660254, 5
    recta = doc.addObject("Part::Line", "Recta45")
    recta.X1, recta.Y1, recta.X2, recta.Y2 = 0, 0, 10, 10
    pp.Occurrences = 8
    doc.recompute()
    for o in (lejos, aleta, a1, a2, coliso):
        assert not o.AddSubShape.isNull(), "%s quedó sin forma" % o.Name
    # más de 50 que NO se pisan: agujero Ø6 a 100 mm del eje, 60 copias (cada 10 mm)
    for x, y in ((100, 0), (70.7107, 70.7107)):  # también a 45°: la caja de un círculo girado no lo agranda
        lejos.Placement.Base = V(x, y, 0)
        pp.Originals = [lejos]
        pp.Occurrences = 60
        assert not pl.problem_for(pp), "60 agujeros a 100 mm del eje (%s, %s) dieron aviso: %s" % (
            x, y, pl.problem_for(pp))
    # aletas radiales de 1 mm desde R5 hasta R50, 120 copias: afuera no se pisan, adentro sí
    pp.Originals = [aleta]
    pp.Occurrences = 120
    assert "se pisan" in pl.problem_for(pp), "120 aletas que se pisan cerca del eje no dieron aviso"
    # dos agujeros Ø3 copiados juntos cada 10 mm en X, a 25 mm uno del otro: se intercalan sin pisarse
    lp = body.newObject("PartDesign::LinearPattern", "Dos")
    lp.Originals = [a1, a2]
    lp.Direction = (_eje(body, "X_Axis"), [""])
    lp.Mode = "Spacing"
    lp.Offset = 10
    lp.Occurrences = 60
    assert not pl.problem_for(lp), "dos agujeros intercalados dieron aviso: %s" % pl.problem_for(lp)
    # dirección a 45° (una recta suelta): Ø6 cada 8 no se pisan; cada 5 sí
    lp.Originals = [hueco]
    lp.Direction = (recta, ["Edge1"])
    lp.Offset = 8
    assert not pl.problem_for(lp), "Ø6 cada 8 mm a 45° dio aviso: %s" % pl.problem_for(lp)
    lp.Offset = 5
    assert "se pisan" in pl.problem_for(lp), "Ø6 cada 5 mm a 45° no dio aviso"
    # (segunda revisión) Ø6 cada 6 mm: se tocan justo (las que se tocan también tardan): aviso
    lp.Direction = (_eje(body, "X_Axis"), [""])
    lp.Offset = 6
    assert "se pisan" in pl.problem_for(lp), "Ø6 cada 6 mm (se tocan) no dio aviso"
    # colisos 20 x 2 girados 45°, cada 10 mm en X: a lo largo de X miden 15, pero no se pisan
    lp.Originals = [coliso]
    lp.Offset = 10
    assert not pl.problem_for(lp), "colisos en diagonal cada 10 dieron aviso: %s" % pl.problem_for(lp)
    lp.Offset = 2
    assert "se pisan" in pl.problem_for(lp), "colisos en diagonal cada 2 no dieron aviso"
    # dos agujeros Ø6 a 21 mm, cada 20: la copia del segundo cae sobre el primero
    a2.Placement.Base = V(21, 40, 0)
    a1.Radius = a2.Radius = 3
    pp.Occurrences = 8  # recalcular con cientos que se pisan es justo lo que se cuelga
    lp.Occurrences = 2
    doc.recompute()
    lp.Occurrences = 60
    lp.Originals = [a1, a2]
    lp.Offset = 20
    assert "se pisan" in pl.problem_for(lp), "dos agujeros cuyas copias se cruzan no dieron aviso"
    # (tercera revisión) no solo la copia vecina: a 41 mm, cada 20, la SEGUNDA copia cae sobre el otro
    a2.Placement.Base = V(41, 40, 0)
    assert "se pisan" in pl.problem_for(lp), "la segunda copia sobre el otro agujero no dio aviso"
    # dos direcciones a 30°, cada 10 en las dos: en diagonal quedan a 5,2 mm (Ø6 se pisan)
    lp.Originals = [hueco]
    lp.Direction = (_eje(body, "X_Axis"), [""])
    lp.Offset = 10
    lp.Occurrences = 8
    lp.Direction2 = (recta30, ["Edge1"])
    lp.Mode2 = "Spacing"
    lp.Offset2 = 10
    lp.Occurrences2 = 8
    assert "se pisan" in pl.problem_for(lp), "dos direcciones a 30° (en diagonal se pisan) no dieron aviso"
    lp.Direction2 = (_eje(body, "Y_Axis"), [""])
    assert not pl.problem_for(lp), "8 x 8 cada 10 en X e Y (no se pisan) dio aviso: %s" % pl.problem_for(lp)
    lp.Occurrences2 = 1
    # algo sin forma propia entre lo copiado no frena a lo demás (se mide lo que se puede)
    assert len(pl.originals_shapes([recta, hueco]) or []) == 1, "lo que no tiene forma propia no se saltea"
    # el Cuerpo corrido lejos del origen: todo se mide en sus coordenadas, igual que antes
    body.Placement.Base = V(500, 300, 0)
    pp.Originals = [hueco]
    for n, aviso in ((8, ""), (200, "se pisan")):
        pp.Occurrences = n
        texto = pl.problem_for(pp)
        assert (aviso in texto) if aviso else not texto, "Cuerpo corrido, circular de %d: %r" % (n, texto)
    FreeCAD.closeDocument(doc.Name)
    # chapa perforada: placa 1000 x 40 x 2, agujero Ø6 cada 10 mm en X
    doc = FreeCAD.newDocument("Perforada")
    body, caja, hueco = _pieza(doc, 1000, 40, 2, -495, 0, 3)
    lp = body.newObject("PartDesign::LinearPattern", "Lineal")
    lp.Originals = [hueco]
    lp.Direction = (_eje(body, "X_Axis"), [""])
    lp.Mode = "Spacing"
    lp.Offset = 10
    lp.Occurrences = 99
    assert not pl.problem_for(lp), "99 agujeros separados dieron aviso: %s (#142)" % pl.problem_for(lp)
    lp.Offset = 4
    assert "se pisan" in pl.problem_for(lp), "99 agujeros Ø6 cada 4 mm no dieron aviso (#142)"
    lp.Mode = "Extent"
    lp.Length = 98 * 10
    assert not pl.problem_for(lp), "longitud total 980 en 99 (cada 10) dio aviso"
    # en Y no se pisan aunque en X sí: la segunda dirección con muchas que se pisan también avisa
    lp.Mode = "Spacing"
    lp.Offset = 10
    lp.Direction2 = (_eje(body, "Y_Axis"), [""])
    lp.Mode2 = "Spacing"
    lp.Offset2 = 1
    lp.Occurrences2 = 2
    assert "se pisan" in pl.problem_for(lp), "dirección 2 que se pisa (cada 1 mm) no dio aviso"
    lp.Occurrences2 = 11
    assert "demasiadas" in pl.problem_for(lp), "99 x 11 = 1089 no dio el aviso de demasiadas (#90)"
    lp.Occurrences2 = 1
    lp.Occurrences = 1001
    if lp.Occurrences == 1001:  # FreeCAD 26.3 ya no deja pasar de su tope (1000 por omisión)
        assert "demasiadas" in pl.problem_for(lp), "1001 no dio el aviso de demasiadas (#90)"
    # Sólidos (la pieza entera): la caja de la pieza de antes
    lp.TransformMode = "Whole shape"
    lp.Occurrences = 60
    lp.Offset = 500
    assert "se pisan" in pl.problem_for(lp), "60 copias de una placa de 1000 cada 500 no dieron aviso (base %s, caja %s)" % (
        lp.BaseFeature, pl.originals_shapes([], lp.BaseFeature, True))
    FreeCAD.closeDocument(doc.Name)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
