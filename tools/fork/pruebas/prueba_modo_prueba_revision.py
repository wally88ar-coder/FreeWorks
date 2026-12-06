# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Modo de prueba (fase 6, paso 4): lo que encontró la revisión del 6/12, que no vuelva.
- Si no corrió ninguna prueba (o se cayó el modo de prueba mismo), el resultado es "no se pudo probar": no se
  guarda, no apaga nada y NO prende lo que había apagado una prueba anterior.
- Una prueba que falla se corre otra vez: si la segunda da bien, la función funciona (no apaga nada por un tropiezo
  suelto); si falla otra vez, queda en falla y dice que fue la segunda vez. TIEMPO_MAXIMO y CONOCIDO_TIEMPO valen
  como en la batería; la prueba de rendimiento (mide tiempos) no está en la lista.
- La copia de la configuración queda en castellano y en mm (la del usuario no se toca).
- "Prender todo de nuevo" deja lo que dijo el chequeo propio de cada función: si su chequeo había dicho que no
  funciona, sigue apagada; un chequeo que se corre mientras está apagada por la prueba queda anotado debajo.
- Lo guardado es JSON entero aunque los detalles sean enormes.
- _lanzar.py sin FW_PRUEBA no hace nada (no corre nada ni cierra la ventana).
- chequeos_corridos es False si el recorrido de chequeos no dejó su archivo."""

import os  # noqa: E402
import runpy  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

from _base import traza  # noqa: E402

FALLA_UNA_VEZ = '''QUE = "falla la primera vez, anda la segunda"
import os
from _base import traza
MARCA = r"%s"


def prueba():
    if not os.path.exists(MARCA):
        open(MARCA, "w").close()
        raise AssertionError("tropiezo suelto")
    traza("  segunda vez: bien")


from _base import ejecutar
ejecutar(globals())
'''

FALLA_SIEMPRE = '''QUE = "falla siempre"
def prueba():
    raise AssertionError("roto de verdad")


from _base import ejecutar
ejecutar(globals())
'''


def prueba():
    from swui.fork import compat_check as cc
    from swui.fork import modo_prueba as mp

    cc._register_base()
    mp.install()
    params = cc._params()
    guardado = params.GetString(cc._results_param(), "")
    tmp = tempfile.mkdtemp(prefix="fw_revision_modo_")
    try:
        params.RemString(cc._results_param())
        cc.lock_results(None)

        # 1) "no se pudo probar": no guarda, no apaga, no prende lo de antes
        antes = mp.summarize({"prueba_ventana_giro_como_sw": {"ok": False, "error": "AssertionError: x"}})
        cc.store_test_results(antes)
        assert not cc.enabled("navegacion_sw")
        for res in ({}, {"prueba_safe_ops": {"ok": False, "sin_probar": True, "error": "no está"}},
                    {"(modo de prueba)": {"ok": False, "sin_probar": True, "error": "CreateDesktop: 5"}}):
            d = mp.summarize(res)
            assert d["sin_resultado"] and not d["fallas"], d
            cc.store_test_results(d)
            assert not cc.enabled("navegacion_sw"), "un resultado vacío prendió lo apagado por la prueba anterior"
            assert "navegacion_sw" in cc.stored_test_results()["fallas"]
            assert "NO SE PUDO PROBAR" in mp.summary_text(d)
        assert not mp.summarize({"prueba_safe_ops": {"ok": True}})["sin_resultado"]
        assert not mp.summarize({}, cancelled=True)["sin_resultado"]  # cancelada es otra cosa
        cc.clear_test_results()
        assert cc.enabled("navegacion_sw")
        traza("  sin resultado: no guarda ni prende nada")

        # 2) otra vez si falla; tiempos como la batería
        for n in ("_base.py", "_lanzar.py"):
            shutil.copy(os.path.join(mp.TESTS_DIR, n), tmp)
        with open(os.path.join(tmp, "prueba_safe_ops.py"), "w", encoding="utf-8") as fh:
            fh.write(FALLA_UNA_VEZ % os.path.join(tmp, "ya_fallo.txt").replace("\\", "/"))
        with open(os.path.join(tmp, "prueba_transaccion_vacia.py"), "w", encoding="utf-8") as fh:
            fh.write('TIEMPO_MAXIMO = 900\nCONOCIDO_TIEMPO = "#91"\n' + FALLA_SIEMPRE)
        d = mp.run_blocking(["prueba_safe_ops", "prueba_transaccion_vacia"], tmp, timeout=300)
        p = d["pruebas"]
        assert p["prueba_safe_ops"]["ok"] and p["prueba_safe_ops"]["reintentada"], p["prueba_safe_ops"]
        assert not p["prueba_transaccion_vacia"]["ok"] and p["prueba_transaccion_vacia"]["reintentada"], p
        assert "deshacer" in d["fallas"] and "(2.a vez)" in mp.summary_text(d)
        # CONOCIDO_TIEMPO vale solo para el corte por tiempo: una falla común sigue siendo falla
        assert not p["prueba_transaccion_vacia"]["conocido"], p["prueba_transaccion_vacia"]
        assert mp.test_limits(os.path.join(tmp, "prueba_transaccion_vacia.py")) == (900, "#91")
        assert mp.test_limits(os.path.join(tmp, "prueba_safe_ops.py")) == (mp.RAPID_TIMEOUT, "")
        assert mp.test_limits(os.path.join(tmp, "prueba_ventana_x.py"))[0] == mp.WINDOW_TIMEOUT
        assert (mp.RAPID_TIMEOUT, mp.WINDOW_TIMEOUT) == (240, 600)
        assert not any("rendimiento" in n for n in mp.test_list()), "una prueba que mide tiempos en la lista"
        traza("  falla suelta: la segunda vez da bien; falla de verdad: 2 veces y apaga (%d s)" % d["segundos"])

        # 3) configuración fija en la copia
        cfg = os.path.join(tmp, "user.cfg")
        with open(cfg, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0" encoding="utf-8"?>\n<FCParameters><FCParamGroup Name="Root">'
                     '<FCParamGroup Name="BaseApp"><FCParamGroup Name="Preferences"><FCParamGroup Name="General">'
                     '<FCText Name="Language">English</FCText></FCParamGroup><FCParamGroup Name="Units">'
                     '<FCInt Name="UserSchema" Value="3"/></FCParamGroup></FCParamGroup></FCParamGroup>'
                     '</FCParamGroup></FCParameters>\n')
        mp.fix_preferences(cfg)
        with open(cfg, encoding="utf-8") as fh:
            texto = fh.read()
        assert "Spanish (Argentina)" in texto and "English" not in texto, texto
        assert 'Name="UserSchema" Value="0"' in texto and 'Name="Decimals" Value="2"' in texto, texto
        traza("  copia de la configuración: castellano y mm")

        # 4) prender de nuevo deja lo del chequeo propio
        key = "navegacion_sw"
        e = cc.entry(key)
        check0 = e["check"]
        try:
            cc.reset(key)
            cc.fail(key, "su chequeo dijo que no", "detalle propio")
            cc.store_test_results({"fallas": {key: ["la prueba falló", "x"]}})
            assert cc.entry(key)["reason"] == "la prueba falló"
            cc.clear_test_results()
            assert not cc.enabled(key) and cc.entry(key)["reason"] == "su chequeo dijo que no", cc.entry(key)
            # apagada por la prueba; su chequeo corre y da bien, o se cae: queda debajo; al prender, vale eso
            cc.reset(key)
            cc.store_test_results({"fallas": {key: ["la prueba falló", "x"]}})
            e["check"] = lambda: True
            cc.run(key)
            assert not cc.enabled(key)
            cc.clear_test_results()
            assert cc.state(key) == cc.OK, cc.entry(key)
            cc.store_test_results({"fallas": {key: ["la prueba falló", "x"]}})

            def cae():
                raise RuntimeError("se cayó")

            e["check"] = cae
            cc.run(key)
            assert cc.entry(key)["reason"] == "la prueba falló", "un chequeo caído pisó lo apagado por la prueba"
            cc.clear_test_results()
            assert cc.state(key) == cc.ERROR, cc.entry(key)
        finally:
            e["check"] = check0
            cc.clear_test_results()
            cc.reset(key)
        traza("  prender de nuevo: vuelve lo que dijo el chequeo propio")

        # 5) detalles enormes: el JSON guardado se lee entero
        enorme = {"fallas": {"arbol": ["m" * 5000, "d" * 200000], "croquis_sw": ["otra", "y" * 100000]},
                  "fecha": "hoy", "funciones": [{"x": "z" * 100000}] * 5}
        cc.store_test_results(enorme)
        leido = cc.stored_test_results()
        assert leido and set(leido["fallas"]) == {"arbol", "croquis_sw"}, leido
        assert len(params.GetString(cc._results_param(), "")) < 20000
        assert not cc.enabled("arbol")
        cc.clear_test_results()
        traza("  detalles enormes: se guarda recortado y se lee")

        # 6) _lanzar.py sin FW_PRUEBA no hace nada
        salida = os.path.join(tmp, "no_debe.json")
        viejo = {k: os.environ.pop(k, None) for k in ("FW_PRUEBA",)}
        res_viejo = os.environ.get("FW_RESULTADO")
        os.environ["FW_RESULTADO"] = salida
        try:
            runpy.run_path(os.path.join(mp.TESTS_DIR, "_lanzar.py"), run_name="__main__")
        finally:
            os.environ["FW_RESULTADO"] = res_viejo or ""
            if res_viejo is None:
                os.environ.pop("FW_RESULTADO")
            for k, v in viejo.items():
                if v is not None:
                    os.environ[k] = v
        assert not os.path.exists(salida), "_lanzar.py sin FW_PRUEBA hizo algo"

        # 7) el recorrido de chequeos tiene que dejar su archivo
        ok = {mp.CHECKS_TEST: {"ok": True}}
        assert mp.summarize(ok, checks_seen=True)["chequeos_corridos"]
        assert not mp.summarize(ok, checks_seen=False)["chequeos_corridos"]
        traza("  _lanzar sin FW_PRUEBA y chequeos sin archivo: bien")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        cc.lock_results(None)
        if guardado:
            params.SetString(cc._results_param(), guardado)
        else:
            params.RemString(cc._results_param())


from _base import ejecutar  # noqa: E402

ejecutar(globals())
