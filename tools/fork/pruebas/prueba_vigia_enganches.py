# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Prueba vigía (fase 6, paso 2): ningún enganche nuevo al funcionamiento interno de FreeCAD entra sin su
chequeo de compatibilidad. Busca en swui/ clases de la interfaz de FreeCAD ("Gui::TreeWidget"...), módulos
internos de otros bancos (UtilsAssembly, SheetMetalCmd...), reemplazos de funciones de FreeCAD y preferencias de
FreeCAD (vigia_comun.py) y las compara con datos/vigia_enganches.json:
- una señal nueva sin anotar FALLA: pasarla a swui/fork/fc_internals.py con su chequeo (compat_check.register) y
  anotarla en "con_chequeo", o, si de verdad no se puede todavía, en "deuda" (paso 3 de la fase 6);
- una anotada que ya no está FALLA (sacarla de la lista: así la deuda solo baja);
- una de "con_chequeo" cuya clave no está registrada en el código FALLA.
El módulo único (fork/fc_internals.py) también se anota: cada búsqueda suya, con la clave de su chequeo."""

import vigia_comun as v  # noqa: E402


def prueba():
    hallado = v.escanear()
    errores = [s for s in hallado.get("x", []) if s.startswith("error:")]
    for mod, ss in hallado.items():
        errores += ["%s %s" % (mod, s) for s in ss if s.startswith("error:")]
    assert not errores, "no se pudo leer: %s" % errores
    datos = v.leer_datos()
    nuevas, sobrantes, sin_clave = v.comparar(hallado, datos)
    assert not nuevas, ("enganches internos nuevos sin chequeo (pasarlos a fc_internals con compat_check.register, "
                        "ver vigia_comun.py):\n  " + "\n  ".join(nuevas))
    assert not sobrantes, "ya no están, sacarlos de datos/vigia_enganches.json:\n  " + "\n  ".join(sobrantes)
    assert not sin_clave, "anotados con un chequeo que no está registrado:\n  " + "\n  ".join(sin_clave)
    unico = set(hallado.get(v.UNICO, []))
    assert unico and unico <= set(datos["con_chequeo"].get(v.UNICO, {})), "fc_internals tiene señales sin chequeo"
    # la vigía tiene que ver lo que tiene que ver (si el escáner se rompe, no puede dar BIEN vacío)
    for mod, senal in (("fork/mate_refs.py", "reemplaza:JointObject.Joint.execute"),
                       ("sketch_edit.py", "reemplaza:FreeCADGui.activateWorkbench"),
                       ("fork/fc_internals.py", "clase:Gui::TaskView::TaskPanel"),
                       ("fork/sheet_panels.py", "import:SheetMetalCmd")):
        assert senal in hallado.get(mod, []), "el escáner no ve %s en %s" % (senal, mod)
    muestra = v.senales('x = "PartDesign::Pad"\ny = "App::Link"\nimport FreeCAD\nFreeCAD.Console.PrintLog("a")\n'
                        'p = "User parameter:BaseApp/Preferences/Mod/SWUI"\n')
    assert not muestra, "falsas alarmas con tipos de objeto o preferencias propias: %s" % muestra
    trampa = v.senales('import FreeCADGui as G\nG.runCommand = None\nc = "Gui::View3DInventor"\n'
                       'q = "User parameter:BaseApp/Preferences/View"\nfrom Show import TempoVis\n')
    for s in ("reemplaza:G.runCommand", "clase:Gui::View3DInventor", "pref:User parameter:BaseApp/Preferences/View",
              "import:Show"):
        assert s in trampa, "el escáner no ve %s en %s" % (s, sorted(trampa))
    # escritos de otra forma (revisión del 5/12): setattr sobre un atributo, alias armado después, resultado de una
    # llamada, __import__ por nombre, sys.modules, nombres sueltos de piezas internas
    trampa2 = v.senales('import sys\nimport FreeCADGui\nimport FreeCAD\nH = FreeCADGui\nH.activateWorkbench = 1\n'
                        'setattr(FreeCADGui.Control, "showDialog", 2)\nFreeCADGui.getMainWindow().foo = 3\n'
                        'm = __import__("SheetMetalCmd")\nsys.modules["Show"] = 4\nn = "TaskEditControl"\n'
                        'FreeCAD.ActiveDocument.Label = "x"\n')
    for s in ("reemplaza:H.activateWorkbench", "reemplaza:FreeCADGui.Control.showDialog",
              "reemplaza:FreeCADGui.getMainWindow().foo", "import:SheetMetalCmd", "reemplaza:sys.modules['Show']",
              "nombre:TaskEditControl"):
        assert s in trampa2, "el escáner no ve %s en %s" % (s, sorted(trampa2))
    assert not any("Label" in s for s in trampa2), "falsa alarma con una propiedad pública: %s" % sorted(trampa2)
    # una constante CHECK sin register() no cuenta como chequeo registrado
    assert "panel_tareas" in v.claves_registradas() and "accept_t" not in v.claves_registradas()
    # un uso más de una señal ya anotada en la deuda es un enganche nuevo; uno menos pide bajar la cuenta
    assert v.senales_contadas('a = "Gui::TreeWidget"\nb = "Gui::TreeWidget"\n')["clase:Gui::TreeWidget"] == 2
    nuevas, sobrantes, _k = v.comparar({"x.py": {"clase:Gui::Algo": 2}},
                                       {"con_chequeo": {}, "deuda": {"x.py": {"clase:Gui::Algo": 1}}})
    assert nuevas and not sobrantes, "no vio el segundo uso de una señal de la deuda: %s %s" % (nuevas, sobrantes)
    nuevas, sobrantes, _k = v.comparar({"x.py": {"clase:Gui::Algo": 1}},
                                       {"con_chequeo": {}, "deuda": {"x.py": {"clase:Gui::Algo": 2}}})
    assert sobrantes and not nuevas, "no pidió bajar la cuenta de la deuda: %s %s" % (nuevas, sobrantes)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
