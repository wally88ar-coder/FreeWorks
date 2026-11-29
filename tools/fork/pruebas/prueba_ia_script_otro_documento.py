# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#120 (puente IA, 23/11): un script de 'ejecutar_python' que cambia un documento que ya estaba abierto y NO es
el activo (en el caso real: con el ensamblaje al frente, ocultar un Cuerpo de una pieza) dejaba abierto el paso
de deshacer de la aplicación: el puente creía que era el de un panel abierto en ese otro documento y no lo
cerraba, y desde ahí todo script que cambia algo fallaba con "hay un panel abierto".
Tiene que pasar: después del script, ningún documento con un paso pendiente ni el de la aplicación; el script
siguiente (en cualquiera de los dos) corre; lo mismo si el script da error (se deshace y no queda nada abierto).
(Un panel abierto en otro documento no se toca: ese caso ya lo frena el puente antes de correr.)"""

import FreeCAD  # noqa: E402


def _abiertos():
    return [d.Name for d in FreeCAD.listDocuments().values() if d.HasPendingTransaction]


def prueba():
    from swui.fork.ia.nucleo import ejecutar as ej
    pieza = FreeCAD.newDocument("PiezaIA")
    caja = pieza.addObject("Part::Box", "Caja")
    pieza.recompute()
    activo = FreeCAD.newDocument("ConjuntoIA")
    activo.addObject("Part::Box", "Otra")
    activo.recompute()
    for d in (pieza, activo):
        d.UndoMode = 1  # sin ventana viene apagado: sin pasos de deshacer no se ve el error
    FreeCAD.setActiveDocument(activo.Name)
    # como el caso real, el script pone al frente la pieza y la cambia: así (medido) el paso de la aplicación quedaba
    # abierto en la pieza después de cerrar el del activo
    cambiar = "import FreeCAD as App\nApp.setActiveDocument('%s')\nApp.ActiveDocument.getObject('Caja').Length = %d\n"

    # 1) cambia el otro documento (el activo no)
    res = ej._run(cambiar % (pieza.Name, 20), "cambiar la otra pieza", activo.Name)
    assert res.get("ok"), res.get("error")
    assert abs(caja.Length.Value - 20) < 1e-9, "el script no cambió la otra pieza"
    assert not _abiertos(), "quedaron pasos de deshacer abiertos: %s (#120)" % _abiertos()
    assert not FreeCAD.getActiveTransaction(), "quedó abierto el paso de la aplicación: %s (#120)" % (
        FreeCAD.getActiveTransaction(),)
    # 2) el siguiente corre, en los dos documentos
    for doc in (activo, pieza):
        FreeCAD.setActiveDocument(doc.Name)
        res = ej._run(cambiar % (pieza.Name, 30), "otra vez", doc.Name)
        assert res.get("ok"), "el script siguiente no corrió con %s al frente: %s (#120)" % (doc.Name, res.get("error"))
        assert not _abiertos() and not FreeCAD.getActiveTransaction(), "quedó algo abierto: %s" % _abiertos()
    FreeCAD.setActiveDocument(activo.Name)

    # 3) con error: se deshace y no queda nada abierto
    res = ej._run(cambiar % (pieza.Name, 40) + "raise RuntimeError('a propósito')\n", "con error", activo.Name)
    assert not res.get("ok"), "un script con error dio bien"
    assert not _abiertos() and not FreeCAD.getActiveTransaction(), "con error quedó algo abierto: %s (#120)" % (
        _abiertos(),)

    FreeCAD.closeDocument(activo.Name)
    FreeCAD.closeDocument(pieza.Name)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
