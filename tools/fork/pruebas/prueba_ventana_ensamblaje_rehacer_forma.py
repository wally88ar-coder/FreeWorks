# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """#137 (límite conocido): el caso que encontró el mono de ensamblaje ('otra herramienta abierta'), guardado en la
base de ejemplos de Hypothesis de esta PC. Un Taladro de ensamblaje deja un agujero en el Bloque; una Tangente sobre
ese agujero corre el Bloque y el agujero desaparece; Ctrl+Z vuelve bien. Tendría que pasar: Ctrl+Y deja TODO como
al aceptar, también la forma del objeto Ensamblaje. Hoy los componentes vuelven bien, pero la forma del Ensamblaje
leída por sus subobjetos (Part.getShape(Ensamblaje, 'Body001.')) sigue con el agujero aunque el Cuerpo, su punta y
el vínculo ya den sin agujero, recalculando todo y limpiando Part.clearShapeCache() (medido el 29/11 a la noche):
queda en algo interno de FreeCAD. En otra PC (sin la base de ejemplos) el caso no se repite y la prueba da
ARREGLADO?: es eso, no un arreglo."""
TIPO = "completa"
CONOCIDO = "#137"
ESPERA = "Assembly cambió (medida)"

import os  # noqa: E402

os.environ.setdefault("FW_CASO", "otra")
os.environ.setdefault("FW_ACHICAR", "0")
os.environ.setdefault("FW_CASOS_AZAR", "3")
os.environ.setdefault("FW_LARGO_MONO", "15")

from mono_comun import correr_reglas  # noqa: E402
from mono_entornos import Ensamblaje  # noqa: E402


def prueba():
    correr_reglas(Ensamblaje)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
