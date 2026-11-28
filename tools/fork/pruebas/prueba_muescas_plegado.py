# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Muescas de plegado en el DXF (pedido del usuario: plegadora sin control numérico; decidido el 01/11, hecho el
29/11). `sheet_metal.bend_notches` pone, en cada punta de cada línea de plegado que termina sobre una recta del
contorno, una V de 2 de abertura (medida a través de la línea de plegado) sobre ese borde y la punta 2 hacia
adentro, justo sobre la línea; en la capa CONTORNO. Tiene que pasar:
1) rectángulo con un plegado de lado a lado: dos V, el contorno sigue cerrado, la punta de cada V sobre la línea
   de plegado a 2 del borde y la abertura de 2;
2) borde a 45° (esquina a inglete): la abertura sigue siendo de 2 a través de la línea de plegado y las dos
   esquinas de la V quedan sobre ese borde;
3) línea de plegado que termina adentro de la chapa, en una esquina del contorno o sobre un arco: aviso y esa
   punta queda sin muesca (lo demás igual);
4) la casilla: apagada por defecto, `set_notches` la prende y la apaga (queda guardada)."""

import math  # noqa: E402

import FreeCAD  # noqa: E402


def _contorno_cerrado(ents, capa):
    """Cada punta del contorno la comparten exactamente dos rectas (contorno cerrado, sin cabos sueltos)."""
    cuenta = {}
    for e in ents:
        if e[0] == "LINE" and e[1] == capa:
            for p in ((e[2], e[3]), (e[4], e[5])):
                k = (round(p[0], 6), round(p[1], 6))
                cuenta[k] = cuenta.get(k, 0) + 1
    return all(n == 2 for n in cuenta.values()), cuenta


def _rect(x0, y0, x1, y1, capa):
    return [("LINE", capa, x0, y0, x1, y0), ("LINE", capa, x1, y0, x1, y1),
            ("LINE", capa, x1, y1, x0, y1), ("LINE", capa, x0, y1, x0, y0)]


def prueba():
    from swui.fork import sheet_metal as sm
    C, P = sm.OUTLINE_LAYER, sm.BEND_LAYER
    # 1) rectángulo 100 x 50 con un plegado en x = 30
    ents = _rect(0, 0, 100, 50, C) + [("LINE", P, 30, 0, 30, 50)]
    nuevo, avisos = sm.bend_notches(ents)
    assert not avisos, avisos
    lineas = [e for e in nuevo if e[1] == C]
    assert len(lineas) == 4 + 2 * 3, "tendría que sumar 3 rectas por muesca: %d" % len(lineas)
    ok, cuenta = _contorno_cerrado(nuevo, C)
    assert ok, "el contorno quedó abierto: %s" % [k for k, n in cuenta.items() if n != 2]
    for tip in ((30.0, 2.0), (30.0, 48.0)):
        assert any(abs(e[4] - tip[0]) < 1e-9 and abs(e[5] - tip[1]) < 1e-9 for e in lineas), "falta la punta %s" % (tip,)
    for p in ((29.0, 0.0), (31.0, 0.0), (29.0, 50.0), (31.0, 50.0)):
        assert (round(p[0], 6), round(p[1], 6)) in cuenta, "falta la esquina de la V %s" % (p,)
    assert [e for e in nuevo if e[1] == P] == [("LINE", P, 30, 0, 30, 50)], "la línea de plegado no se toca"

    # 2) borde a 45°: plegado horizontal y = 10 que termina en el borde x + y = 20 (punta en (10, 10))
    ents = [("LINE", C, 20, 0, 100, 0), ("LINE", C, 100, 0, 100, 40), ("LINE", C, 100, 40, 0, 40),
            ("LINE", C, 0, 40, 0, 20), ("LINE", C, 0, 20, 20, 0), ("LINE", P, 10, 10, 100, 10)]
    nuevo, avisos = sm.bend_notches(ents)
    assert not avisos, "las dos puntas llevan muesca: %s" % avisos
    ok, cuenta = _contorno_cerrado(nuevo, C)
    assert ok, "contorno abierto en el borde a 45°"
    esquinas = [k for k in cuenta if abs(k[0] + k[1] - 20) < 1e-6 and k not in ((0, 20), (20, 0))]
    assert len(esquinas) == 2, "las dos esquinas de la V tienen que estar sobre el borde a 45°: %s" % esquinas
    ancho = abs(esquinas[0][1] - esquinas[1][1])  # a través de la línea de plegado (horizontal) = en Y
    assert abs(ancho - sm.NOTCH_WIDTH) < 1e-6, "abertura a través del plegado %.4f, tiene que ser 2" % ancho
    assert (12.0, 10.0) in cuenta, "la punta de la V tiene que estar sobre la línea, 2 hacia adentro"

    # 3) termina adentro, en una esquina y sobre un arco
    ents = _rect(0, 0, 100, 50, C) + [("LINE", P, 30, 5, 30, 50)]
    nuevo, avisos = sm.bend_notches(ents)
    assert any("adentro" in a for a in avisos) and len(avisos) == 1, avisos
    assert len([e for e in nuevo if e[1] == C]) == 4 + 3, "solo la punta de arriba lleva muesca"
    ents = _rect(0, 0, 100, 50, C) + [("LINE", P, 0, 0, 0, 50)]
    _n, avisos = sm.bend_notches(ents)
    assert len(avisos) == 2 and all("esquina" in a or "a lo largo" in a for a in avisos), avisos
    ents = [("LINE", C, 0, 0, 100, 0), ("LINE", C, 100, 0, 100, 50), ("LINE", C, 100, 50, 0, 50),
            ("ARC", C, 0, 25, 25, 90, 270), ("LINE", P, -25, 25, 100, 25)]
    _n, avisos = sm.bend_notches(ents)
    assert any("arco" in a for a in avisos), avisos
    # borde casi a lo largo del plegado (unos 10°): sin muesca, con su aviso (no el de la esquina)
    ents = _rect(0, 0, 100, 50, C) + [("LINE", P, 10, 0, 100, 17)]  # sale del borde de abajo a ~10°
    nuevo, avisos = sm.bend_notches(ents)
    assert len(avisos) == 1 and "a lo largo" in avisos[0], avisos
    assert len([e for e in nuevo if e[1] == C]) == 4 + 3, "la otra punta (borde derecho) sí lleva muesca"
    # agujero redondo que pasa justo por la punta, fuera del tramo de un arco: "adentro", no "arco"
    ents = _rect(0, 0, 100, 50, C) + [("ARC", C, 30, 10, 5, 90, 180), ("LINE", P, 30, 5, 30, 50)]
    _n, avisos = sm.bend_notches(ents)
    assert len(avisos) == 1 and "adentro" in avisos[0], "la punta (30; 5) no está en el tramo del arco: %s" % avisos

    # 4) la casilla
    params = FreeCAD.ParamGet(sm.PREFS)
    antes = params.GetBool(sm.NOTCH_PREF, False)
    try:
        params.RemBool(sm.NOTCH_PREF)
        assert sm.notches_enabled() is False, "tiene que estar apagada por defecto"
        sm.set_notches(True)
        assert sm.notches_enabled() is True
        sm.set_notches(False)
        assert sm.notches_enabled() is False
    finally:
        sm.set_notches(antes)
    assert math.isclose(sm.NOTCH_DEPTH, 2.0) and math.isclose(sm.NOTCH_WIDTH, 2.0)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
