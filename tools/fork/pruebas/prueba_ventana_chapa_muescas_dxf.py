# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Con la ventana: Exportar DXF de una chapa real (placa con una Brida de arista) con la casilla "Muescas de
plegado" prendida escribe, en cada punta de cada línea de plegado, una V de 2 x 2 en la capa CONTORNO con la
punta sobre la línea; apagada (como viene), el DXF sale como antes, sin muescas. Exportar sigue sin cambiar la
pieza (sin desarrollo agregado ni pasos de deshacer). La casilla está en la pestaña Chapa y queda como estaba."""
TIPO = "completa"

import math  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402

import FreeCAD  # noqa: E402

from _base import con_avisos  # noqa: E402
from casos_grupo3 import BridaArista, correr_cinta  # noqa: E402
from reglas_paneles import esperar_panel, tocar  # noqa: E402


def _leer(ruta):
    """Entidades (tipo, capa, coordenadas) de un DXF R12 escrito por FreeWorks."""
    L = [x.strip() for x in open(ruta, encoding="ascii")]
    ents, cur = [], None
    for c, v in zip(L[0::2], L[1::2]):
        if c == "0":
            if cur:
                ents.append(cur)
            cur = {"t": v}
        elif cur is not None:
            cur[c] = v
    ents.append(cur)
    return [e for e in ents if e and e["t"] in ("LINE", "ARC", "CIRCLE")]


def _celeste(boton):
    """Parte del botón (dibujado de verdad, con grab) pintada del celeste de "prendido" (#cfe3f6)."""
    img = boton.grab().toImage()
    total = hits = 0
    for x in range(0, img.width(), 2):
        for y in range(0, img.height(), 2):
            c = img.pixelColor(x, y)
            total += 1
            if abs(c.red() - 0xCF) < 10 and abs(c.green() - 0xE3) < 10 and abs(c.blue() - 0xF6) < 10:
                hits += 1
    return hits / float(total or 1)


def prueba():
    import FreeCADGui
    from swui.fork import sheet_metal as sm
    from swui.fork import sheet_panels, sheet_tab
    assert any(c[0] == "SWUI_SMBendNotches" for g in sheet_tab.GROUPS for c in g), "falta la casilla en la pestaña Chapa"
    assert "SWUI_SMBendNotches" in FreeCADGui.listCommands(), "la casilla no está registrada"
    antes = sm.notches_enabled()
    doc = FreeCAD.newDocument("ChapaMuescas")
    caso = BridaArista()
    yield from caso.preparar(doc)
    doc = caso.doc
    carpeta = tempfile.mkdtemp()
    doc.saveAs(os.path.join(carpeta, "chapa.FCStd"))
    yield 500
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(caso.body.Tip, caso.aristas()[0])
    correr_cinta("SWUI_SMEdgeFlange")
    yield from esperar_panel()
    yield 800
    assert tocar(), "no encontré Aceptar"
    yield 2500
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", caso.body)
    try:
        # la casilla, como la usa el usuario: el botón de la pestaña Chapa (corre el comando con runCommand)
        sm.set_notches(False)
        boton = None
        try:
            from swui import ribbon
            boton = ribbon._buttons.get("SWUI_SMBendNotches")
        except Exception:
            pass
        for esperado in (True, False):
            if boton is not None:
                boton.click()
            else:
                FreeCADGui.runCommand("SWUI_SMBendNotches")
            yield 400
            assert sm.notches_enabled() is esperado, "el botón tendría que dejar la casilla en %s" % esperado
            if boton is not None:
                assert boton.isCheckable() and boton.isChecked() is esperado, \
                    "el botón no muestra el estado (%s)" % boton.isChecked()
                # #132: que se VEA distinto (antes el estado cambiaba pero el botón se dibujaba igual)
                celeste = _celeste(boton)
                if esperado:
                    assert celeste > 0.3, "prendido, el botón no se ve celeste (%.0f %%)" % (celeste * 100)
                else:
                    assert celeste < 0.05, "apagado, el botón sigue celeste (%.0f %%)" % (celeste * 100)
        resultados = {}
        for prendida in (False, True):
            if sm.notches_enabled() != prendida:
                FreeCADGui.runCommand("SWUI_SMBendNotches")
                yield 300
            assert sm.notches_enabled() is prendida
            pasos = doc.UndoCount
            ruta, avisos = con_avisos(sheet_panels.export_dxf)
            yield 1200
            assert ruta and os.path.exists(ruta), "no escribió el DXF"
            # #133: con la barra de estado oculta (como la tiene el usuario) el aviso es un mensaje con Aceptar,
            # con el archivo y si lleva muescas
            assert len(avisos) == 1, "tendría que salir un solo aviso: %r" % avisos
            assert os.path.basename(ruta) in avisos[0], "el aviso no dice el archivo: %r" % avisos[0]
            nota = "con muescas de plegado" if prendida else "sin muescas de plegado"
            assert nota in avisos[0], "el aviso no dice %r: %r" % (nota, avisos[0])
            assert sm.flat_of(caso.body) is None and doc.UndoCount == pasos, "exportar cambió la pieza"
            resultados[prendida] = _leer(ruta)
            os.remove(ruta)
        sin, con = resultados[False], resultados[True]
        pleg = [e for e in con if e["8"] == sm.BEND_LAYER]
        assert pleg, "el DXF no tiene líneas de plegado"
        cont_sin = [e for e in sin if e["8"] == sm.OUTLINE_LAYER]
        cont_con = [e for e in con if e["8"] == sm.OUTLINE_LAYER]
        assert len(cont_con) == len(cont_sin) + 3 * 2 * len(pleg), \
            "con muescas tendría que sumar 3 rectas por punta: %d -> %d (%d plegados)" % (
                len(cont_sin), len(cont_con), len(pleg))
        puntas = {(round(float(e["11"]), 3), round(float(e["21"]), 3)) for e in cont_con if e["t"] == "LINE"}
        puntas |= {(round(float(e["10"]), 3), round(float(e["20"]), 3)) for e in cont_con if e["t"] == "LINE"}
        for e in pleg:
            a = (float(e["10"]), float(e["20"]))
            b = (float(e["11"]), float(e["21"]))
            n = math.hypot(b[0] - a[0], b[1] - a[1])
            d = ((b[0] - a[0]) / n, (b[1] - a[1]) / n)
            for p, s in ((a, 1), (b, -1)):
                tip = (round(p[0] + s * d[0] * sm.NOTCH_DEPTH, 3), round(p[1] + s * d[1] * sm.NOTCH_DEPTH, 3))
                assert tip in puntas, "falta la punta de la V en %s (plegado %s -> %s)" % (tip, a, b)
    finally:
        sm.set_notches(antes)
    assert sm.notches_enabled() == antes


from _base import ejecutar  # noqa: E402
ejecutar(globals())
