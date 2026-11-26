# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#125: con el desarrollo ya hecho (Aplanar ida y vuelta: queda oculto en el árbol), aceptar una Brida de arista
y un Dobladillo con la chapa PLEGADA. SheetMetal recalcula el desarrollo oculto y arma de nuevo sus croquis
(líneas de plegado y textos) VISIBLES: quedaban flotando sobre la chapa plegada, y al desplegar y plegar se
ocultaban (por eso el mono lo veía como "desplegar y plegar cambió la chapa").
Tiene que pasar, como en SW (las líneas de plegado se ven solo en la chapa desplegada):
1) plegada, después de cada Brida de arista y cada Dobladillo: el desarrollo y todos sus croquis, ocultos;
2) Aplanar: se ven el desarrollo y SOLO las líneas de plegado (Sketch_Bends): sin el contorno ni los textos "90°"
   (como SW; los textos estaban anotados como límite); la chapa, oculta; ida y vuelta sin pasos de deshacer;
3) volver a plegar: todo como en 1); cada Aceptar es UN paso; Ctrl+Z saca el Dobladillo y Ctrl+Y lo vuelve a poner,
   y los croquis siguen ocultos;
4) cancelar, cambiar el espesor y recalcular, recalcular con otro archivo al frente, guardar/cerrar/abrir (y
   recalcular el abierto): todo oculto con la chapa plegada; el abierto no queda modificado."""
TIPO = "completa"

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from casos_grupo3 import BridaArista, correr_cinta  # noqa: E402
from reglas_paneles import ctrl_y, ctrl_z, esperar_panel, tocar  # noqa: E402


def _croquis(flat):
    doc = flat.Document
    return [doc.getObject(n) for n in (getattr(flat, "UnfoldSketches", []) or []) if doc.getObject(n) is not None]


def _plegada_limpia(caso, que):
    from swui.fork import sheet_metal as sm
    flat = sm.flat_of(caso.body)
    assert flat is not None, "%s: se perdió el desarrollo" % que
    assert caso.body.Visibility and not flat.Visibility, "%s: la chapa tendría que estar plegada" % que
    vistos = [s.Name for s in _croquis(flat) if s.Visibility]
    traza("  %s: croquis del desarrollo %s, visibles %s" % (que, [s.Name for s in _croquis(flat)], vistos))
    assert not vistos, "%s: con la chapa plegada se ven croquis del desarrollo: %s (#125)" % (que, vistos)


def _desplegada(flat, caso, que):
    assert flat is not None and flat.Visibility and not caso.body.Visibility, "%s: no se desplegó la chapa" % que
    vistos = sorted(s.Name for s in _croquis(flat) if s.Visibility)
    traza("  %s (desplegada): visibles %s" % (que, vistos))
    assert vistos and all("_Sketch_Bends" in n for n in vistos), \
        "%s: desplegada tienen que verse solo las líneas de plegado; se ven %s" % (que, vistos)


def _operacion(caso, comando, que):
    import FreeCADGui
    doc = caso.doc
    pasos = doc.UndoCount
    FreeCADGui.Selection.clearSelection()
    aristas = caso.aristas()
    assert aristas, "%s: no hay arista de arriba donde ponerla" % que
    FreeCADGui.Selection.addSelection(caso.body.Tip, aristas[0])
    correr_cinta(comando)
    yield from esperar_panel()
    yield 800
    assert tocar(), "%s: no encontré Aceptar" % que
    yield 2500
    FreeCADGui.Selection.clearSelection()
    assert doc.UndoCount == pasos + 1, "%s: %d pasos de deshacer (%s), tiene que ser uno" % (
        que, doc.UndoCount - pasos, doc.UndoNames[:3])


def prueba():
    import FreeCADGui
    from swui.fork import sheet_metal as sm
    from swui.fork import sheet_panels
    doc = FreeCAD.newDocument("LineasPlegado")
    caso = BridaArista()
    yield from caso.preparar(doc)
    doc = caso.doc
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", caso.body)
    flat = sheet_panels.toggle_flat()
    yield 1500
    assert flat is not None and flat.Visibility, "no se desplegó la chapa"  # placa sin plegados: sin líneas
    sheet_panels.toggle_flat()
    yield 1000
    _plegada_limpia(caso, "aplanar ida y vuelta")

    yield from _operacion(caso, "SWUI_SMEdgeFlange", "Brida de arista")
    _plegada_limpia(caso, "después de la Brida de arista")
    yield from _operacion(caso, "SWUI_SMHem", "Dobladillo")
    _plegada_limpia(caso, "después del Dobladillo")

    pasos = doc.UndoCount
    flat = sheet_panels.toggle_flat()
    yield 1500
    _desplegada(flat, caso, "segundo Aplanar")
    sheet_panels.toggle_flat()
    yield 1000
    _plegada_limpia(caso, "segundo aplanar ida y vuelta")
    assert doc.UndoCount == pasos, "Aplanar ida y vuelta dejó pasos de deshacer: %s" % (doc.UndoNames[:2],)

    tip = caso.body.Tip
    ctrl_z(doc)
    yield 2000
    assert caso.body.Tip is not tip, "Ctrl+Z no sacó el Dobladillo"
    _plegada_limpia(caso, "Ctrl+Z del Dobladillo")
    ctrl_y(doc)
    yield 2000
    assert caso.body.Tip is tip, "Ctrl+Y no volvió a poner el Dobladillo"
    _plegada_limpia(caso, "Ctrl+Y del Dobladillo")
    assert not [o.Label for o in doc.Objects if "Invalid" in str(o.State)], "quedaron operaciones con error"

    # 4) las 7 preguntas que corresponden
    # cancelar: abrir otra Brida de arista (la vista previa recalcula) y Cancelar
    FreeCADGui.Selection.clearSelection()
    tip = caso.body.Tip  # arriba ya está el Dobladillo: cualquier arista recta larga
    larga = ["Edge%d" % (i + 1) for i, e in enumerate(tip.Shape.Edges)
             if e.Curve.__class__.__name__ == "Line" and e.Length >= 40]
    assert larga, "no hay una arista recta larga para abrir otra Brida de arista"
    FreeCADGui.Selection.addSelection(tip, larga[0])
    correr_cinta("SWUI_SMEdgeFlange")
    yield from esperar_panel()
    yield 1200
    assert tocar(rechazar=True), "no encontré Cancelar"
    yield 2000
    _plegada_limpia(caso, "Cancelar una Brida de arista")
    # cambiar una medida de algo anterior (el espesor de la brida base) y recalcular
    base = sm.sheet_base(caso.body)
    base.Thickness = 3
    doc.recompute()
    yield 1500
    _plegada_limpia(caso, "espesor 3 y recalcular")
    # dos archivos: recalcular la chapa con OTRO documento al frente
    otro = FreeCAD.newDocument("OtroArchivo")
    yield 800
    FreeCAD.setActiveDocument(otro.Name)
    base.Thickness = 2
    doc.recompute()
    yield 1500
    assert not [o.Name for o in otro.Objects], "los croquis del desarrollo cayeron en el otro archivo"
    _plegada_limpia(caso, "recalcular con otro archivo al frente")
    FreeCAD.closeDocument(otro.Name)
    yield 800
    # guardar, cerrar y abrir: sigue todo oculto y sin quedar modificado
    import os
    from _base import carpeta_temporal
    ruta = os.path.join(carpeta_temporal(), "lineas_plegado.FCStd")
    doc.saveAs(ruta)
    cuerpo = caso.body.Name
    FreeCAD.closeDocument(doc.Name)
    yield 1000
    doc = FreeCAD.openDocument(ruta)
    yield 2500
    caso.doc, caso.body = doc, doc.getObject(cuerpo)
    _plegada_limpia(caso, "guardar, cerrar y abrir")
    assert not getattr(FreeCADGui.getDocument(doc.Name), "Modified", False), "al abrir quedó modificado"
    sm.sheet_base(caso.body).Thickness = 2.5  # el abierto, recalculado: el enganche también actúa
    doc.recompute()
    yield 1500
    _plegada_limpia(caso, "abierto, espesor 2,5 y recalcular")
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", caso.body)
    flat = sheet_panels.toggle_flat()
    yield 1500
    _desplegada(flat, caso, "abierto: Aplanar")
    sheet_panels.toggle_flat()
    yield 1000
    _plegada_limpia(caso, "abierto: aplanar ida y vuelta")


from _base import ejecutar  # noqa: E402
ejecutar(globals())
