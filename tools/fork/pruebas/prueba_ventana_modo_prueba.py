# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Modo de prueba (fase 6, paso 4) con la ventana, como lo usa el usuario, con pruebas chicas de mentira (una
rápida que pasa, una con ventana que falla) en vez de la lista entera:
1) empieza sin preguntar (desde el aviso de versión): en la barra de estado "Probando FreeWorks ... 1 de 2" con
   Cancelar; el FreeCAD de prueba nunca queda al frente (otro escritorio); al terminar sale UNA ventana con el
   resultado: el giro SW "apagada", y queda apagado (enabled False, guardado para esta versión); la barra se va;
2) "Prender todo de nuevo" lo prende y borra lo guardado;
3) Cancelar a mitad: el FreeCAD de prueba se corta (su proceso ya no está), no se guarda nada y lo dice la barra;
4) desde el menú pregunta antes (tiempo y memoria); con Cancelar no empieza nada;
5) el aviso de una versión no probada tiene el botón "Probar ahora", que empieza la prueba sin volver a preguntar.
Sin errores en el Informe."""
TIPO = "completa"

import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402

PASA = '''QUE = "pasa"


def prueba():
    pass


from _base import ejecutar  # noqa: E402
ejecutar(globals())
'''
FALLA = '''QUE = "falla"
TIPO = "completa"


def prueba():
    raise AssertionError("giro simulado que no funciona")


from _base import ejecutar  # noqa: E402
ejecutar(globals())
'''
TARDA = '''QUE = "tarda"


def prueba():
    import time
    time.sleep(240)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
'''


def _carpeta():
    from swui.fork import modo_prueba as mp
    d = tempfile.mkdtemp(prefix="fw_modo_falsas_")
    for f in ("_lanzar.py", "_base.py"):
        shutil.copy(os.path.join(mp.TESTS_DIR, f), d)
    for nombre, texto in (("prueba_safe_ops", PASA), ("prueba_ventana_giro_como_sw", FALLA),
                          ("prueba_transaccion_vacia", TARDA)):
        with open(os.path.join(d, nombre + ".py"), "w", encoding="utf-8") as fh:
            fh.write(texto)
    return d


def _vivo(pid):
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
    if not h:
        return False
    try:
        return k32.WaitForSingleObject(h, 0) != 0
    finally:
        k32.CloseHandle(h)


def _al_frente():
    import ctypes
    u32 = ctypes.windll.user32
    p = ctypes.c_ulong()
    u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), ctypes.byref(p))
    return p.value


def _visibles(nombre):
    from swui.compat import QtWidgets
    return [w for w in QtWidgets.QApplication.allWidgets() if w.objectName() == nombre and w.isVisible()]


def prueba():
    import FreeCADGui
    from reglas_paneles import informe_largo, mensajes_nuevos
    from swui.compat import QtCore, QtWidgets
    from swui.fork import compat_check as cc
    from swui.fork import modo_prueba as mp

    for _i in range(80):
        if cc.startup_ms() is not None:
            break
        yield 250
    desde = informe_largo()
    params = cc._params()
    guardado = params.GetString(cc._results_param(), "")
    cc.clear_test_results()
    carpeta = _carpeta()
    hijos, frente = set(), set()
    try:
        # 1) corrida entera
        assert cc.enabled("navegacion_sw")
        run = mp.start_with_gui(ask=False, tests=["prueba_safe_ops", "prueba_ventana_giro_como_sw"],
                                tests_dir=carpeta)
        assert run is not None and mp.running()
        textos = []
        for _i in range(400):
            if run.current_pid:
                hijos.add(run.current_pid)
            frente.add(_al_frente())
            est = _visibles("SWUI_ModoPruebaTexto")
            if est:
                textos.append(est[0].text())
            if _visibles("SWUI_ModoPruebaResultado"):
                break
            yield 300
        assert _visibles("SWUI_ModoPruebaResultado"), "no salió el resultado; barra: %s" % textos[-3:]
        traza("  barra: %s" % sorted(set(textos)))
        assert any("1 de 2" in t for t in textos) and any("2 de 2" in t for t in textos), set(textos)
        assert hijos and not (hijos & frente), "un FreeCAD de prueba quedó al frente: %s %s" % (hijos, frente)
        assert not _visibles("SWUI_ModoPruebaEstado"), "la barra de progreso quedó"
        assert not cc.enabled("navegacion_sw"), "el giro SW no quedó apagado"
        assert "navegacion_sw" in (cc.stored_test_results() or {}).get("fallas", {}), cc.stored_test_results()
        tabla = _visibles("SWUI_ModoPruebaTabla")[0]
        filas = {tabla.topLevelItem(i).text(0): tabla.topLevelItem(i).text(1) for i in range(tabla.topLevelItemCount())}
        giro = cc.entry("navegacion_sw")["label"]
        assert filas.get(giro) == "apagada", filas
        assert filas.get(cc.entry("deshacer")["label"]) == "funciona", filas
        assert all(not _vivo(p) for p in hijos), "quedó un FreeCAD de prueba vivo"
        # 2) prender todo de nuevo
        boton = _visibles("SWUI_ModoPruebaPrender")[0]
        boton.click()
        yield 300
        assert cc.enabled("navegacion_sw") and cc.stored_test_results() is None
        _visibles("SWUI_ModoPruebaResultado")[0].close()
        yield 300

        # 3) cancelar a mitad
        run = mp.start_with_gui(ask=False, tests=["prueba_transaccion_vacia"], tests_dir=carpeta)
        pid = None
        for _i in range(100):
            pid = run.current_pid or pid
            if pid and _vivo(pid):
                break
            yield 200
        assert pid and _vivo(pid), "no arrancó el FreeCAD de prueba"
        yield 1500
        _visibles("SWUI_ModoPruebaCancelar")[0].click()
        for _i in range(100):
            if run.done and not mp.running():
                break
            yield 200
        yield 800
        assert run.done and run.data["cancelada"], run.data
        assert not _vivo(pid), "el FreeCAD de prueba siguió vivo después de Cancelar"
        assert cc.stored_test_results() is None, "guardó algo al cancelar"
        msg = FreeCADGui.getMainWindow().statusBar().currentMessage()
        assert "cancelada" in msg, msg
        assert not _visibles("SWUI_ModoPruebaResultado"), "salió el resultado al cancelar"

        # 4) desde el menú pregunta; con Cancelar no empieza nada
        vistos = []

        def responder():
            d = QtWidgets.QApplication.activeModalWidget()
            if d is not None and d.objectName() == "SWUI_ModoPruebaPregunta":
                vistos.append(d.text())
                [b for b in d.buttons() if b.text() == "Cancelar"][0].click()
            else:
                QtCore.QTimer.singleShot(200, responder)
        QtCore.QTimer.singleShot(300, responder)
        assert mp.start_with_gui(ask=True, tests=["prueba_safe_ops"], tests_dir=carpeta) is None
        assert vistos and "15 minutos" in vistos[0] and "memoria" in vistos[0], vistos
        assert not mp.running()

        # 5) el botón del aviso de versión
        llamadas = []
        orig = mp.start_with_gui
        mp.start_with_gui = lambda ask=True, **kw: llamadas.append(ask)
        try:
            cc._show_notice("Aviso\n\n" + cc.TEST_MODE_QUESTION, True, "FreeWorks: versión de FreeCAD no probada")
            yield 300
            caja = _visibles("SWUI_CompatNotice")[-1]
            nombres = [b.text() for b in caja.buttons()]
            assert cc.TEST_MODE_BUTTON in nombres and "Más tarde" in nombres, nombres
            [b for b in caja.buttons() if b.text() == cc.TEST_MODE_BUTTON][0].click()
            yield 500
            assert llamadas == [False], llamadas
        finally:
            mp.start_with_gui = orig
        malos = mensajes_nuevos(desde)
        assert not malos, "errores en el Informe:\n%s" % "\n".join(malos)
    finally:
        r = mp.current()
        if r is not None and not r.done:
            r.cancel()
        cc.clear_test_results()
        if guardado:
            params.SetString(cc._results_param(), guardado)
            cc.lock_results(cc.stored_test_results())
        shutil.rmtree(carpeta, ignore_errors=True)
        FreeCAD.Console.PrintLog("prueba modo: fin\n")


from _base import ejecutar  # noqa: E402
ejecutar(globals())
