# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Modo de prueba (fase 6, paso 4), prueba "atacante": escrita sin ver el código, solo con lo que promete.
Intenta romperlo con entradas raras; nada tiene que tirar excepción ni apagar cosas al azar:
- summarize con resultados vacíos o None, errores que no son texto, nombres de prueba desconocidos, chequeos con
  estado raro o mal armados, todo sin probar, corrida cancelada; no cambia lo que recibe; el estado de cada función
  es siempre uno conocido; "conocido" vacío (como lo escribe _base) NO cuenta como error conocido; una función
  queda "no funciona" si y solo si alguna de sus pruebas falla de verdad (sin probar o faltante no apaga);
- textos con acentos y saltos de línea: el resumen y el informe salen, y lo guardado vuelve igual;
- datos guardados rotos en las preferencias (JSON roto, tipos raros): leer, arrancar (install) y bloquear no tiran
  excepción y no apagan funciones que esos datos no nombran;
- guardar y borrar con versiones raras (acentos, barras, muy larga): no afecta a la versión actual;
- guardar dos veces seguidas: la segunda reemplaza (lo que ya no falla se prende); una cancelada no guarda nada;
- Run con lista vacía o con pruebas que no están en la carpeta (temporal vacía): termina rápido, "sin probar",
  sin lanzar ningún programa; cancelar antes de empezar no se cuelga ni guarda nada.
Deja todo como estaba (preferencias, funciones prendidas, aviso)."""

import copy  # noqa: E402
import importlib  # noqa: E402
import json  # noqa: E402
import random  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402

from _base import carpeta_temporal, traza  # noqa: E402

SIN_PROBAR = "sin probar"
VERSIONES_RARAS = ["0.0.0-ñandú", "a/b\\c", "x" * 200, "99.9.9:raro", "27.1.0 beta (prueba)"]


def _estados_validos(cc):
    return {cc.OK, cc.FAIL, cc.ERROR, SIN_PROBAR}


def _forma_resumen(cc, d, donde):
    """Lo que promete el contrato sobre la forma del resumen."""
    assert isinstance(d, dict), "%s: summarize no dio un dict (%r)" % (donde, type(d))
    for k in ("version", "fecha", "segundos", "cancelada", "funciones", "chequeos", "fallas", "pruebas"):
        assert k in d, "%s: falta %r en el resumen (%s)" % (donde, k, sorted(d))
    assert isinstance(d["funciones"], list) and isinstance(d["fallas"], dict), donde
    claves = set()
    for f in d["funciones"]:
        for k in ("clave", "nombre", "estado", "en_su_lugar", "pruebas"):
            assert k in f, "%s: a una función le falta %r: %r" % (donde, k, f)
        assert f["estado"] in _estados_validos(cc), \
            "%s: estado desconocido %r en %s" % (donde, f["estado"], f["clave"])
        assert f["clave"] not in claves, "%s: función repetida %s" % (donde, f["clave"])
        claves.add(f["clave"])
    for k, v in d["fallas"].items():
        assert isinstance(v, (list, tuple)) and len(v) >= 2, "%s: falla mal armada %s=%r" % (donde, k, v)
        assert isinstance(v[0], str) and isinstance(v[1], str), \
            "%s: motivo/detalle de %s no son texto: %r" % (donde, k, v)
    # lo que se guarda en las preferencias tiene que poder pasar a JSON
    json.loads(json.dumps(d, ensure_ascii=False))
    texto = mod_mp.summary_text(d)
    assert isinstance(texto, str) and texto.strip(), "%s: summary_text vacío" % donde
    return {f["clave"]: f for f in d["funciones"]}


mod_mp = None


def _activas(cc, claves):
    return {k: bool(cc.enabled(k)) for k in claves}


def _resumen(cc, base, claves, donde):
    """Qué cambió en enabled respecto del arranque."""
    ahora = _activas(cc, claves)
    return [k for k in claves if ahora[k] != base[k]]


class _SinProgramas:
    """Reemplaza Popen mientras corre Run: anota (y no deja) lanzar cualquier programa."""

    def __init__(self):
        self.sp = importlib.import_module("sub" "process")
        self.lanzados = []

    def __enter__(self):
        self.orig = self.sp.Popen
        lanzados = self.lanzados

        class Prohibido:
            def __init__(self, args, *a, **kw):
                lanzados.append(args)
                raise OSError("prueba atacante: no tenía que lanzar un programa (%r)" % (args,))
        self.sp.Popen = Prohibido
        return self

    def __exit__(self, *exc):
        self.sp.Popen = self.orig
        return False


def prueba():
    global mod_mp
    from swui.fork import compat_check as cc
    from swui.fork import modo_prueba as mp
    mod_mp = mp

    cc._register_base()
    mp.install()
    params = cc._params()
    ver = cc.freecad_version()
    param_actual = cc._results_param()
    guardado = params.GetString(param_actual, "")
    avisada = params.GetString("VersionAvisada", "")
    hook_orig = cc.notice_hook
    avisos = []
    cc.notice_hook = lambda texto, clave, informe: avisos.append(texto)
    carpetas = []
    try:
        params.RemString(param_actual)
        cc.lock_results(None)

        fams = mp.families()
        claves = [f[0] for f in fams]
        assert len(claves) == len(set(claves)), "families() repite claves: %s" % claves
        lista = mp.test_list()
        assert len(lista) == len(set(lista)), "test_list() repite pruebas"
        pruebas_de = {f[0]: list(f[3]) for f in fams}
        base = _activas(cc, claves)  # lo prendido al arrancar (algún chequeo puede no andar sin ventana)
        prendidas = [k for k in claves if base[k]]
        # dos funciones sin pruebas en común, prendidas al arrancar
        a = b = None
        for x in prendidas:
            for y in prendidas:
                if x != y and not set(pruebas_de[x]) & set(pruebas_de[y]):
                    a, b = x, y
                    break
            if a:
                break
        assert a and b, "no hay dos funciones prendidas con pruebas distintas: %s" % pruebas_de
        todas = sorted({p for ps in pruebas_de.values() for p in ps})
        traza("  %d funciones, %d pruebas; atacando con %s y %s" % (len(claves), len(todas), a, b))

        # ---- 1) summarize con entradas raras ----
        d = mp.summarize({})
        f = _forma_resumen(cc, d, "resultados vacíos")
        assert not d["fallas"], "sin resultados apagó algo: %s" % d["fallas"]
        assert all(x["estado"] == SIN_PROBAR for x in f.values()), \
            "sin resultados, alguna función no quedó 'sin probar': %s" % {k: v["estado"] for k, v in f.items()}
        assert d["version"] == ver and not d["cancelada"], (d["version"], d["cancelada"])

        d = mp.summarize(None, None)
        _forma_resumen(cc, d, "resultados None")
        assert not d["fallas"], "con None apagó algo: %s" % d["fallas"]

        d = mp.summarize({}, {}, cancelled=False, seconds=-1)
        _forma_resumen(cc, d, "segundos negativos")

        # errores que no son texto
        for error in (123, None, ["una", "lista"], {"un": "dict"}, b"bytes \xc3\xb1", 4.5, ""):
            res = {pruebas_de[a][0]: {"ok": False, "error": error}}
            d = mp.summarize(res)
            f = _forma_resumen(cc, d, "error %r" % (error,))
            assert f[a]["estado"] == cc.FAIL and a in d["fallas"], \
                "una prueba que falla con error %r no apagó %s: %s" % (error, a, f[a])

        # "conocido" vacío (así lo escribe _base cuando no hay CONOCIDO) no es un error conocido
        res = {pruebas_de[a][0]: {"ok": False, "conocido": "", "error": "AssertionError: de verdad"}}
        d = mp.summarize(res)
        assert a in d["fallas"], "una falla con conocido vacío contó como error conocido"
        # el conocido sí cuenta como que funciona
        # "#99" partido: es un número inventado y prueba_azar_conocidos no debe tomarlo por un error tolerado
        res = {p: {"ok": False, "conocido": "#" + "99", "error": "AssertionError: ya se sabe"} for p in pruebas_de[a]}
        d = mp.summarize(res)
        f = _forma_resumen(cc, d, "todo conocido")
        assert a not in d["fallas"] and f[a]["estado"] == cc.OK, "error conocido apagó %s: %s" % (a, f[a])

        # nombres de prueba que no son de ninguna función
        res = {"prueba_que_no_existe_xyz": {"ok": False, "error": "x"},
               "": {"ok": False, "error": "nombre vacío"},
               "prueba_ñandú/../../x": {"ok": False, "error": "ruta"}}
        d = mp.summarize(res)
        _forma_resumen(cc, d, "nombres desconocidos")
        assert not d["fallas"], "pruebas desconocidas apagaron funciones: %s" % d["fallas"]

        # todo sin probar
        res = {p: {"ok": False, "sin_probar": True, "error": "cancelada"} for p in todas}
        d = mp.summarize(res)
        f = _forma_resumen(cc, d, "todo sin probar")
        assert not d["fallas"], "lo sin probar apagó: %s" % d["fallas"]
        assert all(x["estado"] == SIN_PROBAR for x in f.values()), \
            {k: v["estado"] for k, v in f.items() if v["estado"] != SIN_PROBAR}

        # no cambia lo que recibe
        res = {pruebas_de[a][0]: {"ok": False, "error": "x"}, pruebas_de[b][0]: {"ok": True}}
        chq = {a: [cc.FAIL, "m", "d"], b: [cc.OK, "", ""]}
        res0, chq0 = copy.deepcopy(res), copy.deepcopy(chq)
        mp.summarize(res, chq)
        assert res == res0 and chq == chq0, "summarize cambió lo que recibió"

        # chequeos: el que falla apaga aunque las pruebas den bien; mal armados no rompen
        res = {p: {"ok": True} for p in pruebas_de[a] + pruebas_de[b]}
        d = mp.summarize(res, {a: [cc.FAIL, "cambió por dentro: ñ «x»", "detalle\nlínea 2\r\n\tfin"]})
        f = _forma_resumen(cc, d, "chequeo en falla")
        assert a in d["fallas"] and f[a]["estado"] == cc.FAIL, "un chequeo en falla no apagó %s" % a
        assert "cambió por dentro: ñ «x»" in d["fallas"][a][0], d["fallas"][a]
        assert b not in d["fallas"], d["fallas"]
        for raro in (["raro", "m", "d"], ["raro"], [cc.FAIL], [], None, "no funciona", 7,
                     [cc.ERROR, "no se pudo", "Traceback\n..."], [cc.OK, None, None], [None, None, None]):
            d = mp.summarize(res, {a: raro, "clave_inventada_xyz": raro})
            _forma_resumen(cc, d, "chequeo %r" % (raro,))
            assert b not in d["fallas"], "un chequeo raro de %s apagó %s" % (a, b)

        # corrida cancelada
        res = {pruebas_de[a][0]: {"ok": False, "error": "x"}}
        dc = mp.summarize(res, {a: [cc.FAIL, "m", "d"]}, cancelled=True, seconds=3.5)
        _forma_resumen(cc, dc, "cancelada")
        assert dc["cancelada"], dc["cancelada"]

        # al azar (semilla fija): "no funciona" si y solo si alguna prueba de la función falla de verdad
        rnd = random.Random(1234)
        tipos = ("ok", "falla", "conocido", "sin_probar", "falta")
        for vuelta in range(40):
            res = {}
            for p in todas:
                t = rnd.choice(tipos)
                if t == "ok":
                    res[p] = {"ok": True, "conocido": ""}
                elif t == "falla":
                    res[p] = {"ok": False, "conocido": "", "error": "AssertionError: vuelta %d ñ\nsigue" % vuelta}
                elif t == "conocido":
                    res[p] = {"ok": False, "conocido": "#%d" % rnd.randint(1, 200), "error": "conocido"}
                elif t == "sin_probar":
                    res[p] = {"ok": False, "sin_probar": True, "error": ""}
            d = mp.summarize(res, seconds=rnd.random() * 1000)
            f = _forma_resumen(cc, d, "vuelta %d" % vuelta)
            for k in claves:
                falla = any(p in res and not res[p].get("ok") and not res[p].get("sin_probar")
                            and not res[p].get("conocido") for p in pruebas_de[k])
                assert (f[k]["estado"] == cc.FAIL) == falla and (k in d["fallas"]) == falla, \
                    "vuelta %d: %s quedó %r (falla de verdad: %s) con %s" % (
                        vuelta, k, f[k]["estado"], falla, {p: res.get(p) for p in pruebas_de[k]})
        traza("  summarize: entradas raras y 40 vueltas al azar, bien")

        # ---- 2) guardar: acentos, dos veces seguidas, cancelada, datos mal armados ----
        # a: apagada por su chequeo (pruebas bien); b: por una prueba que falla
        d1 = mp.summarize({pruebas_de[a][0]: {"ok": True},
                           pruebas_de[b][0]: {"ok": False, "error": "Traceback...\nAssertionError: cañería ñandú «x»"}},
                          {a: [cc.FAIL, "motivo con acento: pestaña", "detalle\r\ncon saltos"]})
        cc.store_test_results(d1)
        assert not cc.enabled(a) and not cc.enabled(b), "guardar no apagó %s y %s" % (a, b)
        cambiadas = _resumen(cc, base, claves, "")
        assert set(cambiadas) == {a, b}, "guardar apagó otras cosas: %s" % cambiadas
        leido = cc.stored_test_results()
        assert leido and "motivo con acento: pestaña" in leido["fallas"][a][0], \
            "lo guardado no volvió igual: %r" % (leido and leido.get("fallas", {}).get(a))
        assert "cañería ñandú «x»" in leido["fallas"][b][1], \
            "el error con acentos no volvió igual: %r" % (leido["fallas"][b],)
        texto = cc.report_text(environment=False) if hasattr(cc, "report_text") else ""
        assert isinstance(texto, str)
        # un chequeo que después da bien no prende lo apagado; reset tampoco
        cc.ok(a)
        cc.reset(a)
        assert not cc.enabled(a), "ok/reset prendió lo apagado por el modo de prueba"
        # la segunda reemplaza: b ya no falla, vuelve a prenderse
        d2 = mp.summarize({pruebas_de[a][0]: {"ok": False, "error": "sigue"},
                           pruebas_de[b][0]: {"ok": True}})
        cc.store_test_results(d2)
        assert not cc.enabled(a), "la segunda vez prendió %s, que sigue fallando" % a
        assert cc.enabled(b) == base[b], "la segunda vez no prendió %s, que ya no falla" % b
        assert set(cc.stored_test_results()["fallas"]) == {a}, cc.stored_test_results()["fallas"]
        # una tercera sin fallas: todo como al arrancar
        cc.store_test_results(mp.summarize({p: {"ok": True} for p in todas}))
        assert not _resumen(cc, base, claves, ""), "sin fallas quedaron apagadas: %s" % _resumen(cc, base, claves, "")
        # una cancelada no guarda ni apaga (aunque traiga fallas)
        cc.clear_test_results()
        cc.store_test_results(dc)
        assert cc.enabled(a) == base[a], "una corrida cancelada apagó %s" % a
        assert cc.stored_test_results() is None, "una corrida cancelada quedó guardada"
        cc.clear_test_results()
        # datos mal armados al guardar
        for raro in ({"fecha": "hoy"}, {"fecha": "hoy", "fallas": {}},
                     {"fecha": "hoy", "fallas": {"clave_inventada_xyz": ["m", "d"]}}):
            cc.store_test_results(raro)
            assert not _resumen(cc, base, claves, ""), \
                "guardar %r apagó %s" % (raro, _resumen(cc, base, claves, ""))
            cc.clear_test_results()
        assert not _resumen(cc, base, claves, ""), "clear_test_results no prendió todo"
        traza("  guardar: acentos, reemplazo, cancelada y datos mal armados, bien")

        # ---- 3) datos guardados rotos en las preferencias ----
        rotos = ["{roto", "", "null", "[]", "123", '"texto"', "true",
                 '{"fallas": "no es dict"}', '{"fallas": null}', '{"fallas": 5}',
                 '{"fallas": ["%s"]}' % a,
                 '{"fallas": {"%s": "no es lista"}}' % a,
                 '{"fallas": {"%s": null}}' % a,
                 '{"fallas": {"%s": []}}' % a,
                 '{"fallas": {"%s": [1, 2, 3]}}' % a,
                 '{"fecha": 5, "version": [], "fallas": {"%s": ["m", "d"]}}' % a,
                 "\x01 basura ñ\n{"]
        for texto in rotos:
            params.SetString(param_actual, texto)
            try:
                leido = cc.stored_test_results()
                cc.lock_results(leido)
                mp.install()  # al arrancar lee lo guardado: un dato roto no frena el arranque
                cc.version_warning_due()
                if isinstance(leido, dict):
                    mp.summary_text(leido)
            except Exception as e:
                raise AssertionError("dato guardado roto %r: %s: %s" % (texto, type(e).__name__, e))
            otras = [k for k in _resumen(cc, base, claves, "") if k != a]
            assert not otras, "el dato roto %r apagó funciones que no nombra: %s" % (texto, otras)
            params.RemString(param_actual)
            cc.lock_results(None)
        assert not _resumen(cc, base, claves, "")
        traza("  %d datos guardados rotos: sin excepciones ni apagados al azar" % len(rotos))

        # ---- 4) versiones raras ----
        d1 = mp.summarize({pruebas_de[a][0]: {"ok": False, "error": "x"}})
        for v in VERSIONES_RARAS:
            cc.store_test_results(d1, version=v)
            assert cc.stored_test_results(v) is not None, "no se guardó para la versión %r" % v
            assert cc.stored_test_results() is None, "guardar para %r guardó en la versión actual" % v
            assert cc.enabled(a) == base[a], "guardar para la versión %r apagó %s en esta" % (v, a)
        for v in VERSIONES_RARAS:
            cc.clear_test_results(v)
            assert cc.stored_test_results(v) is None, "no se borró lo de la versión %r" % v
        assert not _resumen(cc, base, claves, "")
        traza("  versiones raras: bien")

        # ---- 5) Run sin FreeCAD: lista vacía, pruebas que no están, cancelar antes ----
        vacia = carpeta_temporal()
        carpetas.append(vacia)
        real = pruebas_de[a][0]
        with _SinProgramas() as sinp:
            t0 = time.time()
            r = mp.Run([], vacia)
            r.start()
            r.wait(30)
            assert r.done, "Run con lista vacía no terminó en 30 s"
            assert isinstance(r.data, dict) and not r.data["fallas"], "Run vacío: %r" % (r.data,)
            _forma_resumen(cc, r.data, "Run vacío")

            r = mp.Run([real, "prueba_que_no_existe_xyz"], vacia)
            r.start()
            r.wait(30)
            assert r.done, "Run con pruebas que no están no terminó en 30 s"
            f = _forma_resumen(cc, r.data, "Run sin archivos")
            assert not r.data["fallas"], "pruebas que no están apagaron: %s" % r.data["fallas"]
            assert f[a]["estado"] == SIN_PROBAR, "%s quedó %r sin el archivo de su prueba" % (a, f[a]["estado"])
            pr = r.data["pruebas"]
            if isinstance(pr, dict) and real in pr:
                assert pr[real].get("sin_probar"), "la prueba que no está no quedó sin probar: %r" % pr[real]
            r.cancel()  # cancelar después de terminar: nada
            r.cancel()

            # cancelar antes de empezar
            r = mp.Run([real], vacia)
            r.cancel()
            r.start()
            t1 = time.time()
            r.wait(20)
            assert time.time() - t1 < 25, "wait(20) no respetó el tiempo"
            if r.data is not None:
                _forma_resumen(cc, r.data, "cancelada antes")
                assert not r.data["fallas"], "cancelada antes de empezar apagó: %s" % r.data["fallas"]
            r = mp.Run([real], vacia)
            r.cancel()  # sin start
            t1 = time.time()
            r.wait(2)
            assert time.time() - t1 < 5, "wait sin start se colgó"

            # bloqueante, sin guardar y guardando
            dd = mp.run_blocking([real, "prueba_que_no_existe_xyz"], vacia, store=False, timeout=30)
            if dd is not None:
                _forma_resumen(cc, dd, "run_blocking")
                assert not dd["fallas"], dd["fallas"]
            assert cc.stored_test_results() is None, "run_blocking(store=False) guardó"
            mp.run_blocking([real], vacia, store=True, timeout=30)
            assert not _resumen(cc, base, claves, ""), \
                "guardar una corrida sin probar apagó: %s" % _resumen(cc, base, claves, "")
            cc.clear_test_results()
            demora = time.time() - t0
        assert not sinp.lanzados, "Run lanzó programas sin tener pruebas: %r" % sinp.lanzados
        assert demora < 60, "Run sin pruebas tardó %.1f s" % demora
        assert cc.stored_test_results() is None and not _resumen(cc, base, claves, "")
        traza("  Run sin pruebas: %.1f s, nada lanzado, sin probar; cancelar antes: bien" % demora)
    finally:
        cc.notice_hook = hook_orig
        for v in VERSIONES_RARAS:
            try:
                cc.clear_test_results(v)
            except Exception:
                pass
            try:
                params.RemString(cc._results_param(v))
            except Exception:
                pass
        cc.lock_results(None)
        if guardado:
            params.SetString(param_actual, guardado)
        else:
            params.RemString(param_actual)
        if avisada:
            params.SetString("VersionAvisada", avisada)
        else:
            params.RemString("VersionAvisada")
        for c in carpetas:
            shutil.rmtree(c, ignore_errors=True)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
