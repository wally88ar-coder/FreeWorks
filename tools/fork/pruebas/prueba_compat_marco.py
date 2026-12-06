# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Marco del chequeo de compatibilidad (fase 6, paso 2; swui/fork/compat_check.py), sin ventana:
- un chequeo que funciona deja la función prendida; uno que todavía no puede decidir (None) se vuelve a probar en el
  próximo uso; uno que no funciona la apaga (enabled = False) y avisa UNA vez por versión de FreeCAD (otra corrida con
  la misma versión no vuelve a avisar; con otra versión, sí), con el detalle técnico en el informe;
- un chequeo que se cae (excepción) NO apaga la función ni corta nada: queda "no se pudo chequear";
- los chequeos de arranque corren todos aunque uno se caiga, y se mide cuánto tardan;
- aviso de versión no probada: en una versión probada no sale; en otra sale una sola vez por versión, con el botón
  para ver el informe, y nombra lo que ya se encontró que no funciona;
- sin ventana (FreeCADCmd), avisar no rompe (va al Informe).
No toca la configuración: las preferencias del marco se cambian por un diccionario."""

import FreeCAD  # noqa: E402


class _Grupo:
    def __init__(self):
        self.d = {}

    def GetString(self, k, default=""):
        return self.d.get(k, default)

    def SetString(self, k, v):
        self.d[k] = v


def prueba():
    from swui.fork import compat_check as cc

    grupo = _Grupo()
    avisos = []
    viejo = (cc._params, cc.notice_hook, cc.freecad_version, dict(cc._registry), dict(cc._state))
    cc._params = lambda: grupo
    cc.notice_hook = lambda texto, clave, informe: avisos.append((clave, informe, texto))
    version = {"v": "1.1.4"}
    cc.freecad_version = lambda: version["v"]
    try:
        cc._registry.clear()
        estado = {"bien": True, "decide": None, "llamadas": 0}

        def funciona():
            return True

        def no_anda():
            return False, "falta la pieza X", "detalle técnico de X"

        def se_cae():
            raise RuntimeError("se cayó adentro del chequeo")

        def tarde():
            estado["llamadas"] += 1
            return estado["decide"]

        cc.register("a", "Función A", "usa A", "lo nativo A", check=funciona, when="arranque")
        cc.register("b", "Función B", "usa B", "lo nativo B", check=no_anda, when="arranque", issue="ficha-X9")
        cc.register("c", "Función C", "usa C", "lo nativo C", check=se_cae, when="arranque")
        cc.register("d", "Función D", "usa D", "lo nativo D", check=tarde)  # primer uso
        cc.register("e", "Función E", "usa E", "lo de E puede fallar", check=no_anda, warn_only=True)

        # arranque en una versión probada: corren los de arranque, ninguno frena, sin aviso de versión
        cc.run_startup()
        assert cc.state("a") == cc.OK and cc.enabled("a")
        assert cc.state("b") == cc.FAIL and not cc.enabled("b"), "B no funciona y quedó prendida"
        assert cc.state("c") == cc.ERROR and cc.enabled("c"), "un chequeo que se cae no tiene que apagar la función"
        assert cc.state("d") is None, "un chequeo de primer uso corrió al arrancar"
        assert cc.startup_ms() is not None and cc.startup_ms() < 1000, "los chequeos de arranque tardaron %s ms" % \
            cc.startup_ms()
        assert [a[0] for a in avisos] == ["b"], "avisos al arrancar: %s" % avisos
        assert "Función B" in avisos[0][2] and "lo nativo B" in avisos[0][2], "el aviso no dice qué ni qué queda"
        assert not cc.version_warning_due(), "en una versión probada pide el aviso de versión"

        # primer uso: None = no se puede decidir todavía (sigue prendida y se vuelve a probar)
        assert cc.use("d") and cc.state("d") is None and estado["llamadas"] == 1
        assert cc.use("d") and estado["llamadas"] == 2, "no volvió a probar un chequeo sin decidir"
        estado["decide"] = (False, "no está la pieza D", "")
        assert not cc.use("d") and not cc.enabled("d")
        assert cc.use("d") is False and estado["llamadas"] == 3, "volvió a chequear algo ya decidido"
        assert [a[0] for a in avisos] == ["b", "d"], "avisos: %s" % avisos

        # el informe: versión, cada chequeo con su resultado, motivo y detalle
        txt = cc.report_text()
        for pedazo in ("1.1.4", "Función B", "falta la pieza X", "detalle técnico de X", "ficha-X9", "lo nativo B",
                       "se cayó adentro del chequeo", cc.ERROR, cc.FAIL, cc.OK):
            assert pedazo in txt, "falta %r en el informe:\n%s" % (pedazo, txt)
        cc.flush_report()
        assert "Función B" in grupo.d.get("UltimoInforme", ""), "no guardó el informe al apagar una función"

        # otra corrida con la MISMA versión: no vuelve a avisar
        cc.reset()
        avisos.clear()
        cc.run_startup()
        assert not cc.enabled("b") and avisos == [], "volvió a avisar con la misma versión: %s" % avisos

        # versión no probada: aviso de versión una sola vez, que nombra lo que no funciona; B avisa de nuevo
        version["v"] = "26.3.0"
        cc.reset()
        avisos.clear()
        assert cc.version_warning_due()
        cc.run_startup()
        claves = [a[0] for a in avisos]
        # UNA sola ventana al arrancar: lo que falla al arrancar va dentro del aviso de versión
        assert claves == ["version"], "avisos en otra versión: %s" % claves
        aviso = avisos[-1]
        assert aviso[1], "el aviso de versión no tiene el botón para ver el informe"
        assert "26.3.0" in aviso[2] and "Función B" in aviso[2], "el aviso de versión no dice qué no funciona"
        assert not cc.version_warning_due()
        cc.reset()
        avisos.clear()
        cc.run_startup()
        assert avisos == [], "en la misma versión no probada avisó dos veces: %s" % avisos

        # un chequeo "solo avisa": el texto no dice que se apagó
        avisos.clear()
        cc.notice_hook = lambda texto, clave, informe: avisos.append((clave, informe, texto))
        cc.run("e")
        assert avisos and "puede no funcionar" in avisos[-1][2] and "quedó apagado" not in avisos[-1][2], avisos
        assert cc.state("e") == cc.FAIL

        # un registro repetido conserva lo chequeado; una clave desconocida no rompe
        cc.register("b", "Función B", "usa B", "lo nativo B", check=no_anda, when="arranque")
        assert not cc.enabled("b"), "registrar de nuevo prendió algo apagado"
        assert cc.enabled("nadie") and cc.use("nadie") and cc.run("nadie") is None

        # revisión del paso 3: un chequeo de la prueba completa ("diagnostico") nunca corre con use(), solo con run()
        estado["diag"] = 0

        def diag():
            estado["diag"] += 1
            return False, "falla en la prueba completa", ""

        cc.register("g", "Función G", "usa G", "lo nativo G", check=diag, when="diagnostico")
        assert cc.use("g") and cc.state("g") is None and estado["diag"] == 0, "use() corrió un chequeo de diagnóstico"
        assert "solo en la prueba completa" in cc.report_text(environment=False)
        cc.run("g")
        assert estado["diag"] == 1 and not cc.use("g")

        # revisión del paso 3: lo que falla ANTES de que termine el arranque (chequeos al instalar una función), en
        # una versión no probada todavía sin avisar, no abre su ventana: lo nombra el aviso de versión (UNA ventana)
        version["v"] = "27.1.0"
        cc._state["startup_done"] = False
        avisos.clear()
        cc.notice_hook = lambda texto, clave, informe: avisos.append((clave, informe, texto))
        cc.register("h", "Función H", "usa H", "lo nativo H", check=no_anda)
        assert not cc.use("h") and avisos == [], "avisó antes del aviso de versión: %s" % avisos
        cc.run_startup()
        assert [a[0] for a in avisos] == ["version"] and "Función H" in avisos[-1][2], avisos

        # sin ventana: avisar va al Informe sin romper
        cc.notice_hook = None
        cc.notify("aviso de prueba sin ventana")
    finally:
        cc._params, cc.notice_hook, cc.freecad_version = viejo[0], viejo[1], viejo[2]
        cc._registry.clear()
        cc._registry.update(viejo[3])
        cc._state.clear()
        cc._state.update(viejo[4])
    FreeCAD.Console.PrintLog("prueba_compat_marco: bien\n")


from _base import ejecutar  # noqa: E402
ejecutar(globals())
