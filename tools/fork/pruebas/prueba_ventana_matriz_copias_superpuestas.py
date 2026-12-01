# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Con la ventana (#142): en los paneles de Matriz circular y lineal, pedir más de 50 instancias que se pisan
entre sí muestra el aviso en castellano al momento (sin quedarse calculando) y no toca la operación; con copias
que no se pisan no hay aviso; volviendo a una cantidad normal, la vista previa sale y Aceptar deja la matriz
bien. Antes, 200 agujeros en círculo dejaban FreeCAD 12 minutos calculando."""
TIPO = "completa"

import time  # noqa: E402

import FreeCAD  # noqa: E402

from casos_pieza import armar_pieza, correr_cinta, eje  # noqa: E402
from reglas_paneles import esperar_panel, tocar  # noqa: E402


def _abrir(comando, hueco):
    import FreeCADGui
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(hueco)
    correr_cinta(comando)
    yield from esperar_panel()


def _rapido(p, que):
    t = time.time()
    p.preview()
    dt = time.time() - t
    assert dt < 20, "%s: la vista previa tardó %.0f s (#142)" % (que, dt)


def prueba():
    import FreeCADGui
    from swui.fork import panel_guard
    doc = FreeCAD.newDocument("MatrizSuperpuesta")
    body, hueco = armar_pieza(doc)
    doc.recompute()
    # --- circular: el agujero a 11,2 mm del eje Z
    yield from _abrir("PartDesign_PolarPattern", hueco)
    p = panel_guard.open_panel()
    assert p is not None and hasattr(p, "count"), "no se abrió el panel de Matriz circular"
    p._activate(p.ref_boxes["Axis"])
    yield 200
    FreeCADGui.Selection.addSelection(eje(body, "Z_Axis"))
    yield 600
    p.equal.setChecked(True)
    p.angle.setValue(360)
    p.count.setValue(8)
    _rapido(p, "circular de 8")
    yield 400
    assert p.valid, "la circular de 8 no salió: %s" % p.message.text()
    obj = p.obj
    p.count.setValue(200)
    _rapido(p, "circular de 200")
    yield 400
    texto = p.message.text()
    assert "se pisan" in texto and p.message.isVisible(), "200 que se pisan: el aviso es %r (#142)" % texto
    assert obj.Occurrences == 8, "con el aviso igual cambió la operación (%d)" % obj.Occurrences
    # sin "Separación igual": el ángulo es entre copias (60 cada 3°)
    p.equal.setChecked(False)
    p.angle.setValue(3)
    p.count.setValue(60)
    _rapido(p, "circular de 60 cada 3°")
    yield 400
    assert "se pisan" in p.message.text(), "60 cada 3°: el aviso es %r (#142)" % p.message.text()
    p.equal.setChecked(True)
    p.angle.setValue(360)
    p.count.setValue(8)
    _rapido(p, "circular otra vez de 8")
    yield 400
    assert p.valid and not p.message.isVisible(), "volviendo a 8 quedó el aviso: %r" % p.message.text()
    tocar(rechazar=False)  # Aceptar, como el usuario
    yield 1500
    assert panel_guard.open_panel() is None, "Aceptar no cerró el panel"
    assert obj.isValid() and obj.Occurrences == 8, "la matriz aceptada quedó mal (%s, %d)" % (obj.State, obj.Occurrences)
    # --- lineal en X: cada 2 mm se pisan (agujero Ø6); cada 7 no
    yield from _abrir("PartDesign_LinearPattern", hueco)
    p = panel_guard.open_panel()
    assert p is not None and hasattr(p, "count1"), "no se abrió el panel de Matriz lineal"
    p._activate(p.ref_boxes["Direction"])
    yield 200
    FreeCADGui.Selection.addSelection(eje(body, "X_Axis"))
    yield 600
    lineal = p.obj
    nombre = lineal.Name
    antes = lineal.Occurrences
    p.dist1.setValue(2)
    p.count1.setValue(60)
    _rapido(p, "lineal de 60 cada 2")
    yield 400
    assert "se pisan" in p.message.text(), "60 cada 2 mm: el aviso es %r (#142)" % p.message.text()
    assert lineal.Occurrences == antes, "con el aviso igual cambió la lineal"
    p.dist1.setValue(7)
    _rapido(p, "lineal de 60 cada 7")
    yield 400
    assert "se pisan" not in p.message.text(), "60 cada 7 mm (no se pisan) dio el aviso: %r" % p.message.text()
    tocar(rechazar=True)  # Cancelar
    yield 1500
    assert panel_guard.open_panel() is None, "Cancelar no cerró el panel"
    assert doc.getObject(nombre) is None, "Cancelar dejó la matriz lineal"
    assert obj.isValid(), "la circular quedó con error después de cancelar la lineal"
    # la IA: el mismo aviso, sin crear nada; con pocas, la hace
    from swui.fork.ia.herramientas import comun as c
    from swui.fork.ia.herramientas import pieza_operar as po
    cuantos = len(doc.Objects)
    try:
        po.matriz_circular([hueco.Name], "Z", 200, documento=doc.Name)
        raise AssertionError("la IA hizo una circular de 200 que se pisan (#142)")
    except c.Problema as exc:
        assert "se pisan" in str(exc), "la IA avisó otra cosa: %s" % exc
    yield 300
    assert len(doc.Objects) == cuantos, "con el aviso la IA dejó objetos nuevos"
    r = po.matriz_circular([hueco.Name], "Z", 6, documento=doc.Name)
    assert r.success, "la IA no hizo una circular de 6: %s" % r.output


from _base import ejecutar  # noqa: E402
ejecutar(globals())
