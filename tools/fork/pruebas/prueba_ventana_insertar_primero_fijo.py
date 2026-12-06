# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#136 (visto con el mouse el 28/11): al insertar componentes con el panel Insertar de FreeCAD salían dos avisos
en inglés: "Save Document" (el ensamblaje sin guardar) y "Ground Part?" (el primer componente). Decisión del
usuario: como SW, el primero queda fijo sin preguntar, y el de guardar, en castellano. Tiene que pasar:
1) con el ensamblaje sin guardar, elegir una pieza muestra "Guardar documento" en castellano (texto y botones
   Guardar / Cancelar); Cancelar no inserta nada;
2) guardado, la primera pieza que se inserta queda fija (relación Fijo) sin ninguna ventanita;
3) la preferencia de FreeCAD que se usa es la suya ("Always"): sin elegir, FreeWorks la pone; si alguien eligió
   "Never" en Preferencias, no se toca."""
TIPO = "completa"

import os  # noqa: E402
import tempfile  # noqa: E402

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear  # noqa: E402


class _Avisos:
    """Mira las ventanitas que aparecen y las contesta con el botón `boton` (o Aceptar)."""

    def __init__(self, boton=None):
        from PySide import QtCore
        self.vistos, self.boton = [], boton
        self.reloj = QtCore.QTimer()
        self.reloj.setInterval(150)
        self.reloj.timeout.connect(lambda: self._mirar())
        self.reloj.start()

    def _mirar(self):
        from PySide import QtWidgets
        d = QtWidgets.QApplication.activeModalWidget()
        if not isinstance(d, QtWidgets.QMessageBox):
            return
        botones = [b.text() for b in d.buttons()]
        self.vistos.append((d.windowTitle(), d.text(), botones))
        for b in d.buttons():
            if b.text().replace("&", "") == self.boton:
                b.click()
                return
        d.reject()

    def parar(self):
        self.reloj.stop()


def _renglon(panel, pieza):
    from PySide import QtCore, QtWidgets
    it = QtWidgets.QTreeWidgetItemIterator(panel.form.partList)
    while it.value():
        item = it.value()
        if item.data(0, QtCore.Qt.UserRole) == pieza:
            return item
        it += 1
    return None


def prueba():
    import CommandInsertLink
    import FreeCADGui
    from swui.fork import es_texts
    prefs = FreeCAD.ParamGet(es_texts.ASSEMBLY_PREFS)
    propias = FreeCAD.ParamGet(es_texts.SWUI_PREFS)
    antes = prefs.GetInt("GroundFirstPart", 0)
    hecho_antes = propias.GetBool(es_texts.GROUND_DONE, False)
    try:
        # 3) la preferencia
        propias.SetBool(es_texts.GROUND_DONE, False)
        prefs.SetInt("GroundFirstPart", 2)
        es_texts.ground_first_part()
        assert prefs.GetInt("GroundFirstPart", 0) == 2, "pisó el 'Never' que eligió alguien en Preferencias"
        propias.SetBool(es_texts.GROUND_DONE, False)
        prefs.SetInt("GroundFirstPart", 0)
        es_texts.ground_first_part()
        assert prefs.GetInt("GroundFirstPart", 0) == 1, "sin elegir, no quedó en 'Always' (fijar el primero)"
        # después alguien elige "Ask" (0) en Preferencias: al volver a arrancar, no se le pisa (revisión 29/11)
        prefs.SetInt("GroundFirstPart", 0)
        es_texts.ground_first_part()
        assert prefs.GetInt("GroundFirstPart", 1) == 0, "pisó el 'Ask' que eligió alguien después"
        prefs.SetInt("GroundFirstPart", 1)

        carpeta = tempfile.mkdtemp()
        pdoc = FreeCAD.newDocument("PiezaFija")
        body = pdoc.addObject("PartDesign::Body", "Body")
        caja = body.newObject("PartDesign::AdditiveBox", "Caja")
        caja.Length = caja.Width = caja.Height = 10
        pdoc.recompute()
        pdoc.saveAs(os.path.join(carpeta, "PiezaFija.FCStd"))
        doc = FreeCAD.newDocument("ConjuntoFijo")
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        asm.Type = "Assembly"
        asm.newObject("Assembly::JointGroup", "Joints")
        doc.recompute()
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.setActiveDocument(doc.Name)
        yield 800
        # como el usuario: el ensamblaje activo (el botón Insertar solo funciona así y FreeCAD fija en el activo)
        FreeCADGui.ActiveDocument.setEdit(asm)  # activo = en edición (UtilsAssembly.activeAssembly)
        yield 800
        import UtilsAssembly
        assert UtilsAssembly.activeAssembly() is asm, "la prueba no pudo activar el ensamblaje"
        panel = CommandInsertLink.TaskAssemblyInsertLink(asm, FreeCADGui.ActiveDocument.ActiveView)
        FreeCADGui.Control.showDialog(panel)
        yield 800
        item = _renglon(panel, body)
        assert item is not None, "la pieza no está en la lista del panel Insertar"

        # 1) sin guardar: el aviso en castellano; Cancelar no inserta
        avisos = _Avisos("Cancelar")
        try:
            panel.onItemClicked(item)
            bombear(400)
        finally:
            avisos.parar()
        traza("  1) avisos: %s" % avisos.vistos)
        assert len(avisos.vistos) == 1, "1) tendría que avisar una vez que hay que guardar: %s" % avisos.vistos
        titulo, texto, botones = avisos.vistos[0]
        assert titulo == "Guardar documento", "1) título en inglés: %r (#136)" % titulo
        assert "guardar" in texto and "must" not in texto, "1) texto en inglés: %r (#136)" % texto
        assert [b.replace("&", "") for b in botones] == ["Guardar", "Cancelar"], "1) botones: %s (#136)" % botones
        assert not [o for o in asm.Group if o.TypeId == "App::Link"], "1) Cancelar insertó la pieza igual"

        # 2) guardado: el primero queda fijo, sin preguntar
        doc.saveAs(os.path.join(carpeta, "ConjuntoFijo.FCStd"))
        yield 500
        avisos = _Avisos()
        try:
            panel.onItemClicked(item)
            bombear(600)
        finally:
            avisos.parar()
        traza("  2) avisos: %s" % avisos.vistos)
        assert not avisos.vistos, "2) preguntó algo al insertar el primero: %s (#136)" % avisos.vistos
        links = [o for o in asm.Group if o.TypeId == "App::Link"]
        assert len(links) == 1, "2) no insertó la pieza: %s" % [o.Name for o in asm.Group]
        panel.accept()
        FreeCADGui.Control.closeDialog()
        yield 800
        doc.recompute()
        fijos = [j for j in doc.Objects if hasattr(j, "ObjectToGround")]
        traza("  2) fijos: %s" % [(j.Label, getattr(j.ObjectToGround, "Name", None)) for j in fijos])
        assert [j.ObjectToGround for j in fijos] == [links[0]], "2) el primer componente no quedó fijo (#136)"
        FreeCAD.closeDocument(doc.Name)
        FreeCAD.closeDocument(pdoc.Name)
    finally:
        prefs.SetInt("GroundFirstPart", antes)
        propias.SetBool(es_texts.GROUND_DONE, hecho_antes)
    yield 300


from _base import ejecutar  # noqa: E402
ejecutar(globals())
