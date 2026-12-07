# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Modo de prueba (fase 6, paso 4), lo que no necesita lanzar FreeCAD:
- la lista: el recorrido de chequeos primero, después las rápidas, después las de ventana; todas existen; ninguna
  usa Hypothesis ni lanza otro FreeCAD por su cuenta (sin -u tocaría la configuración del usuario); cada clave es
  de compat_check o se registra acá;
- el resumen: una prueba que falla deja su función "no funciona" y en fallas; una que falla por su error conocido
  (#N) cuenta como que funciona; sin correr, "sin probar" (no apaga nada); un chequeo en falla también va a fallas;
- guardar el resultado apaga lo que no funciona con ESTA versión: enabled da False, un chequeo que después da bien
  no lo vuelve a prender, registrar de nuevo o reset tampoco; "Prender todo de nuevo" lo prende; lo guardado para
  otra versión no apaga nada en esta;
- el FreeCAD de prueba (FW_MODO_PRUEBA_HIJO) no avisa versión; en una versión no probada el aviso pregunta si
  probar ahora, y no pregunta si ya se probó con esa versión;
- el informe en castellano dice qué quedó apagado."""

import os  # noqa: E402

from _base import traza  # noqa: E402


def prueba():
    from swui.fork import compat_check as cc
    from swui.fork import modo_prueba as mp

    cc._register_base()
    mp.install()
    ver = cc.freecad_version()
    params = cc._params()
    guardado = params.GetString(cc._results_param(), "")
    try:
        # 1) la lista
        lista = mp.test_list()
        assert lista[0] == mp.CHECKS_TEST, lista[:3]
        ventana = [mp.is_window_test(n) for n in lista[1:]]
        assert ventana == sorted(ventana), "las de ventana no van al final"
        faltan = [n for n in lista if not os.path.isfile(os.path.join(mp.TESTS_DIR, n + ".py"))]
        assert not faltan, "pruebas que no existen: %s" % faltan
        for n in lista:
            with open(os.path.join(mp.TESTS_DIR, n + ".py"), encoding="utf-8") as fh:
                texto = fh.read()
            assert "hypothesis" not in texto.lower() and "subprocess" not in texto, "%s no sirve para el modo" % n
            assert "TIPO = \"azar\"" not in texto, n
        import glob
        import re
        fuente = ""
        for p in glob.glob(os.path.join(mp.ADDON, "swui", "fork", "*.py")):
            with open(p, encoding="utf-8") as fh:
                fuente += fh.read()
        for clave, _n, _q, pruebas in mp.families():
            assert pruebas, clave
            assert cc.entry(clave) is not None or re.search(r"[\"']%s[\"']" % clave, fuente), \
                "la clave %s no es de ningún chequeo" % clave
        traza("  lista: %d pruebas (%d con ventana)" % (len(lista), sum(map(mp.is_window_test, lista))))

        # 2) el resumen
        res = {"prueba_croquis_entidades": {"ok": True},
               "prueba_croquis_cota_atada": {"ok": False, "error": "Traceback...\nAssertionError: la cota se fue"},
               # "#99" partido: es un número inventado y prueba_azar_conocidos no debe tomarlo por un error tolerado
               "prueba_ventana_giro_como_sw": {"ok": False, "conocido": "#" + "99", "error": "AssertionError: ya se sabe"},
               "prueba_safe_ops": {"ok": False, "sin_probar": True, "error": "cancelada"}}
        chequeos = {"chapa_sheetmetal": [cc.FAIL, "el addon SheetMetal cambió por dentro", "falta SMHem"],
                    "arbol": [cc.OK, "", ""]}
        d = mp.summarize(res, chequeos, seconds=600)
        f = {x["clave"]: x for x in d["funciones"]}
        assert f["croquis_sw"]["estado"] == cc.FAIL and "croquis_sw" in d["fallas"], f["croquis_sw"]
        assert "la cota se fue" in d["fallas"]["croquis_sw"][1], d["fallas"]["croquis_sw"]
        assert f["navegacion_sw"]["estado"] == cc.OK and "navegacion_sw" not in d["fallas"], f["navegacion_sw"]
        assert f["deshacer"]["estado"] == "sin probar" and "deshacer" not in d["fallas"], f["deshacer"]
        assert f["chapa_sheetmetal"]["estado"] == cc.FAIL and d["fallas"]["chapa_sheetmetal"][0].startswith(
            "el addon"), d["fallas"].get("chapa_sheetmetal")
        assert set(d["fallas"]) == {"croquis_sw", "chapa_sheetmetal"}, d["fallas"]
        assert d["version"] == ver and not d["cancelada"]

        # 3) guardar apaga, y sigue apagado
        cc.store_test_results(d)
        assert not cc.enabled("chapa_sheetmetal") and not cc.enabled("croquis_sw"), cc.locked()
        assert cc.enabled("arbol")
        cc.ok("chapa_sheetmetal")
        cc.reset("chapa_sheetmetal")
        e = cc.entry("chapa_sheetmetal")
        cc.register("chapa_sheetmetal", e["label"], e["depends"], e["fallback"], check=lambda: True,
                    when=e["when"], issue=e["issue"], warn_only=e["warn_only"])
        cc.run("chapa_sheetmetal")
        assert not cc.enabled("chapa_sheetmetal"), "un chequeo que da bien prendió lo apagado por la prueba"
        assert cc.stored_test_results()["fallas"].keys() == d["fallas"].keys()
        texto = cc.report_text(environment=False)
        assert "Modo de prueba: probado el" in texto and "chapa_sheetmetal" in texto, texto[:600]
        resumen = mp.summary_text(d)
        assert "Quedó apagado (o con aviso): chapa_sheetmetal, croquis_sw" in resumen, resumen
        # al volver a arrancar (install lee lo guardado)
        cc.lock_results(None)
        assert cc.enabled("chapa_sheetmetal")
        cc.lock_results(cc.stored_test_results())
        assert not cc.enabled("chapa_sheetmetal")
        # prender todo de nuevo
        cc.clear_test_results()
        assert cc.enabled("chapa_sheetmetal") and cc.enabled("croquis_sw") and cc.stored_test_results() is None
        # otra versión: no apaga nada en esta
        cc.store_test_results(d, version="99.9.9")
        assert cc.enabled("chapa_sheetmetal") and cc.stored_test_results() is None
        assert cc.stored_test_results("99.9.9") is not None
        cc.clear_test_results("99.9.9")
        assert cc.stored_test_results("99.9.9") is None

        # 4) aviso de versión
        avisos = []
        cc.notice_hook = lambda texto, clave, informe: avisos.append(texto)
        orig = cc.freecad_version
        try:
            cc.freecad_version = lambda: "27.1.0"
            params.RemString("VersionAvisada")
            os.environ[cc.TEST_CHILD_ENV] = "1"
            assert not cc.version_warning_due(), "el FreeCAD de prueba pide el aviso de versión"
            del os.environ[cc.TEST_CHILD_ENV]
            assert cc.version_warning_due()
            cc.warn_version()
            assert avisos and cc.TEST_MODE_QUESTION in avisos[-1], avisos
            params.RemString("VersionAvisada")
            cc.store_test_results({"fecha": "hoy", "fallas": {}}, version="27.1.0")
            cc.warn_version()
            assert cc.TEST_MODE_QUESTION not in avisos[-1], "pregunta otra vez con la versión ya probada"
            cc.clear_test_results("27.1.0")
        finally:
            cc.freecad_version = orig
            os.environ.pop(cc.TEST_CHILD_ENV, None)
            cc.notice_hook = None
            params.RemString("VersionAvisada")
        traza("  resumen, apagado por versión, prender de nuevo y aviso: bien")
    finally:
        cc.lock_results(None)
        if guardado:
            params.SetString(cc._results_param(), guardado)
        else:
            params.RemString(cc._results_param())


from _base import ejecutar  # noqa: E402
ejecutar(globals())
