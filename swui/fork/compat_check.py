# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Chequeo de compatibilidad con la versión de FreeCAD (fase 6, paso 2; plan en docs/ESTADO.md > Decisiones).

Cada función de FreeWorks que depende de algo interno de FreeCAD (ver docs/COMPAT_INVENTARIO.md) registra acá
su chequeo con `register()`: qué usa, qué queda si falla (lo nativo) y una función corta que dice si funciona. El
chequeo corre al arrancar (`when="arranque"`, un rato después de que se arma la ventana) o la primera vez que se
usa la función (`when="primer_uso"`, la función llama `use(clave)`) o con el primer documento abierto
(`when="documento"`: lo que solo se puede mirar con una vista 3D o una hoja abierta) o solo en la prueba
completa (`when="diagnostico"`: los que arman algo de prueba; no corren en la sesión del usuario). Si falla:
  - la función se apaga sola (`enabled(clave)` da False) y queda la herramienta de FreeCAD;
  - avisa UNA vez por versión de FreeCAD, en castellano, sin frenar nada;
  - deja el detalle técnico en el informe (FreeWorks > Compatibilidad con FreeCAD...).
Un chequeo que se cae (excepción) NO apaga la función ni frena el arranque: queda "no se pudo chequear" en el
informe. En una versión de FreeCAD no probada sale además un aviso al arrancar, una sola vez por versión, con un
botón para ver el informe.

Lo que devuelve un chequeo: True (funciona), None (no se puede decidir ahora: se vuelve a probar en el próximo uso),
False o (False, motivo, detalle) (no funciona).
"""

import time
import traceback

import FreeCAD

PARAMS = "User parameter:BaseApp/Preferences/Mod/SWUI/Compat"
COMMAND = "SWUI_CompatReport"
# versiones de FreeCAD en las que se probó todo FreeWorks (mayor.menor.parche)
TESTED_VERSIONS = ("1.1.4",)
STARTUP_DELAY_MS = 2500  # los chequeos de arranque, después de que FreeCAD terminó de armar la ventana

OK, FAIL, ERROR = "funciona", "no funciona", "no se pudo chequear"

_registry = {}  # clave -> dict (ver register)
_state = {"startup_ms": None, "startup_done": False, "install_ms": None, "timer": None, "dialogs": []}
# lo que el modo de prueba (paso 4, swui/fork/modo_prueba.py) encontró que no funciona con esta versión: clave ->
# (motivo, detalle). Esas funciones quedan apagadas aunque después su chequeo dé bien (hasta probar de nuevo).
_locked = {}
# lo que dio el chequeo propio de una función apagada por el modo de prueba (estado, motivo, detalle): al prender todo
# de nuevo vuelve eso, no "sin chequear" (si su chequeo había dicho que no funciona, sigue apagada; revisión paso 4)
_below = {}
# el FreeCAD de prueba que lanza el modo de prueba: sin aviso de versión ni resultados guardados (prueba de cero)
TEST_CHILD_ENV = "FW_MODO_PRUEBA_HIJO"
# las pruebas cambian esto por una función que guarda el texto en vez de mostrar una ventana
notice_hook = None


# --- Versión -------------------------------------------------------------------------------------------------


def freecad_version():
    """"1.1.4" (mayor.menor.parche) o "" si no se puede leer."""
    try:
        v = FreeCAD.Version()
        return ".".join(str(x) for x in v[:3])
    except Exception:
        return ""


def version_tested(version=None):
    return (version if version is not None else freecad_version()) in TESTED_VERSIONS


# --- Registro ------------------------------------------------------------------------------------------------


def register(key, label, depends, fallback, check=None, when="primer_uso", issue="", warn_only=False):
    """
    Registrar el chequeo de una función. `label`: nombre para el usuario ("Panel de relaciones del croquis");
    `depends`: qué usa de FreeCAD por dentro; `fallback`: qué queda si falla; `check`: función sin argumentos
    (ver arriba); `when`: "arranque", "documento", "primer_uso" o "diagnostico"; `issue`: ficha de GitHub relacionada ("#157");
    `warn_only`: si falla no se apaga nada por sí mismo (solo avisa; otros chequeos lo pueden mirar con state()).
    Registrar otra vez la misma clave la reemplaza conservando lo ya chequeado.
    """
    old = _registry.get(key, {})
    _registry[key] = {"key": key, "label": label, "depends": depends, "fallback": fallback, "check": check,
                      "when": when, "issue": issue, "warn_only": warn_only, "state": old.get("state"),
                      "reason": old.get("reason", ""), "detail": old.get("detail", ""), "ms": old.get("ms")}
    if key in _locked:
        _apply_lock(key)
    return _registry[key]


def registered():
    return dict(_registry)


def entry(key):
    return _registry.get(key)


def enabled(key):
    """¿La función sigue prendida? False solo si su chequeo dijo que no funciona."""
    e = _registry.get(key)
    return e is None or e["state"] != FAIL


def state(key):
    e = _registry.get(key)
    return e["state"] if e is not None else None


def use(key):
    """La función se va a usar: corre su chequeo si todavía no dio resultado. Devuelve enabled(key)."""
    e = _registry.get(key)
    if e is None:
        return True
    if e["state"] is None and e["when"] != "diagnostico":  # los de la prueba completa arman cosas: nunca acá
        run(key)
    return e["state"] != FAIL


def run(key):
    """Correr el chequeo ya (aunque ya tenga resultado). Nunca lanza una excepción."""
    e = _registry.get(key)
    if e is None or e["check"] is None:
        return None
    t0 = time.perf_counter()
    try:
        res = e["check"]()
    except Exception:
        detail = traceback.format_exc()
        e["ms"] = (time.perf_counter() - t0) * 1000.0
        _set(key, ERROR, "el chequeo se cayó", detail)
        FreeCAD.Console.PrintLog("[FreeWorks] Chequeo '%s' no se pudo hacer:\n%s\n" % (key, detail))
        return e["state"]
    e["ms"] = (time.perf_counter() - t0) * 1000.0
    if res is None:
        return None
    if res is True:
        ok(key)
    else:
        reason, detail = "", ""
        if isinstance(res, tuple):
            reason = res[1] if len(res) > 1 else ""
            detail = res[2] if len(res) > 2 else ""
        fail(key, reason or "el chequeo dio que no", detail)
    return e["state"]


def _set(key, st, reason="", detail=""):
    """Anotar el resultado del chequeo; si el modo de prueba la apagó, sigue apagada y el resultado queda debajo."""
    e = _registry.get(key)
    if e is None:
        return
    if key in _locked:
        _below[key] = (st, reason, detail)
    else:
        e["state"], e["reason"], e["detail"] = st, reason, detail


def ok(key):
    _set(key, OK)


def fail(key, reason, detail=""):
    """Apagar la función (queda lo nativo) y avisar una vez por versión de FreeCAD."""
    e = _registry.get(key)
    if e is None:
        return
    if key in _locked:  # ya está apagada y avisada por el modo de prueba: queda anotado debajo
        _set(key, FAIL, reason, detail)
        return
    first = e["state"] != FAIL
    e["state"], e["reason"], e["detail"] = FAIL, reason, detail
    if not first:
        return
    FreeCAD.Console.PrintLog("[FreeWorks] '%s' no funciona en FreeCAD %s: %s\n%s\n"
                             % (key, freecad_version(), reason, detail))
    _store_report_later()
    if e.get("warn_only"):
        text = ("FreeWorks: «%s» puede no funcionar bien con esta versión de FreeCAD (%s).\n\n%s.\n\n"
                % (e["label"], freecad_version(), e["fallback"][:1].upper() + e["fallback"][1:]))
    else:
        text = ("FreeWorks: «%s» no funciona con esta versión de FreeCAD (%s) y quedó apagado.\n\nEn su lugar: %s.\n\n"
                % (e["label"], freecad_version(), e["fallback"]))
    text += "El detalle técnico está en FreeWorks > Compatibilidad con FreeCAD..."
    # antes de que termine el arranque (chequeos corridos al instalar una función), con el aviso de versión por salir:
    # lo nombra ese aviso, UNA sola ventana (revisión del paso 3)
    quiet = _state.get("quiet") or (not _state.get("startup_done") and version_warning_due())
    if _already_notified(key) or quiet:
        # ya se avisó con esta versión (o lo dice el aviso de versión): una línea en el Informe en cada sesión
        _mark_notified(key)
        FreeCAD.Console.PrintMessage("[FreeWorks] %s\n" % text.split("\n\n")[0])
        return
    _mark_notified(key)
    notify(text, key=key)


def reset(key=None):
    """Para las pruebas: olvidar el resultado de un chequeo (o de todos)."""
    for k, e in _registry.items():
        if key is None or k == key:
            e["state"], e["reason"], e["detail"], e["ms"] = None, "", "", None
            if k in _locked:
                _below[k] = (None, "", "")
                _apply_lock(k)


# --- Resultado del modo de prueba (paso 4), guardado por versión de FreeCAD ------------------------------------


def is_test_child():
    """¿Este FreeCAD es el de prueba que lanzó el modo de prueba?"""
    import os

    return os.environ.get(TEST_CHILD_ENV) == "1"


def _apply_lock(key):
    e = _registry.get(key)
    if e is not None:
        if key not in _below:
            _below[key] = (e["state"], e["reason"], e["detail"])
        e["state"], e["reason"], e["detail"] = FAIL, _locked[key][0], _locked[key][1]


def _results_param(version=None):
    return "ModoPrueba_" + (version or freecad_version())


def stored_test_results(version=None):
    """Lo que guardó el modo de prueba para esta versión de FreeCAD: dict con "fecha", "fallas" (clave -> [motivo,
    detalle]) y "resumen" (texto), o None si nunca se probó con esta versión."""
    import json

    try:
        raw = _params().GetString(_results_param(version), "")
        data = json.loads(raw) if raw else None
    except Exception:
        return None
    return data if isinstance(data, dict) else None  # algo roto en la configuración: como si no se hubiera probado


def store_test_results(data, version=None):
    """Guardar el resultado del modo de prueba (ver stored_test_results) y aplicarlo ya: lo que no funciona queda
    apagado (sin avisos sueltos: lo muestra la ventana del resultado)."""
    import json

    if not isinstance(data, dict) or data.get("cancelada") or data.get("sin_resultado"):
        return  # una prueba cancelada, que no pudo probar nada, o sin datos: no guarda ni apaga nada
    # solo lo que hace falta, recortado ANTES de armar el texto (un JSON cortado no se lee y no apagaría nada)
    fallas = {}
    raw = data.get("fallas") if isinstance(data.get("fallas"), dict) else {}
    for k, v in list(raw.items())[:200]:
        if not isinstance(v, (list, tuple)):
            v = [v]
        reason = "" if not v or v[0] is None else str(v[0])
        detail = "" if len(v) < 2 or v[1] is None else str(v[1])
        fallas[str(k)] = [reason[:500], detail[:3000]]
    secs = data.get("segundos")
    keep = {"version": str(data.get("version", ""))[:40], "fecha": str(data.get("fecha", ""))[:40],
            "segundos": secs if isinstance(secs, (int, float)) else 0, "fallas": fallas}
    try:
        _params().SetString(_results_param(version), json.dumps(keep, ensure_ascii=False, default=str))
    except Exception:
        FreeCAD.Console.PrintLog("[FreeWorks] Guardar el resultado del modo de prueba:\n%s\n" % traceback.format_exc())
    if version is None or version == freecad_version():
        lock_results(keep)  # lo mismo que va a leer al abrir FreeCAD otra vez


def lock_results(data):
    """Apagar lo que el modo de prueba encontró que no funciona (deja prendido lo demás que había apagado)."""
    for key in list(_locked):
        _locked.pop(key)
        st, reason, detail = _below.pop(key, (None, "", ""))
        e = _registry.get(key)
        if e is not None:
            e["state"], e["reason"], e["detail"] = st, reason, detail  # lo que dijo su propio chequeo
    fallas = data.get("fallas") if isinstance(data, dict) else None
    for key, val in (fallas.items() if isinstance(fallas, dict) else ()):
        if not isinstance(key, str) or not key:
            continue
        if isinstance(val, (list, tuple)):
            reason = str(val[0]) if len(val) > 0 and val[0] is not None else ""
            detail = str(val[1]) if len(val) > 1 and val[1] is not None else ""
        else:
            reason, detail = str(val), ""
        _locked[key] = (reason or "lo encontró el modo de prueba", detail)
        _apply_lock(key)


def clear_test_results(version=None):
    """Prender todo de nuevo: olvidar el resultado del modo de prueba de esta versión (cada chequeo vuelve a
    decidir solo)."""
    try:
        _params().RemString(_results_param(version))
    except Exception:
        pass
    if version is None or version == freecad_version():
        lock_results(None)


def locked():
    return dict(_locked)


# --- Avisos --------------------------------------------------------------------------------------------------


def _params():
    return FreeCAD.ParamGet(PARAMS)


def _already_notified(key):
    try:
        return _params().GetString("Avisado_" + key, "") == freecad_version()
    except Exception:
        return False


def _mark_notified(key):
    try:
        _params().SetString("Avisado_" + key, freecad_version())
    except Exception:
        pass


def _gui_up():
    try:
        import FreeCADGui

        return FreeCAD.GuiUp and FreeCADGui.getMainWindow() is not None
    except Exception:
        return False


def notify(text, key="", with_report=False, title="FreeWorks"):
    """Aviso en castellano que no frena nada (ventana no modal). Sin ventana (FreeCADCmd), al Informe."""
    if notice_hook is not None:
        try:
            notice_hook(text, key, with_report)
        except Exception:
            pass
        return
    if not _gui_up():
        FreeCAD.Console.PrintMessage(text + "\n")
        return
    try:
        _show_notice(text, with_report, title)
    except Exception:
        FreeCAD.Console.PrintMessage(text + "\n")


def _show_notice(text, with_report, title):
    import FreeCADGui
    from swui.compat import QtCore, QtWidgets

    box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
    box.setObjectName("SWUI_CompatNotice")
    box.setWindowTitle(title)
    box.setIcon(QtWidgets.QMessageBox.Icon.Information)
    box.setText(text)
    box.setWindowModality(QtCore.Qt.WindowModality.NonModal)
    box.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)
    test_mode = TEST_MODE_QUESTION in text
    if test_mode:
        probar = box.addButton(TEST_MODE_BUTTON, QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        probar.setObjectName("SWUI_CompatProbarAhora")
        probar.clicked.connect(lambda: QtCore.QTimer.singleShot(0, _start_test_mode))
    if with_report:
        see = box.addButton("Ver qué no funciona", QtWidgets.QMessageBox.ButtonRole.ActionRole)
        see.clicked.connect(lambda: QtCore.QTimer.singleShot(0, show_report))
    box.addButton("Más tarde" if test_mode else "Cerrar", QtWidgets.QMessageBox.ButtonRole.RejectRole)
    _state["dialogs"] = [d for d in _state["dialogs"] if _alive(d)] + [box]
    box.show()


def _alive(widget):
    try:
        widget.objectName()
        return True
    except Exception:
        return False


def version_warning_due():
    """¿Hay que avisar que esta versión de FreeCAD no está probada? (una sola vez por versión)"""
    ver = freecad_version()
    if not ver or version_tested(ver) or is_test_child():
        return False
    try:
        return _params().GetString("VersionAvisada", "") != ver
    except Exception:
        return True


def warn_version():
    """El aviso de versión no probada, si corresponde. Devuelve True si avisó."""
    if not version_warning_due():
        return False
    ver = freecad_version()
    try:
        _params().SetString("VersionAvisada", ver)
    except Exception:
        pass
    bad = [e for e in _registry.values() if e["state"] == FAIL]
    lines = ["FreeWorks se probó con FreeCAD %s y esta es la versión %s." % (", ".join(TESTED_VERSIONS), ver),
             "Lo que no funcione con esta versión se apaga solo y queda la herramienta de FreeCAD."]
    if bad:
        lines.append("Ya se encontró que no funciona: %s." % ", ".join("«%s»" % e["label"] for e in bad))
    else:
        lines.append("Por ahora no se encontró nada que no funcione (algunas cosas se revisan recién al usarlas).")
    if stored_test_results(ver) is None:
        lines.append(TEST_MODE_QUESTION)
    lines.append("Este aviso sale una sola vez para esta versión.")
    notify("\n\n".join(lines), key="version", with_report=True, title="FreeWorks: versión de FreeCAD no probada")
    return True


# la pregunta del modo de prueba en el aviso de versión (el botón "Probar ahora" lo empieza)
TEST_MODE_QUESTION = ("¿Pruebo todas las funciones ahora? Se prueba en un FreeCAD aparte, que no se ve; usted puede "
                      "seguir trabajando. Tarda unos 15 minutos y usa cerca de 1 GB más de memoria. Al terminar, una "
                      "sola ventana dice qué funciona y qué no, y lo que no funciona queda apagado. También se puede "
                      "más tarde, desde FreeWorks > Probar FreeWorks con esta versión.")
TEST_MODE_BUTTON = "Probar ahora"


def _start_test_mode():
    try:
        from swui.fork import modo_prueba

        modo_prueba.start_with_gui(ask=False)
    except Exception:
        FreeCAD.Console.PrintError("[FreeWorks] Modo de prueba:\n%s\n" % traceback.format_exc())


# --- Arranque ------------------------------------------------------------------------------------------------


def run_startup():
    """Corre los chequeos de arranque (cada uno protegido) y después el aviso de versión. Nunca lanza."""
    t0 = time.perf_counter()
    # con el aviso de versión por salir, lo que falle al arrancar va adentro de ese aviso: UNA sola ventana
    _state["quiet"] = version_warning_due()
    try:
        for key, e in list(_registry.items()):
            if e["when"] == "arranque" and e["state"] is None:
                try:
                    run(key)
                except Exception:
                    pass
    finally:
        _state["quiet"] = False
    if not version_tested() or any(e["state"] in (FAIL, ERROR) for e in _registry.values()):
        _store_report_later()  # solo si hay algo que contar: no se reescribe la configuración en cada arranque
    try:
        warn_version()
    except Exception:
        FreeCAD.Console.PrintLog("[FreeWorks] Aviso de versión:\n%s\n" % traceback.format_exc())
    _state["startup_ms"] = (time.perf_counter() - t0) * 1000.0  # con el aviso incluido
    _state["startup_done"] = True
    if getattr(FreeCAD, "ActiveDocument", None) is not None:
        _document_checks_later()  # FreeCAD se abrió con un archivo


# --- Con el primer documento abierto ----------------------------------------------------------------------------


class _DocWatch:
    """Avisa cuando se crea o se activa un documento, para los chequeos que necesitan una vista abierta."""

    def slotCreatedDocument(self, _doc):
        _document_checks_later()

    def slotActivateDocument(self, _doc):
        _document_checks_later()


def _pending_document_checks():
    return [k for k, e in _registry.items() if e["when"] == "documento" and e["state"] is None]


def _document_checks_later():
    if _state.get("doc_pending") or not _pending_document_checks() or not _gui_up():
        return
    _state["doc_pending"] = True
    try:
        from swui.compat import QtCore

        QtCore.QTimer.singleShot(1500, run_document_checks)  # que la vista termine de armarse
    except Exception:
        _state["doc_pending"] = False


def run_document_checks():
    """Corre los chequeos "documento" que todavía no decidieron. Nunca lanza."""
    _state["doc_pending"] = False
    for key in _pending_document_checks():
        try:
            run(key)
        except Exception:
            pass
    if not _pending_document_checks() and _state.get("doc_watch") is not None:
        try:
            FreeCAD.removeDocumentObserver(_state["doc_watch"])
        except Exception:
            pass
        _state["doc_watch"] = None


def startup_ms():
    """Lo que tardaron los chequeos de arranque, en milisegundos (None si todavía no corrieron)."""
    return _state["startup_ms"]


# --- Informe -------------------------------------------------------------------------------------------------


def report_text(environment=True):
    """Informe técnico: versión, cada chequeo con su resultado y, si se pide, el entorno (para pegar en una ficha;
    el entorno tarda: no va en el que se guarda solo)."""
    ver = freecad_version()
    lines = ["FreeWorks: compatibilidad con FreeCAD", "=" * 40,
             "FreeCAD: %s (%s)" % (ver or "?", "probada" if version_tested(ver) else "NO probada; probadas: "
                                   + ", ".join(TESTED_VERSIONS)),
             "Chequeos de arranque: %s" % ("%.0f ms" % _state["startup_ms"] if _state["startup_ms"] is not None
                                           else "todavía no corrieron")]
    stored = stored_test_results(ver)
    if stored:
        lines.append("Modo de prueba: probado el %s; apagado por la prueba: %s" % (
            stored.get("fecha", "?"), ", ".join(sorted(_locked)) or "nada"))
    else:
        lines.append("Modo de prueba: todavía no se probó con esta versión")
    lines.append("")
    order = {FAIL: 0, ERROR: 1, None: 2, OK: 3}
    for e in sorted(_registry.values(), key=lambda x: (order.get(x["state"], 2), x["key"])):
        st = e["state"] or {"primer_uso": "sin usar todavía", "documento": "sin documento abierto todavía",
                             "diagnostico": "solo en la prueba completa"}.get(
            e["when"], "sin chequear")
        lines.append("[%s] %s (%s)%s" % (st, e["label"], e["key"], " " + e["issue"] if e["issue"] else ""))
        lines.append("    usa: %s" % e["depends"])
        lines.append("    si falla: %s" % e["fallback"])
        if e["reason"]:
            lines.append("    motivo: %s" % e["reason"])
        if e["detail"]:
            lines += ["    " + x for x in str(e["detail"]).strip().splitlines()[-12:]]
    if not environment:
        return "\n".join(lines)
    try:
        from swui.compat import collect_environment

        lines += ["", "Entorno", "-" * 40]
        rows = collect_environment()
        width = max(len(a) for a, _b in rows) if rows else 0
        lines += ["%-*s : %s" % (width, a, b) for a, b in rows]
    except Exception:
        pass
    return "\n".join(lines)


def _store_report():
    _state["store_pending"] = False
    try:
        _params().SetString("UltimoInforme", report_text(environment=False)[:20000])
    except Exception:
        FreeCAD.Console.PrintLog("[FreeWorks] Informe de compatibilidad:\n%s\n" % traceback.format_exc())


def _store_report_later():
    """Guardar el informe (con el entorno, que tarda) fuera de lo que se mide y del clic del usuario."""
    if _state.get("store_pending"):
        return
    _state["store_pending"] = True
    if _gui_up():
        try:
            from swui.compat import QtCore

            QtCore.QTimer.singleShot(0, _store_report)
        except Exception:
            pass


def flush_report():
    """Guardar ya el informe pendiente (sin ventana no hay reloj que lo haga; también para las pruebas)."""
    if _state.get("store_pending"):
        _store_report()


def show_report():
    """Ventana con el informe y un botón para copiarlo."""
    text = report_text()
    FreeCAD.Console.PrintMessage("\n" + text + "\n")
    if not _gui_up():
        return text
    import FreeCADGui
    from swui.compat import QtWidgets

    dlg = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    dlg.setObjectName("SWUI_CompatReportDialog")
    dlg.setWindowTitle("Compatibilidad con FreeCAD")
    dlg.resize(680, 480)
    lay = QtWidgets.QVBoxLayout(dlg)
    field = QtWidgets.QPlainTextEdit(text)
    field.setReadOnly(True)
    font = field.font()
    font.setFamily("Consolas")
    field.setFont(font)
    lay.addWidget(field)
    row = QtWidgets.QHBoxLayout()
    copy = QtWidgets.QPushButton("Copiar")
    close = QtWidgets.QPushButton("Cerrar")
    row.addWidget(copy)
    row.addStretch(1)
    row.addWidget(close)
    lay.addLayout(row)

    def do_copy():
        QtWidgets.QApplication.clipboard().setText(text)
        copy.setText("Copiado")

    copy.clicked.connect(do_copy)
    close.clicked.connect(dlg.close)
    _state["dialogs"] = [d for d in _state["dialogs"] if _alive(d)] + [dlg]
    dlg.show()
    return text


class _ReportCommand:
    def GetResources(self):
        return {"MenuText": "Compatibilidad con FreeCAD...",
                "ToolTip": "Qué funciones de FreeWorks funcionan con esta versión de FreeCAD y cuáles quedaron "
                           "apagadas (con lo de FreeCAD en su lugar); con botón para copiar el informe."}

    def IsActive(self):
        return True

    def Activated(self):
        show_report()


TEST_MODE_COMMAND = "SWUI_CompatTestMode"


class _TestModeCommand:
    def GetResources(self):
        return {"MenuText": "Probar FreeWorks con esta versión...",
                "ToolTip": "Prueba todas las funciones de FreeWorks en un FreeCAD aparte, que no se ve (unos 15 "
                           "minutos); al terminar dice qué funciona y apaga lo que no."}

    def IsActive(self):
        try:
            from swui.fork import modo_prueba

            return not modo_prueba.running()
        except Exception:
            return False

    def Activated(self):
        try:
            from swui.fork import modo_prueba

            modo_prueba.start_with_gui(ask=True)
        except Exception:
            FreeCAD.Console.PrintError("[FreeWorks] Modo de prueba:\n%s\n" % traceback.format_exc())


# --- Chequeos de arranque propios (lo que no es de una función sola) --------------------------------------------


def _check_tree():
    from swui.fork import fc_internals as fci

    if fci.main_window() is None:
        return None
    if fci.tree_widgets():
        return True
    return False, "no se encontró el árbol de FreeCAD (%s)" % fci.TREE_CLASS, ""


def _check_task_view():
    from swui.fork import fc_internals as fci

    if fci.main_window() is None:
        return None
    if fci.task_view() is not None:
        return True
    return False, "no se encontró el panel de Tareas de FreeCAD (%s)" % fci.TASK_VIEW_CLASS, ""


def _register_base():
    register("arbol", "Árbol de operaciones estilo SW", "la clase Gui::TreeWidget del árbol de FreeCAD",
             "lo del árbol estilo SW (barra de retroceso, arrastrar, franja de arriba...) puede fallar; por ahora "
             "solo se avisa", check=_check_tree, when="arranque", issue="#151", warn_only=True)
    register("panel_tareas_vista", "Paneles dentro del panel de Tareas",
             "la clase Gui::TaskView::TaskView del panel de Tareas",
             "los paneles de FreeWorks dentro del croquis quedan apagados (se usan los de FreeCAD) y la esquina de "
             "confirmación puede no mostrarse", check=_check_task_view, when="arranque", issue="#157",
             warn_only=True)
    from swui.fork import fc_internals as fci

    register("vista3d", "Funciones de FreeWorks en la vista 3D",
             "las clases Gui::View3DInventor y Gui::View3DInventorViewer de la vista 3D de FreeCAD",
             "lo que FreeWorks agrega en la vista 3D (cotas con doble clic, clic para elegir y soltar, teclas de "
             "vista, barra de vista, deshacer por vista...) puede no funcionar; la vista de FreeCAD sigue igual",
             check=fci.check_view3d, when="documento", warn_only=True)
    register("ensamblaje_interno", "Relaciones de posición estilo SW y ayudas del ensamblaje",
             "funciones del banco Ensamblaje de FreeCAD por dentro (UtilsAssembly, JointObject y su Joint.execute, "
             "CommandCreateJoint, CommandInsertLink)",
             "las uniones de FreeCAD (en el menú al lado de Relación de posición), sin reparar referencias, sin "
             "Fijar/Flotar, matrices ni geometría de referencia de FreeWorks",
             check=fci.check_assembly, when="arranque", issue="#156")
    register("chapa_sheetmetal", "Chapa de FreeWorks (Brida base, Brida de arista, Dobladillo, desarrollo, DXF)",
             "clases y funciones del addon SheetMetal por dentro (SMBaseBend, SMBendWall, SMHem, SMUnfold y su "
             "execute, SketchOnSheetMetal, el cálculo del espesor, la cara de arriba del desarrollo)",
             "los comandos del banco SheetMetal (Ver > Bancos de trabajo > SheetMetal)",
             check=fci.check_sheetmetal, when="arranque")
    register("caja_medida", "Caja del largo en el croquis 3D", "la caja de medida Gui::QuantitySpinBox de FreeCAD",
             "una caja de texto simple para el largo", check=fci.check_quantity_box, when="arranque")
    register("navegacion_sw", "Giro de la vista como en SW (ruedita, velocidad)",
             "el estilo de navegación SolidWorks de FreeCAD (por el nombre de su clase)",
             "la navegación que tenga elegida FreeCAD, sin el ajuste de giro de FreeWorks",
             check=fci.check_navigation_style, when="arranque")


def install():
    """Registrar el comando y programar los chequeos de arranque. Va primero en swui.fork.install."""
    t0 = time.perf_counter()
    try:
        import FreeCADGui

        FreeCADGui.addCommand(COMMAND, _ReportCommand())
    except Exception:
        pass  # ya registrado o sin interfaz
    try:
        import FreeCADGui

        FreeCADGui.addCommand(TEST_MODE_COMMAND, _TestModeCommand())
    except Exception:
        pass
    if not is_test_child() and not _locked:
        stored = stored_test_results()
        if stored:
            lock_results(stored)  # lo que el modo de prueba apagó con esta versión sigue apagado
    _register_base()
    if _gui_up() and _state["timer"] is None:
        from swui.compat import QtCore

        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.setInterval(STARTUP_DELAY_MS)
        timer.timeout.connect(run_startup)
        timer.start()
        _state["timer"] = timer
    if _gui_up() and _state.get("doc_watch") is None:
        try:
            _state["doc_watch"] = _DocWatch()
            FreeCAD.addDocumentObserver(_state["doc_watch"])
        except Exception:
            _state["doc_watch"] = None
    if _gui_up() and not _state.get("mdi_watch"):
        # una hoja de plano se abre en su ventana sin crear ni activar un documento: mirar también al cambiar de
        # ventana (si ya no queda nada por decidir, _document_checks_later no hace nada)
        try:
            import FreeCADGui

            from swui.compat import QtWidgets

            area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
            area.subWindowActivated.connect(lambda _w: _document_checks_later())
            _state["mdi_watch"] = True
        except Exception:
            pass
    _state["install_ms"] = (time.perf_counter() - t0) * 1000.0
