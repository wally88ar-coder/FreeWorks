# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Chequeos del resto de la deuda de la vigía (fase 6, paso 3) en FreeCAD 1.1.4 de verdad: dan "funciona"; con la pieza
de FreeCAD cambiada (lo que pasaría en otra versión) dan "no funciona", avisan una vez y queda lo de FreeCAD, sin errores
en el Informe.
1) al arrancar: comandos de la cinta y de los menús, árbol e informe por su nombre, estilo de navegación SolidWorks:
   "funciona". Simulado que falta un comando (PartDesign_Pad), el informe por su nombre o el estilo: "no funciona" con el
   motivo, un aviso; sin el estilo, el giro SW de FreeWorks se apaga (queda la navegación de FreeCAD).
2) hoja de plano: sin hojas, sin decidir; con una hoja abierta en su ventana (al cambiar de ventana) "funciona" sola;
   con la clase de la ventana cambiada, "no funciona" y un aviso.
3) paneles de los planos (solo en la prueba completa): arma un plano de prueba aparte, abre los 10 paneles (vista,
   corte, detalle, cota, globo, guía, rayado, línea de centro, acabado, decorar línea) y da "funciona"; el documento de
   prueba se borra y el del usuario no se toca; con un panel cambiado, "no funciona" diciendo cuál.
4) nada de errores en el Informe; el documento queda sin recalcular pendiente."""
TIPO = "completa"
import FreeCAD  # noqa: E402

V = FreeCAD.Vector


def _esperar(cc, clave, segundos=8):
    for _i in range(int(segundos * 4)):
        if cc.state(clave) is not None:
            return
        yield 250


def _hoja(doc, body):
    import os
    page = doc.addObject("TechDraw::DrawPage", "Hoja")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Plantilla")
    tdir = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
    svgs = sorted(f for f in os.listdir(tdir) if f.endswith(".svg") and "A4" in f and "Landscape" in f)
    tpl.Template = os.path.join(tdir, svgs[0])
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "Vista")
    page.addView(view)
    view.Source = [body]
    doc.recompute()
    return page


def _simular(cc, clave, avisos, quitar):
    """Corre el chequeo con la pieza cambiada (quitar() la cambia y devuelve cómo volver): no funciona y avisa una vez."""
    volver = quitar()
    try:
        cc.reset(clave)
        cc.run(clave)
        e = cc.entry(clave)
        assert e["state"] == cc.FAIL, "%s no detectó el cambio: %s" % (clave, e)
        cc.run(clave)  # otra vez: no vuelve a avisar
        assert avisos.count(clave) == 1, "avisos de %s: %s" % (clave, avisos)
        return dict(e)  # copia: el finally la vuelve a cero
    finally:
        volver()
        cc.reset(clave)
        cc._params().RemString("Avisado_" + clave)


def prueba():
    import FreeCADGui
    from menu_comun import pieza
    from reglas_paneles import informe_largo, mensajes_nuevos
    from swui import layout
    from swui.fork import compat_check as cc
    from swui.fork import compat_original as co
    from swui.fork import compat_planos as cp
    from swui.fork import fc_internals as fci
    from swui.fork import orbit_speed

    for _i in range(80):
        if cc.startup_ms() is not None:
            break
        yield 250
    desde = informe_largo()
    avisos = []
    cc.notice_hook = lambda texto, clave, informe: avisos.append(clave)
    claves = (co.COMMANDS_CHECK, co.DOCKS_CHECK, "navegacion_sw", cp.PAGE_CHECK, cp.PANELS_CHECK)
    try:
        # 1) al arrancar
        for k in (co.COMMANDS_CHECK, co.DOCKS_CHECK, "navegacion_sw"):
            e = cc.entry(k)
            assert e is not None and e["when"] == "arranque", "%s sin registrar como de arranque" % k
            assert e["state"] == cc.OK, "%s: %s (%s) %s" % (k, e["state"], e["reason"], e["detail"])
        real_list = FreeCADGui.listCommands

        def sin_pad():
            FreeCADGui.listCommands = lambda: [c for c in real_list() if c != "PartDesign_Pad"]
            return lambda: setattr(FreeCADGui, "listCommands", real_list)

        e = _simular(cc, co.COMMANDS_CHECK, avisos, sin_pad)
        assert "PartDesign_Pad" in e["detail"], e
        assert FreeCADGui.listCommands is real_list

        def sin_informe():
            old = layout.REPORT_NAME
            layout.REPORT_NAME = "NoExiste view"
            return lambda: setattr(layout, "REPORT_NAME", old)

        e = _simular(cc, co.DOCKS_CHECK, avisos, sin_informe)
        assert "NoExiste view" in e["reason"], e

        def sin_estilo():
            fci.NAV_STYLE_SW = "Gui::NoExisteNavigationStyle"
            return lambda: setattr(fci, "NAV_STYLE_SW", "Gui::SolidWorksNavigationStyle")

        grp = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        estilo = grp.GetString("NavigationStyle", "")
        grp.SetString("NavigationStyle", "Gui::SolidWorksNavigationStyle")
        try:
            assert orbit_speed._wanted(), "con el estilo SW elegido, el giro SW no se usa"
            volver = sin_estilo()
            try:
                cc.reset("navegacion_sw")
                cc.run("navegacion_sw")
                assert cc.state("navegacion_sw") == cc.FAIL, cc.entry("navegacion_sw")
                assert not orbit_speed._wanted(), "sin el estilo, el giro SW de FreeWorks sigue prendido"
            finally:
                volver()
                cc.reset("navegacion_sw")
                cc._params().RemString("Avisado_navegacion_sw")
            cc.run("navegacion_sw")
            assert cc.state("navegacion_sw") == cc.OK and orbit_speed._wanted()
        finally:
            if estilo:
                grp.SetString("NavigationStyle", estilo)
            else:
                grp.RemString("NavigationStyle")

        # 2) hoja de plano
        doc, body, _sk0, _pad = pieza()
        yield 600
        cc.reset(cp.PAGE_CHECK)
        cc.run(cp.PAGE_CHECK)
        assert cc.state(cp.PAGE_CHECK) is None, "sin hojas ya decidió: %s" % cc.entry(cp.PAGE_CHECK)
        page = _hoja(doc, body)
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.getObject(page.Name).show()  # abre la ventana de la hoja (como el doble clic)
        yield from _esperar(cc, cp.PAGE_CHECK, 10)
        e = cc.entry(cp.PAGE_CHECK)
        assert e["state"] == cc.OK, "hoja: %s (%s) %s" % (e["state"], e["reason"], e["detail"])

        def otra_clase():
            fci.PAGE_VIEW_CLASS = "TechDrawGui::NoExistePage"
            return lambda: setattr(fci, "PAGE_VIEW_CLASS", "TechDrawGui::MDIViewPage")

        e = _simular(cc, cp.PAGE_CHECK, avisos, otra_clase)
        assert "NoExistePage" in e["reason"], e
        cc.run(cp.PAGE_CHECK)
        assert cc.state(cp.PAGE_CHECK) == cc.OK

        # 3) paneles de los planos (prueba completa)
        assert cc.entry(cp.PANELS_CHECK)["when"] == "diagnostico"
        assert cc.state(cp.PANELS_CHECK) is None, "el chequeo de paneles corrió solo en la sesión"
        antes = sorted(FreeCAD.listDocuments())
        cc.run(cp.PANELS_CHECK)
        e = cc.entry(cp.PANELS_CHECK)
        assert e["state"] == cc.OK, "paneles: %s (%s)\n%s" % (e["state"], e["reason"], e["detail"])
        assert sorted(FreeCAD.listDocuments()) == antes, "quedó el documento de prueba: %s" % FreeCAD.listDocuments()
        assert FreeCAD.ActiveDocument is doc

        def otro_panel():
            old = cp.EDIT_PANELS["TechDraw::DrawViewBalloon"]
            cp.EDIT_PANELS["TechDraw::DrawViewBalloon"] = "TechDrawGui::TaskNoExiste"
            return lambda: cp.EDIT_PANELS.__setitem__("TechDraw::DrawViewBalloon", old)

        e = _simular(cc, cp.PANELS_CHECK, avisos, otro_panel)
        assert "TaskNoExiste" in e["detail"], e
        assert sorted(FreeCAD.listDocuments()) == antes
        txt = cc.report_text(environment=False)
        assert all(k in txt for k in claves), "falta en el informe"
    finally:
        cc.notice_hook = None
        for k in claves:
            cc._params().RemString("Avisado_" + k)
    yield 300
    malas = mensajes_nuevos(desde)
    assert not malas, "errores en el Informe: %s" % malas[:8]
    doc.recompute()
    assert not doc.isTouched(), "quedó el documento para recalcular"


from _base import ejecutar  # noqa: E402
ejecutar(globals())
