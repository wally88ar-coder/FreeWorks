# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#121 (medido el 23/11 en un gabinete de 11 Cuerpos de chapa): una pieza de varios Cuerpos dentro de la Parte
'Pieza' que arma FreeWorks al insertarla, con el ensamblaje abierto, quedaba 'modificada' justo después de
guardar (los Cuerpos en Touched): al cerrar preguntaba si guardar aunque recién se había guardado.
Tiene que pasar: recalcular y guardar la pieza deja todo sin modificar (ningún objeto Touched, la pestaña sin '*'),
con Cuerpos de Part Design y de chapa, con material, con el ensamblaje abierto; y lo mismo al guardar el
ensamblaje y otra vez la pieza."""
TIPO = "completa"

import os  # noqa: E402

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402


def _tocados(doc):
    return sorted(o.Label for o in doc.Objects if "Touched" in (o.State or []))


def _limpio(doc, que):
    import FreeCADGui
    bombear(800)
    tocados = _tocados(doc)
    marca = getattr(FreeCADGui.getDocument(doc.Name), "Modified", False)
    traza("  %s: tocados %s, documento %s, ventana modificada %s" % (que, tocados, doc.isTouched(), marca))
    assert not tocados and not doc.isTouched(), "%s: quedaron modificados %s (#121)" % (que, tocados)
    assert not marca, "%s: la pestaña quedó como modificada (#121)" % que


def prueba():
    import FreeCADGui
    from casos_ensamblaje import carpeta_temporal
    from casos_grupo3 import BridaArista
    from swui import assembly_drop
    from swui.fork import material, part_container
    carpeta = carpeta_temporal()
    pieza = FreeCAD.newDocument("Gabinete")
    # dos Cuerpos de Part Design y uno de chapa (como el gabinete del caso real)
    for i, nombre in enumerate(("Fondo", "Lateral")):
        body = pieza.addObject("PartDesign::Body", nombre)
        caja = body.newObject("PartDesign::AdditiveBox", "Caja%d" % i)
        caja.Length, caja.Width, caja.Height = 50, 40, 2
        body.Placement.Base = FreeCAD.Vector(0, 0, 60 * i)
    pieza.recompute()
    chapa = BridaArista()  # su preparar arma un Cuerpo de chapa con Brida base, por su panel
    yield from chapa.preparar(pieza)
    pieza.recompute()
    yield 800
    cuerpos = part_container.bodies(pieza)
    traza("  cuerpos: %s" % [b.Label for b in cuerpos])
    acero = [m for m in material.all_materials() if "Steel" in m["name"] or "Acero" in m["name"]]
    if acero:
        material.assign(cuerpos, acero[0])
        traza("  material: %s" % acero[0]["name"])
    pieza.recompute()
    ruta = os.path.join(carpeta, "Gabinete.FCStd")
    pieza.saveAs(ruta)
    yield 500
    asm_doc = FreeCAD.newDocument("Buzon")
    asm = asm_doc.addObject("Assembly::AssemblyObject", "Assembly")
    asm.Type = "Assembly"
    asm.newObject("Assembly::JointGroup", "Joints")
    asm_doc.recompute()
    asm_doc.saveAs(os.path.join(carpeta, "Buzon.FCStd"))
    comps = assembly_drop.insert_files(asm, [ruta])
    asm_doc.recompute()
    yield 1500
    traza("  componentes: %s; contenedor: %s" % ([c.Label for c in comps], part_container.container(pieza)))
    asm_doc.save()
    yield 500
    for vuelta in (1, 2):
        pieza.recompute()
        traza("  %d) antes de guardar: tocados %s" % (vuelta, _tocados(pieza)))
        FreeCADGui.getDocument(pieza.Name).save()  # como Ctrl+S (doc.save() no limpia la pestaña)
        traza("  %d) recién guardado: tocados %s" % (vuelta, _tocados(pieza)))
        _limpio(pieza, "%d) recalcular y guardar la pieza" % vuelta)
        FreeCADGui.getDocument(asm_doc.Name).save()
        bombear(500)
        _limpio(pieza, "%d) guardar el ensamblaje" % vuelta)
    # 3) el material falta en la biblioteca (archivo de otra PC; revisión del 29/11): tampoco queda modificado.
    # FreeCAD recuerda un material borrado hasta reiniciar: se simula que la biblioteca no lo encuentra
    if acero:
        original = material.get_material
        uid = acero[0]["uuid"]
        material.get_material = lambda u, _o=original: None if u == uid else _o(u)
        try:
            pieza.recompute()
            FreeCADGui.getDocument(pieza.Name).save()
            _limpio(pieza, "3) material que falta en la biblioteca")
            info, origen = material.material_info(cuerpos[0])
            traza("  3) material_info: %s %s" % (origen, info and info["name"]))
            assert origen == "copia" and info["uuid"] == uid, "3) sin el material, no usó la copia: %s" % origen
            _limpio(pieza, "3) después de leer el material")
        finally:
            material.get_material = original
    FreeCADGui.getDocument(pieza.Name).Modified = False
    FreeCADGui.getDocument(asm_doc.Name).Modified = False
    FreeCAD.closeDocument(asm_doc.Name)
    FreeCAD.closeDocument(pieza.Name)
    yield 300


from _base import ejecutar  # noqa: E402
ejecutar(globals())
