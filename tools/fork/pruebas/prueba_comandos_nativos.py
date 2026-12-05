# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Comandos nativos de FreeCAD que usa FreeWorks (fase 6, paso 2): todo nombre de comando de FreeCAD que aparece
en el código (cinta, menús, clic derecho, atajos: "Std_Placement", "Sketcher_Symmetry"...) existe en FreeCAD 1.1.4
(datos/comandos_1.1.4.txt, lista sacada de 1.1.4 con la sonda p_comandos), salvo los que no existen A PROPÓSITO
(vigia_comun.PROPOSITO, cada uno con su motivo). Un nombre mal escrito o un comando que no está FALLA. La misma comparación
con el FreeCAD que corre va en prueba_ventana_compat_1_1_4 (y en 26.3, en la mesa de prueba)."""

import os  # noqa: E402

import vigia_comun as v  # noqa: E402



def prueba():
    with open(v.COMANDOS_11, encoding="utf-8") as fh:
        hay = set(fh.read().split())
    assert len(hay) > 500 and "Std_Placement" in hay, "la lista de comandos de 1.1.4 está vacía o rota"
    nombrados = v.comandos_nombrados()
    assert len(nombrados) > 150 and "Sketcher_Symmetry" in nombrados, "el escáner de comandos no ve nada"
    faltan = ["%s (%s)" % (c, ", ".join(m)) for c, m in sorted(nombrados.items())
              if c not in hay and c not in v.PROPOSITO]
    assert not faltan, "comandos que no existen en FreeCAD 1.1.4 (¿mal escritos?):\n  " + "\n  ".join(faltan)
    sobran = [c for c in v.PROPOSITO if c not in nombrados or c in hay]
    assert not sobran, "sacar de PROPOSITO (ya no se usan o ya existen): %s" % sobran
    assert os.path.basename(v.COMANDOS_11) == "comandos_1.1.4.txt"


from _base import ejecutar  # noqa: E402
ejecutar(globals())
