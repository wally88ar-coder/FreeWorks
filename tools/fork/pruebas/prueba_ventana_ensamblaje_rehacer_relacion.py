# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#126 (lo encontró el mono de ensamblaje el 26/11): una Relación de posición que choca con otra ya puesta (la
cara de arriba del Bloque coincidente con la de arriba de la Placa Y con la de abajo) se aceptaba sin preguntar:
el resolvedor de FreeCAD cumplía la nueva rompiendo la anterior sin avisar y, con las dos activas, cada recálculo
dejaba el Bloque en otro lugar (Ctrl+Z y Ctrl+Y lo dejaban 10 mm más abajo).
Tiene que pasar, como en SW (ensamblaje de las reglas: Placa 100 x 60 x 10 fija y Bloque 20 x 20 x 20):
1) tres relaciones compatibles (abajo del Bloque sobre la Placa y dos costados a ras): no pregunta nada y todas
   se cumplen. (Una Paralela que ya se cumple pregunta "definido en exceso" desde antes de #126: el resolvedor de
   FreeCAD falla con una relación redundante; anotado en ESTADO, sin comparar con SW);
2) la que choca (arriba del Bloque contra abajo de la Placa): pregunta qué hacer (la pregunta de SW); con
   Cancelar no agrega nada y el panel sigue; con "definir en exceso" la nueva queda con error y suprimida, el
   Bloque no se mueve, un paso de deshacer, y Ctrl+Z / Ctrl+Y dejan todo EXACTAMENTE igual; con "romper otras"
   la nueva se cumple y la que choca queda rota; nunca queda una relación activa sin cumplirse;
3) Ecuaciones abierto y cerrado con la relación que choca pendiente; cambiar el alto del Bloque en su archivo y
   recalcular; recalcular con otro archivo al frente; guardar, cerrar y abrir (sin quedar modificado): todas las
   activas se cumplen y nada se mueve de más;
4) los pasos exactos del mono: aceptar Relación ×2 → Ecuaciones con el Plano de ensamblaje → aceptar Extruir corte
   de ensamblaje → aceptar Relación, con Ctrl+Z y Ctrl+Y exactos."""
TIPO = "completa"

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402


def _sin_cumplir(m):
    from swui.fork import mates_sw
    return [j.Label for j in mates_sw.joints_of(m.asm) if not j.Suppressed and not mates_sw.joint_satisfied(j)]


def _juntas(m):
    from swui.fork import mates_sw
    return [(j.Label, j.Suppressed, mates_sw.mate_error(j)) for j in mates_sw.joints_of(m.asm)
            if not hasattr(j, "ObjectToGround")]


def _relacion(m, tipo, cara_placa, cara_bloque, respuesta, preguntas, antes_de_aceptar=None):
    """Arma una relación con el panel, como el usuario. `preguntas` junta cada vez que pregunta (SW)."""
    from casos_ensamblaje import Relacion
    from swui.fork import mates_sw, panel_guard
    caso = Relacion()
    caso.doc, caso.asm, caso.comps = m.doc, m.asm, m.comps
    yield from caso.abrir(None)
    p = panel_guard.open_panel()
    p.set_key(tipo)
    yield 300
    caso.elegir_en(m.comps[0], cara_placa)
    yield 500
    caso.elegir_en(m.comps[1], cara_bloque)
    yield 1500
    if antes_de_aceptar is not None:
        yield from antes_de_aceptar(p)
    mates_sw.ask_overdefined = lambda: preguntas.append(respuesta) or respuesta
    m.cerrado = p.accept()
    yield 800
    m.panel = p


def _comprobar(m, que):
    malos = _sin_cumplir(m)
    traza("  %s: relaciones %s, sin cumplir %s" % (que, _juntas(m), malos))
    assert not malos, "%s: quedaron relaciones activas sin cumplirse: %s (#126)" % (que, malos)
    assert not m.malos(), "%s: objetos con error: %s" % (que, sorted(m.malos()))


def _deshacer_rehacer(m, que, f0, f1):
    from mono_comun import diferencias
    from reglas_paneles import ctrl_y, ctrl_z
    ctrl_z(m.doc)
    m.doc.recompute()
    bombear(500)
    d = diferencias(f0, m.foto(), visibilidad=False)
    assert not d, "%s: Ctrl+Z no volvió a como estaba: %s" % (que, d[:3])
    ctrl_y(m.doc)
    m.doc.recompute()
    bombear(500)
    d = diferencias(f1, m.foto(), visibilidad=False)
    assert not d, "%s: Ctrl+Y no lo trajo igual: %s (#126)" % (que, d[:3])
    _comprobar(m, que + ", Ctrl+Y")


def _choca(m, respuesta, que, antes_de_aceptar=None):
    """La relación que choca: arriba del Bloque (Face6) contra abajo de la Placa (Face5)."""
    import FreeCADGui
    from mono_comun import diferencias
    from swui.fork import mates_sw
    preguntas = []
    f0, pasos, lugar = m.foto(), m.doc.UndoCount, m.comps[1].Placement
    con_error = {j.Name for j in mates_sw.joints_of(m.asm) if mates_sw.mate_error(j)}
    yield from _relacion(m, "coincident", "Face5", "Face6", respuesta, preguntas, antes_de_aceptar)
    traza("  %s: preguntó %s, cerró %s" % (que, preguntas, m.cerrado))
    assert preguntas == [respuesta], "%s: no hizo la pregunta de SW (definido en exceso): %s (#126)" % (
        que, preguntas)
    if respuesta is None:  # Cancelar en la pregunta: nada agregado y el panel sigue
        assert m.cerrado is False and FreeCADGui.Control.activeDialog(), "%s: el panel se cerró" % que
        m.panel.reject()
        yield 600
        d = diferencias(f0, m.foto(), visibilidad=False)
        assert not d and m.doc.UndoCount == pasos, "%s: quedó algo: %s" % (que, d[:3])
        return
    assert m.cerrado and not FreeCADGui.Control.activeDialog(), "%s: el panel no se cerró" % que
    m.doc.recompute()
    bombear(500)
    _comprobar(m, que)
    nueva = mates_sw.joints_of(m.asm)[-1]
    if respuesta == "error":
        assert mates_sw.mate_error(nueva) and nueva.Suppressed, "%s: la nueva no quedó con error" % que
        assert m.comps[1].Placement.isSame(lugar, 1e-6), "%s: el Bloque se movió" % que
    else:
        assert not nueva.Suppressed and mates_sw.joint_satisfied(nueva), "%s: la nueva no se cumple" % que
        rotas = {j.Name for j in mates_sw.joints_of(m.asm) if mates_sw.mate_error(j) and j is not nueva} - con_error
        assert rotas, "%s: no quedó rota ninguna de las que chocan" % que
    assert m.doc.UndoCount == pasos + 1, "%s: %d pasos de deshacer" % (que, m.doc.UndoCount - pasos)
    _deshacer_rehacer(m, que, f0, m.foto())


def _ecuaciones(m):
    def gen(p):
        from swui.fork import equations
        dlg = equations.show_dialog(m.doc)
        yield 800
        dlg.reject()
        yield 500
    return gen


def prueba():
    import FreeCADGui
    from mono_entornos import Ensamblaje
    from swui.fork import mates_sw
    original = mates_sw.ask_overdefined
    try:
        m = Ensamblaje()
        # 1) compatibles: no pregunta
        for tipo, cp, cb in (("coincident", "Face6", "Face5"), ("coincident", "Face2", "Face2"),
                             ("coincident", "Face4", "Face4")):
            preguntas = []
            f0 = m.foto()
            yield from _relacion(m, tipo, cp, cb, "error", preguntas)
            que = "1) %s Placa %s / Bloque %s" % (tipo, cp, cb)
            assert not preguntas, "%s: preguntó «definido en exceso» con una relación que se puede cumplir" % que
            assert m.cerrado, "%s: no aceptó" % que
            m.doc.recompute()
            bombear(500)
            _comprobar(m, que)
            nueva = mates_sw.joints_of(m.asm)[-1]
            assert not nueva.Suppressed and not mates_sw.mate_error(nueva), "%s: la nueva quedó apagada" % que
            _deshacer_rehacer(m, que, f0, m.foto())
        # 2) la que choca
        yield from _choca(m, None, "2) choca, Cancelar en la pregunta")
        yield from _choca(m, "error", "2) choca, definir en exceso (con Ecuaciones abierto antes)", _ecuaciones(m))
        yield from _choca(m, "break", "2) choca, romper otras")
        # 2b) la función que usa la IA (panel = cara de una función): la que rompe otra no se deja
        from mono_comun import diferencias
        from swui.fork.ia.herramientas import comun as ia_comun
        from swui.fork.ia.herramientas import ensamblaje as ia_ens
        f0, pasos = m.foto(), m.doc.UndoCount
        placa, bloque = m.comps
        choca = [j for j in mates_sw.joints_of(m.asm) if not j.Suppressed and not hasattr(j, "ObjectToGround")]
        try:  # la de arriba del Bloque contra la de arriba de la Placa: choca con la última (abajo / arriba)
            ia_ens.relacion("coincident", "%s.Face6" % placa.Name, "%s.Face6" % bloque.Name, documento=m.doc.Name)
            raise AssertionError("2b) IA: aceptó una relación que rompe otra (#126)")
        except ia_comun.Problema as exc:
            traza("  2b) IA: %s (activas antes %s)" % (exc, [j.Label for j in choca]))
            # "rompe": lo rechazó el control nuevo (sin el arreglo, FreeCAD resuelve 0 y la acepta)
            assert "rompe" in str(exc), "2b) IA: no lo rechazó por romper otra relación: %s" % exc
        m.doc.recompute()
        bombear(500)
        d = diferencias(f0, m.foto(), visibilidad=False)
        assert not d and m.doc.UndoCount == pasos, "2b) IA: quedó algo: %s" % (d[:3],)
        _comprobar(m, "2b) IA")
        # 3) cambiar el alto del Bloque y recalcular; otro archivo al frente; guardar, cerrar y abrir
        lugar = m.comps[1].Placement
        pieza = m.comps[1].LinkedObject.Document
        caja = pieza.getObject("Caja")
        for alto in (25, 20):
            caja.Height = alto
            pieza.recompute()
            m.doc.recompute()
            bombear(800)
            _comprobar(m, "3) alto del Bloque %s" % alto)
        assert m.comps[1].Placement.isSame(lugar, 1e-6), "3) con el alto de vuelta, el Bloque no volvió a su lugar"
        otro = FreeCAD.newDocument("OtroArchivo")
        FreeCAD.setActiveDocument(otro.Name)
        m.doc.recompute()
        bombear(500)
        assert m.comps[1].Placement.isSame(lugar, 1e-6), "3) recalcular con otro archivo al frente movió el Bloque"
        _comprobar(m, "3) otro archivo al frente")
        FreeCAD.closeDocument(otro.Name)
        juntas = _juntas(m)
        m.guardar_y_abrir()
        bombear(1500)
        assert _juntas(m) == juntas, "3) al abrir cambiaron las relaciones: %s -> %s" % (juntas, _juntas(m))
        assert m.comps[1].Placement.isSame(lugar, 1e-6), "3) al abrir el Bloque está en otro lugar"
        _comprobar(m, "3) guardar, cerrar y abrir")
        assert not getattr(FreeCADGui.getDocument(m.doc.Name), "Modified", False), "3) al abrir quedó modificado"
        m.doc.recompute()
        bombear(500)
        assert m.comps[1].Placement.isSame(lugar, 1e-6), "3) recalcular el abierto movió el Bloque"
        # 4) los pasos exactos del mono (cada seguidilla arranca de cero)
        import mono_comun as mc
        m = Ensamblaje()
        historia = []
        for accion, semilla in (("aceptar", 11389), ("aceptar", 2724), ("ecuaciones", 50139),
                                ("aceptar", 189539), ("aceptar", 9817)):
            mc.paso(m, accion, semilla, historia)
            historia.append(accion)
            _comprobar(m, "4) %s %s" % (accion, semilla))
        FreeCAD.closeDocument(m.doc.Name)
    finally:
        mates_sw.ask_overdefined = original


from _base import ejecutar  # noqa: E402
ejecutar(globals())
