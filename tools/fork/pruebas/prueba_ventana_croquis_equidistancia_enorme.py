# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#124 (hallado por la regla de campos el 25/11): en el croquis, Equidistanciar entidades con '1e9' escrito (el
campo lo deja en 1.000.000, el tope de SW) y Aceptar dejaba en el informe "makeOffset2D: offset result has no
wires": con una cadena cerrada se calculaban los DOS lados, y el de adentro no existe con una distancia más grande
que la figura, aunque se pidiera el de afuera.
En SW 2018 (visto con el mouse el 25/11): el campo no pasa de ±1.000.000 mm; si la equidistancia no se puede hacer,
avisa con un cartel, no crea nada y el panel sigue abierto.
Tiene que pasar, con el rectángulo de 30 x 20 de las reglas del croquis:
1) 1e9 queda en 1.000.000 (escrito, Qt no deja la "e": la regla de campos puso 19); hacia ADENTRO: Aceptar no acepta, avisa en castellano en el panel, no crea
   nada, ningún paso de deshacer y ningún error en el informe;
2) lo mismo con 15 hacia adentro (más que la mitad del alto: no queda nada);
3) 1.000.000 hacia AFUERA: acepta (como SW), agrega el rectángulo grande, sin errores; Ctrl+Z lo saca y Ctrl+Y lo
   vuelve a poner;
4) Cancelar después de un aviso no deja nada.
#135 (visto con el mouse el 28/11): el aviso rojo se borra apenas se cambia un dato (Invertir dirección, la
distancia) y vuelve si al Aceptar sigue sin poderse."""
TIPO = "completa"

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402
from reglas_paneles import ctrl_y, ctrl_z, informe_largo, mensajes_nuevos  # noqa: E402

V = FreeCAD.Vector


def _escribir(spin, texto):
    le = spin.lineEdit()
    le.selectAll()
    le.setText(texto)
    spin.interpretText()
    bombear(200)


def _abrir(caso):
    import random

    import FreeCADGui
    for ms in caso.abrir(random.Random(1)):
        yield ms
    p = caso.panel()
    assert p is not None, "no abrió Equidistanciar"
    p.set_active("entities")
    FreeCADGui.Selection.addSelection(caso.croquis, "Edge1")
    yield 400


def _no_se_puede(caso, p, que):
    doc, sk = caso.croquis.Document, caso.croquis
    antes, pasos = sk.GeometryCount, doc.UndoCount
    desde = informe_largo()
    ok = p.accept()
    bombear(600)
    errores = mensajes_nuevos(desde)
    aviso = p.message.text() if p.message.isVisible() else ""
    traza("  %s: aceptó %s, geometrías %d -> %d, aviso %r, errores %s" % (
        que, ok, antes, sk.GeometryCount, aviso, errores))
    assert not errores, "%s: error en el informe: %s (#124)" % (que, errores)
    assert not ok, "%s: aceptó una equidistancia que no se puede hacer" % que
    assert sk.GeometryCount == antes, "%s: agregó entidades" % que
    assert doc.UndoCount == pasos, "%s: dejó pasos de deshacer: %s" % (que, doc.UndoNames[:2])
    assert aviso and "distancia" in aviso and "makeOffset" not in aviso, "%s: sin aviso en castellano (%r)" % (
        que, aviso)
    assert caso.panel() is p, "%s: el panel se cerró (SW lo deja abierto)" % que


def prueba():
    import FreeCADGui
    import casos_croquis as cc

    doc = FreeCAD.newDocument("EquidistanciaEnorme")
    caso = cc.Equidistanciar()
    caso.preparar(doc)
    yield from _abrir(caso)
    p = caso.panel()
    assert p.distance.maximum() == 1e6, "el tope del campo es %r (SW: 1.000.000)" % p.distance.maximum()
    p.distance.setValue(1e9)  # (escrito, Qt no deja poner la 'e': '1e9' queda '19', como en la regla de campos)
    assert abs(p.distance.value() - 1e6) < 1e-6, "1e9 quedó en %r (tope 1.000.000, como SW)" % p.distance.value()
    p.hover = V(15, 10, 0)  # adentro del rectángulo
    p.update()
    yield 300
    _no_se_puede(caso, p, "1) 1.000.000 hacia adentro")

    _escribir(p.distance, "15")
    p.update()
    yield 300
    _no_se_puede(caso, p, "2) 15 hacia adentro")

    # 2b) #135: el aviso rojo es de lo que había al tocar Aceptar; dar vuelta el lado o cambiar la distancia lo borra
    assert p.message.isVisible(), "2b) antes de cambiar, el aviso tendría que estar"
    p.reverse.setChecked(True)
    bombear(200)
    assert not p.message.isVisible(), "2b) dar vuelta el lado (Invertir dirección) no borró el aviso viejo (#135)"
    p.reverse.setChecked(False)
    bombear(200)
    _no_se_puede(caso, p, "2c) otra vez hacia adentro")
    _escribir(p.distance, "14")
    assert not p.message.isVisible(), "2c) cambiar la distancia no borró el aviso viejo (#135)"
    _no_se_puede(caso, p, "2d) 14 hacia adentro")  # el aviso vuelve si sigue sin poderse

    # 4) Cancelar después del aviso
    sk = caso.croquis
    antes, pasos = sk.GeometryCount, doc.UndoCount
    p.reject()
    yield 500
    assert sk.GeometryCount == antes and doc.UndoCount == pasos, "Cancelar dejó algo"

    # 3) hacia afuera sí se puede
    yield from _abrir(caso)
    p = caso.panel()
    p.distance.setValue(1e9)
    p.hover = V(15, -5, 0)  # afuera
    p.update()
    yield 300
    antes, pasos = sk.GeometryCount, doc.UndoCount
    desde = informe_largo()
    ok = p.accept()
    yield 800
    errores = mensajes_nuevos(desde)
    traza("  3) afuera: aceptó %s, geometrías %d -> %d, errores %s" % (ok, antes, sk.GeometryCount, errores))
    assert ok and not errores, "1.000.000 hacia afuera: aceptó %s, errores %s" % (ok, errores)
    assert sk.GeometryCount > antes, "no agregó la equidistancia"
    assert sk.Shape.BoundBox.XLength > 1e6, "la equidistancia no quedó a 1.000.000 mm"
    con = sk.GeometryCount
    ctrl_z(doc)
    yield 800
    assert sk.GeometryCount == antes, "Ctrl+Z no sacó la equidistancia (%d)" % sk.GeometryCount
    ctrl_y(doc)
    yield 800
    assert sk.GeometryCount == con, "Ctrl+Y no la volvió a poner (%d)" % sk.GeometryCount
    FreeCADGui.ActiveDocument.resetEdit()
    yield 500
    _funcion(doc, sk)
    FreeCAD.closeDocument(doc.Name)


def _funcion(doc, sk):
    """5) La función (revisión del 25/11), con el rectángulo y con un arco abierto."""
    import math

    import Part
    from swui.fork import sketch_offset as so

    rect = [i for i, g in enumerate(sk.Geometry) if not sk.getConstruction(i)][:4]
    largo = so.offset_shapes(sk, rect, 15, V(15, 0, 0))[0]  # mouse SOBRE la línea: el lado que existe
    assert largo.BoundBox.XLength > 55, "mouse sobre la línea: tendría que equidistanciar hacia afuera"
    largo = so.offset_shapes(sk, rect, 15, V(15, 10, 0), reverse=True)[0]  # adentro + Invertir = afuera
    assert largo.BoundBox.XLength > 55, "adentro con Invertir dirección: tendría que ir hacia afuera"
    for kw in ({"both": True}, {"both": True, "side": V(15, -5, 0)}):
        try:
            so.offset_shapes(sk, rect, 15, kw.get("side"), both=True)
            raise AssertionError("Bidireccional con 15: tendría que avisar")
        except so.NothingLeft as exc:
            assert "Bidireccional" in str(exc), "Bidireccional: aviso sin sentido (%s)" % exc
    arco = doc.addObject("Sketcher::SketchObject", "Arco")
    arco.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), 0, math.pi / 2))
    medio = V(math.cos(math.pi / 4), math.sin(math.pi / 4), 0)
    afuera = so.offset_shapes(arco, [0], 10, medio * 6)[0]  # mouse a 1 mm, del lado de afuera
    r = afuera.Edges[0].Curve.Radius
    traza("  5) arco R5, 10 con el mouse a 1 mm afuera: radio %.3f" % r)
    assert abs(r - 15) < 1e-6, "arco abierto, mouse cerca del lado de afuera: dio radio %r, no 15" % r
    try:
        so.offset_shapes(arco, [0], 10, medio * 4)  # mouse a 1 mm, del lado del centro
        raise AssertionError("arco abierto hacia el centro con 10 > R5: tendría que avisar")
    except so.NothingLeft:
        pass
    doc.removeObject(arco.Name)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
