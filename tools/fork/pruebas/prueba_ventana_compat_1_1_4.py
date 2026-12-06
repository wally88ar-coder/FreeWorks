# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Chequeo de compatibilidad en FreeCAD 1.1.4 de verdad (fase 6, paso 2):
1) al arrancar: sin aviso de versión (1.1.4 está probada), los chequeos de arranque (árbol, panel de Tareas, caja de
   medida) dan
   "funciona" y entre instalar el marco y correrlos tardan menos de 1 s; ningún aviso en pantalla;
2) con el primer documento abierto, el chequeo de la vista 3D da "funciona" (antes no decide); primer uso: con un
   croquis abierto, el panel de relaciones sale DENTRO de Tareas (sin el panel suelto
   "Beziehungen"), Mover entidades abre su panel dentro de Tareas, la esquina muestra Salir/Cancelar croquis y
   el clic derecho del árbol sobre una operación es el estilo SW: los tres chequeos dan "funciona" (el del ancla
   decide recién después de ver la vista 3D y el árbol);
3) fallas simuladas (lo que pasa en 26.3): sin TaskPanel (#157) no hay panel de relaciones ni suelto, Mover
   entidades usa la herramienta de FreeCAD; con Aceptar en el panel del croquis (#152) la esquina se apaga; sin el
   ancla del menú del árbol (#151) o de la vista 3D el clic derecho queda el de FreeCAD. Cada una avisa UNA vez y queda en el informe;
4) los comandos de FreeCAD que nombra FreeWorks existen en este FreeCAD; nada de errores en el Informe; el
   documento no queda modificado por los chequeos."""
TIPO = "completa"
import FreeCAD  # noqa: E402
from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402

V = FreeCAD.Vector


def _visibles(nombre):
    from swui.compat import QtWidgets
    return [w for w in QtWidgets.QApplication.allWidgets() if w.objectName() == nombre and w.isVisible()]


def _dentro_de(w, contenedor):
    while w is not None:
        if w is contenedor:
            return True
        w = w.parentWidget()
    return False


def _elegir_linea(doc, sk):
    import FreeCADGui
    FreeCADGui.Selection.clearSelection()
    bombear(200)
    FreeCADGui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
    bombear(900)


def prueba():
    import FreeCADGui
    import vigia_comun as vg
    from esquina_comun import claves
    from menu_comun import abrir_menu, derecho_arbol, derecho_vista, pieza
    from reglas_paneles import informe_largo, mensajes_nuevos
    from swui import sketch_relations as rel
    from swui.fork import compat_check as cc
    from swui.fork import context_menus as cm
    from swui.fork import fc_internals as fci
    from swui.fork import sketch_entities as se

    desde = informe_largo()
    avisos = []
    cc.notice_hook = lambda texto, clave, informe: avisos.append(clave)

    # 1) arranque
    for _i in range(60):
        if cc.startup_ms() is not None:
            break
        yield 250
    assert cc.startup_ms() is not None, "los chequeos de arranque no corrieron"
    # todo lo del chequeo al arrancar: el marco, los de arranque y los que corren al instalar (ensamblaje)
    demora = (cc._state["install_ms"] or 0) + cc.startup_ms() + sum(
        e["ms"] or 0 for e in cc.registered().values() if e["when"] == "arranque")
    traza("  instalar el marco %.1f ms + chequeos de arranque %.1f ms" % (cc._state["install_ms"] or 0,
                                                                          cc.startup_ms()))
    assert demora < 1000, "el chequeo agrega %.0f ms al arranque" % demora
    assert cc.freecad_version() == "1.1.4" and cc.version_tested(), "versión %r" % cc.freecad_version()
    assert not cc.version_warning_due(), "en 1.1.4 pide el aviso de versión"
    for clave in ("arbol", "panel_tareas_vista", "caja_medida", "ensamblaje_interno", "chapa_sheetmetal",
                  "banco_al_editar"):
        assert cc.state(clave) == cc.OK, "%s: %s (%s)" % (clave, cc.state(clave), cc.entry(clave))
    assert not _visibles("SWUI_CompatNotice"), "salió un aviso al arrancar en 1.1.4"
    assert cc.state("vista3d") is None, "vista3d decidió sin documento: %s" % cc.entry("vista3d")
    for clave in ("panel_tareas", "esquina_croquis", "ancla_menu", "vista3d"):
        assert cc.entry(clave) is not None, "no se registró el chequeo %s" % clave

    # comandos nativos que nombra FreeWorks: están en este FreeCAD
    hay = set(FreeCADGui.listCommands())
    faltan = sorted(c for c in vg.comandos_nombrados() if c not in hay and c not in vg.PROPOSITO)
    assert not faltan, "comandos que FreeWorks nombra y este FreeCAD no tiene: %s" % faltan

    # 2) primer uso
    doc, body, _sk0, pad = pieza()
    FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    yield 600
    for _i in range(20):  # el chequeo de la vista 3D corre un rato después de abrir el documento
        if cc.state("vista3d") is not None:
            break
        yield 250
    assert cc.state("vista3d") == cc.OK, "vista3d: %s" % cc.entry("vista3d")
    sk = body.newObject("Sketcher::SketchObject", "CroquisPrueba")
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk.MapMode = "FlatFace"
    import Part
    sk.addGeometry(Part.LineSegment(V(10, 10, 0), V(40, 10, 0)))
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    gdoc.setEdit(sk.Name)
    yield 2000
    _elegir_linea(doc, sk)
    yield 600
    host = fci.task_panel()
    assert host is not None, "no encontré el TaskPanel con el croquis abierto: %s" % fci.task_area_description()
    assert rel._panel is not None and rel._panel.widget.isVisible(), "no salió el panel de relaciones"
    assert _dentro_de(rel._panel.widget, host), "el panel de relaciones no está dentro de Tareas"
    assert not _visibles("SWUI_RelationsDock"), "salió el panel suelto de relaciones"
    assert cc.state("panel_tareas") == cc.OK, "panel_tareas: %s" % cc.entry("panel_tareas")
    FreeCADGui.runCommand("SWUI_SketchMove")
    yield 800
    p = se.active_panel()
    assert p is not None and _dentro_de(p.widget, fci.task_panel()), "Mover entidades no abrió su panel en Tareas"
    p.close()
    yield 500
    assert claves() == ["exit_sketch", "cancel_sketch"], "esquina en el croquis: %s" % claves()
    assert cc.state("esquina_croquis") == cc.OK, "esquina_croquis: %s" % cc.entry("esquina_croquis")
    gdoc.resetEdit()
    yield 1200
    # el ancla se mira de los dos lados: con la vista sola todavía no decide; con el árbol, sí
    bb = pad.Shape.BoundBox
    vacio = V(bb.XMax + 400, bb.YMax + 400, -300)  # clic derecho en la vista, fuera de la pieza
    FreeCADGui.Selection.clearSelection()
    abrir_menu(derecho_vista(vacio))
    assert cm._anchor_seen["View"], "el clic derecho de la vista no pasó por el chequeo del ancla"
    assert cc.state("ancla_menu") is None, "decidió con la vista sola: %s" % cc.entry("ancla_menu")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, body.Name, pad.Name + ".")
    yield 200
    m = abrir_menu(derecho_arbol(pad.Label))
    assert m.get("bandeja"), "el clic derecho del árbol no es el estilo SW: %s" % m.get("vis")
    assert cc.state("ancla_menu") == cc.OK, "ancla_menu: %s" % cc.entry("ancla_menu")
    assert avisos == [], "avisos en 1.1.4: %s" % avisos
    yield 300

    # 3) fallas simuladas: lo que pasa en 26.3
    originales = (fci.task_panel, fci.edit_control_roles, fci.context_anchor, FreeCADGui.runCommand)
    corridos = []
    try:
        traza("3a) sin TaskPanel (#157)")
        fci.task_panel = lambda: None
        cc.reset("panel_tareas")
        gdoc.setEdit(sk.Name)
        yield 2000
        _elegir_linea(doc, sk)
        yield 600
        assert cc.state("panel_tareas") == cc.FAIL, "no detectó la falta del TaskPanel: %s" % cc.entry("panel_tareas")
        assert "TaskPanel" in cc.entry("panel_tareas")["reason"] and cc.entry("panel_tareas")["detail"]
        assert rel._panel is None or not rel._panel.widget.isVisible(), "el panel de relaciones sigue a la vista"
        assert not _visibles("SWUI_RelationsDock"), "salió el panel suelto de relaciones (Beziehungen)"

        def espia(nombre, *a):
            corridos.append(nombre)
            return originales[3](nombre, *a)

        FreeCADGui.runCommand = espia
        FreeCADGui.runCommand("SWUI_SketchMove")
        yield 800
        FreeCADGui.runCommand = originales[3]
        assert se.active_panel() is None, "Mover entidades abrió su panel igual"
        assert "Sketcher_Translate" in corridos, "no quedó la herramienta de FreeCAD: %s" % corridos
        from croquis_esc_comun import esc
        esc(FreeCADGui.ActiveDocument.ActiveView.graphicsView().viewport())
        yield 400

        traza("3b) el panel del croquis con Aceptar (#152)")
        class _Boton:
            def __init__(self, t):
                self.t = t

            def text(self):
                return self.t

        fci.edit_control_roles = lambda tv=None: {"accept": _Boton("Aceptar"), "reject": _Boton("Cancelar")}
        cc.reset("esquina_croquis")
        yield 800
        traza("  esquina_croquis: %s; panel abierto %s; en edición %s" % (
            cc.entry("esquina_croquis")["state"], FreeCADGui.Control.activeDialog(),
            getattr(gdoc.getInEdit(), "Object", None)))
        assert claves() == [], "la esquina sigue con Aceptar en el panel del croquis: %s" % claves()
        assert cc.state("esquina_croquis") == cc.FAIL, "no detectó Aceptar: %s" % cc.entry("esquina_croquis")
        fci.edit_control_roles = originales[1]
        from swui.fork import confirm_corner as corner
        assert not corner.corner_available(), "con el chequeo en falla, Editar pieza cree que hay esquina (sin salida)"
        gdoc.resetEdit()
        yield 1200
        assert claves() == [], "con la esquina apagada se ven botones: %s" % claves()

        traza("3d) sin el panel de Tareas (chequeo de arranque en falla): tampoco panel suelto")
        fci.task_panel = originales[0]
        cc.reset("panel_tareas")
        vista_estado = cc.entry("panel_tareas_vista")["state"]
        cc.entry("panel_tareas_vista")["state"] = cc.FAIL
        try:
            gdoc.setEdit(sk.Name)
            yield 2000
            _elegir_linea(doc, sk)
            yield 600
            assert cc.state("panel_tareas") == cc.FAIL, "sin panel de Tareas no se apagó: %s" % cc.entry("panel_tareas")
            assert rel._panel is None or not rel._panel.widget.isVisible(), "el panel de relaciones sigue a la vista"
            assert not _visibles("SWUI_RelationsDock"), "salió el panel suelto de relaciones (Beziehungen)"
            gdoc.resetEdit()
            yield 1200
        finally:
            cc.entry("panel_tareas_vista")["state"] = vista_estado

        traza("3c) sin el ancla del menú (#151)")
        fci.context_anchor = lambda recipient: "Std_NoEstaEnEsteMenu"
        cc.reset("ancla_menu")
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, body.Name, pad.Name + ".")
        yield 200
        m = abrir_menu(derecho_arbol(pad.Label))
        assert cc.state("ancla_menu") == cc.FAIL, "no detectó la falta del ancla: %s" % cc.entry("ancla_menu")
        m = abrir_menu(derecho_arbol(pad.Label))
        assert not m.get("bandeja"), "sin ancla, el clic derecho sigue siendo el de FreeWorks: %s" % m.get("vis")
        assert not any("Editar operación" in t for t in m.get("todo", [])), "quedó Editar operación: %s" % m["todo"]
        assert avisos == ["panel_tareas", "esquina_croquis", "ancla_menu"], "avisos: %s" % avisos

        # una vez por versión: otra falla de lo mismo no vuelve a avisar
        cc.reset("ancla_menu")
        abrir_menu(derecho_arbol(pad.Label))
        assert avisos.count("ancla_menu") == 1, "volvió a avisar: %s" % avisos

        traza("3e) sin el ancla de la vista 3D (el árbol bien)")
        def sin_ancla_vista(recipient):
            return "Std_NoEstaEnEsteMenu" if recipient == "View" else originales[2](recipient)
        fci.context_anchor = sin_ancla_vista
        cc.reset("ancla_menu")
        cm._anchor_seen.update(Tree=None, View=None)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, body.Name, pad.Name + ".")
        yield 200
        abrir_menu(derecho_arbol(pad.Label))
        assert cc.state("ancla_menu") is None, "decidió con el árbol solo: %s" % cc.entry("ancla_menu")
        FreeCADGui.Selection.clearSelection()
        abrir_menu(derecho_vista(vacio))
        entrada = cc.entry("ancla_menu")
        assert cc.state("ancla_menu") == cc.FAIL, "no detectó la falta del ancla de la vista: %s" % entrada
        assert "vista 3D" in cc.entry("ancla_menu")["reason"], cc.entry("ancla_menu")
        FreeCADGui.Selection.addSelection(doc.Name, body.Name, pad.Name + ".")
        yield 200
        m = abrir_menu(derecho_arbol(pad.Label))
        assert not m.get("bandeja"), "sin ancla en la vista, el árbol sigue con lo de FreeWorks: %s" % m.get("vis")
        assert avisos.count("ancla_menu") == 1, "volvió a avisar: %s" % avisos
        txt = cc.report_text()
        for clave in ("panel_tareas", "esquina_croquis", "ancla_menu", "#157", "#152", "#151"):
            assert clave in txt, "falta %s en el informe" % clave
    finally:
        fci.task_panel, fci.edit_control_roles, fci.context_anchor, FreeCADGui.runCommand = originales
        cm._anchor_seen.update(Tree=None, View=None)
        for clave in ("panel_tareas", "esquina_croquis", "ancla_menu"):
            cc.reset(clave)
        cc.notice_hook = None
        prm = cc._params()
        for clave in ("panel_tareas", "esquina_croquis", "ancla_menu"):
            prm.RemString("Avisado_" + clave)
    yield 500

    # 4) en pantalla: el aviso (no modal) con "Ver qué no funciona" abre el informe; el menú FreeWorks también
    from swui.compat import QtWidgets
    cc._show_notice("Aviso de prueba", True, "FreeWorks: versión de FreeCAD no probada")
    yield 500
    aviso = _visibles("SWUI_CompatNotice")
    assert len(aviso) == 1 and not aviso[0].isModal(), "el aviso no salió o frena la ventana"
    ver = [b for b in aviso[0].findChildren(QtWidgets.QPushButton) if b.text() == "Ver qué no funciona"]
    assert ver, "el aviso no tiene el botón Ver qué no funciona"
    ver[0].click()
    yield 800
    dlg = _visibles("SWUI_CompatReportDialog")
    assert dlg, "Ver qué no funciona no abrió el informe"
    texto = dlg[0].findChild(QtWidgets.QPlainTextEdit).toPlainText()
    assert "FreeCAD: 1.1.4 (probada)" in texto and "Esquina de confirmación" in texto, texto[:400]
    for w in _visibles("SWUI_CompatNotice") + dlg:
        w.close()
    yield 300
    FreeCADGui.runCommand("SWUI_CompatReport")
    yield 800
    dlg = _visibles("SWUI_CompatReportDialog")
    assert dlg, "FreeWorks > Compatibilidad con FreeCAD... no abrió el informe"
    dlg[0].close()
    yield 300
    malas = mensajes_nuevos(desde)
    assert not malas, "errores en el Informe: %s" % malas[:8]
    assert not doc.isTouched(), "los chequeos dejaron el documento para recalcular"


from _base import ejecutar  # noqa: E402
ejecutar(globals())
