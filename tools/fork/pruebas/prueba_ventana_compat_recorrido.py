# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Recorrido de los chequeos de compatibilidad (fase 6, paso 3) en FreeCAD 1.1.4 de verdad: cada chequeo que
se agrega en el paso 3 se dispara acá haciendo lo que hace el usuario, y tiene que dar "funciona"; con la pieza de
FreeCAD que usa cambiada (lo que pasaría en otra versión) tiene que dar "no funciona", avisar una vez y dejar lo de
FreeCAD, sin errores en el Informe.
1) textos de los paneles (#154): editar un Extruir, una Revolución y una Hélice: el panel de FreeCAD y todos los
   campos cuyos textos cambia FreeWorks están (en 26.3 la Revolución cambió: tiene que fallar); con la raíz del
   Extruir cambiada, el chequeo falla, avisa una vez y lo dice el informe. Al editar la Revolución (con un sólido antes) la
   sección de multicuerpo (Fusionar resultado / Alcance) va dentro del panel de Tareas y panel_tareas da "funciona";
   la IA encuentra el panel abierto y sus botones Aceptar y Cancelar.
2) sin el panel de Tareas que se conoce (#157, simulado): sin sección de multicuerpo y sin errores.
3) ensamblaje por dentro (UtilsAssembly, JointObject...): funciona y el arreglo de Joint.execute queda puesto; con una
   función que falta, no funciona, avisa una vez y se apagan Relación de posición, Fijar/Flotar, matrices y geometría de
   referencia de FreeWorks (quedan las uniones de FreeCAD); al volver, funciona otra vez.
4) croquis y operaciones sin cambiar de banco (enganche de sketch_edit): funciona al arrancar y al editar el banco sigue
   siendo FreeWorks; simulado que FreeCAD pasa a Part Design: no funciona y avisa una vez.
5) chapa (addon SheetMetal por dentro): funciona y el arreglo del desarrollo queda puesto; con una clase que falta, no
   funciona, avisa una vez y los botones de chapa de FreeWorks dicen que usen los de SheetMetal.
6) nada de errores en el Informe; el documento queda sin recalcular pendiente."""
TIPO = "completa"
import FreeCAD  # noqa: E402

V = FreeCAD.Vector


def _visibles(nombre):
    from swui.compat import QtWidgets
    return [w for w in QtWidgets.QApplication.allWidgets() if w.objectName() == nombre and w.isVisible()]


def _dentro_de(w, contenedor):
    while w is not None and contenedor is not None:
        if w is contenedor:
            return True
        w = w.parentWidget()
    return False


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
    from swui.fork import fc_internals as fci
    from swui.fork import multibody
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
        # 1) cada panel: el chequeo da "funciona" (se vuelve a empezar para cada uno)
        for obj in (pad, rev, helice):
            cc.reset(nt.CHECK)
            nt._seen.update(obj=None)
            _editar(obj)
            yield from _esperar(cc, nt.CHECK)
            yield 1000  # la sección de multicuerpo se agrega a los 300 ms de abrir: no cerrar antes (como el usuario)
            estado = cc.entry(nt.CHECK)
            seccion = [w for w in _visibles(multibody.SECTION_NAME) if _dentro_de(w, fci.task_panel())]
            # la IA (puente MCP) aprieta Aceptar/Cancelar del panel abierto buscándolo con fc_internals
            from swui.fork.ia.herramientas import paneles as ia_paneles
            ia_ok = (ia_paneles._taskview() is fci.task_view(), ia_paneles._button() is not None,
                     ia_paneles._button(reject=True) is not None)
            _cerrar()
            yield 400
            assert estado["state"] == cc.OK, "%s: %s (%s) %s" % (obj.TypeId, estado["state"], estado["reason"],
                                                                 estado["detail"])
            if obj is rev:  # con un sólido antes: la sección de multicuerpo va dentro del panel de Tareas
                assert seccion, "sin la sección Fusionar resultado / Alcance dentro del panel"
            assert all(ia_ok), "la IA no encuentra el panel o sus botones: %s" % (ia_ok,)
        assert cc.state("panel_tareas") == cc.OK, "panel_tareas: %s" % cc.entry("panel_tareas")
        assert not avisos, "avisos en 1.1.4: %s" % avisos

        # 2) sin el panel de Tareas que se conoce (#157 en 26.3): ni sección de multicuerpo ni error
        cc.entry("panel_tareas")["state"] = cc.FAIL
        try:
            _editar(rev)
            yield 1500
            assert not _visibles(multibody.SECTION_NAME), "con panel_tareas en falla salió la sección igual"
            _cerrar()
            yield 400
        finally:
            cc.entry("panel_tareas")["state"] = cc.OK

        # 3) ensamblaje por dentro: funciona (y el reemplazo de Joint.execute quedó puesto); con una función que falta
        # se apagan las herramientas de ensamblaje de FreeWorks (quedan las uniones de FreeCAD)
        import JointObject
        from swui.fork import mates_sw
        ens = "ensamblaje_interno"
        assert cc.state(ens) == cc.OK, "%s: %s" % (ens, cc.entry(ens))
        assert getattr(JointObject.Joint.execute, "_swui_fork", False), "no quedó el arreglo de Joint.execute"
        assert mates_sw.tools_on()
        api = dict(fci.ASSEMBLY_API)
        fci.ASSEMBLY_API["UtilsAssembly"] = api["UtilsAssembly"] + ("funcionQueNoEsta",)
        try:
            cc.reset(ens)
            cc.run(ens)
            assert cc.state(ens) == cc.FAIL, "no detectó la función que falta: %s" % cc.entry(ens)
            assert "funcionQueNoEsta" in cc.entry(ens)["detail"], cc.entry(ens)
            assert not mates_sw.tools_on() and not mates_sw._MateCommand().IsActive(), "siguió prendido"
            assert avisos.count(ens) == 1, "avisos: %s" % avisos
            # revisión del paso 3: también se apagan reparar referencias y las herramientas de la IA
            from swui.fork import mate_refs
            from swui.fork.ia.herramientas import ensamblaje as ia_ens
            assert not mate_refs._on(), "reparar referencias siguió prendido"
            for res in (ia_ens.relacion("coincidente", "a", "b"), ia_ens.fijar("a"),
                        ia_ens.matriz_componentes("lineal", ["a"], "b", 2, 10),
                        ia_ens.simetria_componentes(["a"], "b")):
                assert not res.success and "apagado" in res.output, "una herramienta de la IA siguió: %s" % res.output
        finally:
            fci.ASSEMBLY_API.clear()
            fci.ASSEMBLY_API.update(api)
            cc.reset(ens)
            cc.run(ens)
            cc._params().RemString("Avisado_" + ens)
        assert cc.state(ens) == cc.OK, "no volvió: %s" % cc.entry(ens)

        # 4) croquis y operaciones sin cambiar de banco (enganche de sketch_edit, del original): al arrancar funciona y,
        # con lo editado en 1), se miró el banco y siguió siendo FreeWorks; simulado: FreeCAD pasa a Part Design
        from swui.fork import compat_original as co
        bk = co.WORKBENCH_CHECK
        assert cc.state(bk) == cc.OK, "%s: %s" % (bk, cc.entry(bk))
        assert co._state["observer"] is None, "no miró el banco al editar (o no siguió en FreeWorks)"
        _editar(pad)
        yield 600
        banco = co._workbench
        co._workbench = lambda: "PartDesignWorkbench"
        try:
            co._look(doc.Name, pad.Name)
            assert cc.state(bk) == cc.FAIL, "no detectó el cambio de banco: %s" % cc.entry(bk)
            assert avisos.count(bk) == 1, "avisos: %s" % avisos
        finally:
            co._workbench = banco
            _cerrar()
            yield 400
            cc.reset(bk)
            cc.run(bk)
            cc._params().RemString("Avisado_" + bk)
        assert cc.state(bk) == cc.OK, "no volvió: %s" % cc.entry(bk)

        # 5) chapa (addon SheetMetal por dentro): funciona y los dos arreglos de sheet_metal quedaron puestos; con una
        # clase que falta, la chapa de FreeWorks se apaga (cada botón lo dice) y quedan los comandos de SheetMetal
        import SheetMetalUnfoldCmd
        from swui.fork import sheet_metal as sm
        from swui.fork import sheet_panels as sp
        ch = "chapa_sheetmetal"
        assert cc.state(ch) == cc.OK, "%s: %s" % (ch, cc.entry(ch))
        assert getattr(SheetMetalUnfoldCmd.SMUnfold.execute, "_swui", False), "no quedó el arreglo del desarrollo"
        api = dict(fci.SHEETMETAL_API)
        fci.SHEETMETAL_API["SheetMetalCmd"] = api["SheetMetalCmd"] + ("SMClaseQueNoEsta",)
        textos = []
        info = sp._info
        sp._info = textos.append
        try:
            cc.reset(ch)
            assert not sm.usable() and cc.state(ch) == cc.FAIL, "no detectó la clase que falta: %s" % cc.entry(ch)
            assert "SMClaseQueNoEsta" in cc.entry(ch)["detail"], cc.entry(ch)
            assert sp._ready_to_start() is False and textos == [sm.OFF_TEXT], "el botón no avisó: %s" % textos
            assert avisos.count(ch) == 1, "avisos: %s" % avisos
            # revisión del paso 3: el DXF por lotes y el de la IA también quedan apagados
            assert sp.export_all(doc) == [] and textos[-1] == sm.OFF_TEXT, "el DXF por lotes siguió: %s" % textos
            from swui.fork.ia.herramientas import chapa as ia_chapa
            res = ia_chapa.dxf()
            assert not res.success and res.output == sm.OFF_TEXT, "el DXF de la IA siguió: %s" % res.output
        finally:
            sp._info = info
            fci.SHEETMETAL_API.clear()
            fci.SHEETMETAL_API.update(api)
            cc.reset(ch)
            cc.run(ch)
            cc._params().RemString("Avisado_" + ch)
        assert cc.state(ch) == cc.OK, "no volvió: %s" % cc.entry(ch)

        # con la raíz del Extruir cambiada: no funciona, avisa una vez, lo dice el informe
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
