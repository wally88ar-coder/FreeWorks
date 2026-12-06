# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Recorrido de los chequeos de compatibilidad (fase 6, paso 3) en FreeCAD 1.1.4 de verdad: cada chequeo que
se agrega en el paso 3 se dispara acá haciendo lo que hace el usuario, y tiene que dar "anda"; con la pieza de
FreeCAD que usa cambiada (lo que pasaría en otra versión) tiene que dar "no anda", avisar una vez y dejar lo de
FreeCAD, sin errores en el Informe.
1) textos de los paneles (#154): editar un Extruir, una Revolución y una Hélice: el panel de FreeCAD y todos los
   campos cuyos textos cambia FreeWorks están (en 26.3 la Revolución cambió: tiene que fallar); con la raíz del Extruir cambiada, el chequeo falla, avisa una vez y lo dice el informe.
2) nada de errores en el Informe; el documento queda sin recalcular pendiente."""
TIPO = "completa"
import FreeCAD  # noqa: E402

V = FreeCAD.Vector


def _editar(obj):
    import FreeCADGui
    FreeCADGui.getDocument(obj.Document.Name).setEdit(obj.Name)


def _cerrar():
    import FreeCADGui
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    gdoc = FreeCADGui.ActiveDocument
    if gdoc is not None and gdoc.getInEdit() is not None:
        gdoc.resetEdit()


def _esperar(cc, clave, segundos=8):
    for _i in range(int(segundos * 4)):
        if cc.state(clave) is not None:
            return
        yield 250


def prueba():
    import FreeCADGui
    import Part
    import Sketcher
    from menu_comun import pieza
    from reglas_paneles import informe_largo, mensajes_nuevos
    from swui.fork import compat_check as cc
    from swui.fork import native_terms as nt

    for _i in range(80):
        if cc.startup_ms() is not None:
            break
        yield 250
    desde = informe_largo()
    avisos = []
    cc.notice_hook = lambda texto, clave, informe: avisos.append(clave)
    doc, body, sk0, pad = pieza()
    # revolución: rectángulo apartado del eje vertical del croquis
    sk = body.newObject("Sketcher::SketchObject", "CroquisRev")
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[4], "")]
    sk.MapMode = "FlatFace"
    pts = [V(70, 0, 0), V(90, 0, 0), V(90, 30, 0), V(70, 30, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    rev = body.newObject("PartDesign::Revolution", "Revolucion")
    rev.Profile = sk
    rev.ReferenceAxis = (sk, ["V_Axis"])
    rev.Angle = 90
    # hélice: en otro cuerpo, con su propio croquis (que no choque con lo anterior)
    body2 = doc.addObject("PartDesign::Body", "Body2")
    sk2 = body2.newObject("Sketcher::SketchObject", "CroquisHelice")
    sk2.AttachmentSupport = [(body2.Origin.OriginFeatures[4], "")]
    sk2.MapMode = "FlatFace"
    sk2.addGeometry(Part.Circle(V(150, 5, 0), V(0, 0, 1), 3))
    helice = body2.newObject("PartDesign::AdditiveHelix", "Helice")
    helice.Profile = sk2
    helice.ReferenceAxis = (sk2, ["V_Axis"])
    helice.Pitch = 10
    helice.Height = 30
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    yield 600
    try:
        # 1) cada panel: el chequeo da "anda" (se vuelve a empezar para cada uno)
        for obj in (pad, rev, helice):
            cc.reset(nt.CHECK)
            nt._seen.update(obj=None)
            _editar(obj)
            yield from _esperar(cc, nt.CHECK)
            estado = cc.entry(nt.CHECK)
            _cerrar()
            yield 400
            assert estado["state"] == cc.OK, "%s: %s (%s) %s %s" % (obj.TypeId, estado["state"], estado["reason"],
                                                                    estado["detail"], nt._seen)
        assert not avisos, "avisos en 1.1.4: %s" % avisos

        # con la raíz del Extruir cambiada: no anda, avisa una vez, lo dice el informe
        original = nt.EXPECT["PartDesign::Pad"]
        nt.EXPECT["PartDesign::Pad"] = "PartDesignGui::TaskNoExiste"
        try:
            cc.reset(nt.CHECK)
            nt._seen.update(obj=None)
            _editar(pad)
            yield from _esperar(cc, nt.CHECK)
            assert cc.state(nt.CHECK) == cc.FAIL, "no detectó el panel cambiado: %s" % cc.entry(nt.CHECK)
            assert "TaskNoExiste" in cc.entry(nt.CHECK)["reason"], cc.entry(nt.CHECK)
            _cerrar()
            yield 400
            _editar(pad)
            yield 1500
            _cerrar()
            yield 400
            assert avisos.count(nt.CHECK) == 1, "avisos: %s" % avisos
            txt = cc.report_text()
            assert nt.CHECK in txt and "#154" in txt, "falta en el informe"
        finally:
            nt.EXPECT["PartDesign::Pad"] = original
    finally:
        _cerrar()
        cc.reset(nt.CHECK)
        cc.notice_hook = None
        cc._params().RemString("Avisado_" + nt.CHECK)
    yield 300
    malas = mensajes_nuevos(desde)
    assert not malas, "errores en el Informe: %s" % malas[:8]
    doc.recompute()
    assert not doc.isTouched(), "quedó el documento para recalcular"


from _base import ejecutar  # noqa: E402
ejecutar(globals())
