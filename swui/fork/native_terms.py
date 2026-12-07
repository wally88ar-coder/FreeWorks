# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Términos de SOLIDWORKS 2018 en los diálogos de FreeCAD que quedan nativos:
Saliente/Corte barrido, Hélice, Plano / Eje / Punto de referencia, y la caja
"vista previa" que FreeCAD agrega a varios diálogos.

Como swui/feature_terms.py del original (que hace lo mismo con Extruir y
Revolución), solo cambia textos: los diálogos y su lógica siguen siendo de
FreeCAD. Diferencias: los textos de acá ya están en castellano (el fork es en
castellano) y las listas se traducen por texto, no por posición, porque varias
cambian de largo según el croquis (ejes del croquis, referencias agregadas).
Un texto que no está en la tabla queda como lo puso FreeCAD.

Además, "selección siempre activa" donde FreeCAD la deja apagada: en el
barrido con el perfil ya elegido, el botón del trayecto queda prendido para
que el próximo clic en el croquis del trayecto lo tome (como SW, que pasa solo
a la casilla Trayecto).
"""

import traceback

import FreeCAD
import FreeCADGui

from swui.compat import QtCore, QtWidgets

WB_NAME = "LikeSolidWorksUIWorkbench"
POLL_MS = 400

# root (objectName en Windows usa "__"): {"title", "labels": {objectName: texto}, "combos": {objectName: {texto: texto}}}
DIALOGS = {
    "PartDesignGui::TaskPipeParameters": {
        "labels": {
            "groupprofile": "Perfil",
            "buttonProfileBase": "Elegir perfil",
            "label_2": "Esquinas:",
            "groupBox": "Trayecto",
            "buttonSpineBase": "Elegir trayecto",
            "buttonRefAdd": "Agregar aristas",
            "buttonRefRemove": "Quitar aristas",
        },
        "combos": {
            "comboBoxTransition": {"Transformado": "Transformadas", "Transformed": "Transformadas",
                                   "Right corner": "En ángulo recto", "Round corner": "Redondeadas"},
        },
    },
    "PartDesignGui::TaskPipeOrientation": {
        "labels": {"label_2": "Tipo de orientación/torsión:"},
        "combos": {
            "comboBoxMode": {"Estándar": "Seguir trayecto", "Standard": "Seguir trayecto",
                             "Fijo": "Mantener normal constante", "Fixed": "Mantener normal constante",
                             "Ángulo fijo": "Frenet", "Frenet": "Frenet",
                             "Auxiliar": "Curva guía auxiliar", "Auxiliary": "Curva guía auxiliar",
                             "Binormal": "Binormal"},
        },
    },
    "PartDesignGui::TaskPipeScaling": {
        "labels": {"label_2": "Secciones:"},
        "combos": {
            "comboBoxScaling": {"Constante": "Una sola sección", "Constant": "Una sola sección",
                                "Multisección": "Varias secciones", "Multisection": "Varias secciones"},
        },
    },
    "PartDesignGui::TaskHelixParameters": {
        "labels": {
            "labelAxis": "Eje:",
            "labelInputMode": "Definido por:",
            "labelPitch": "Paso:",
            "labelHeight": "Altura:",
            "labelTurns": "Revoluciones:",
            "labelConeAngle": "Ángulo de cono:",
            "labelGrowth": "Incremento por vuelta:",
            "checkBoxLeftHanded": "Sentido antihorario (rosca izquierda)",
            "checkBoxReversed": "Invertir dirección",
        },
        "combos": {
            "axis": {"Normal al  boceto": "Normal al croquis", "Normal al boceto": "Normal al croquis",
                     "Normal sketch axis": "Normal al croquis",
                     "Eje vertical del croquis": "Eje vertical del croquis",
                     "Eje horizontal del croquis": "Eje horizontal del croquis",
                     "Eje X base": "Eje X", "Eje Y base": "Eje Y", "Eje Z base": "Eje Z",
                     "Seleccionar referencia…": "Elegir arista o eje…",
                     "Select reference…": "Elegir arista o eje…"},
            "inputMode": {"Paso-Altura-Ángulo": "Altura y paso",
                          "Paso-Vueltas-Ángulo": "Paso y revolución",
                          "Altura-Vueltas-Ángulo": "Altura y revolución",
                          "Paso-Altura-Incremento": "Altura y paso variable"},
        },
    },
    "PartGui::TaskAttacher": {
        "labels": {
            "label": "Tipo de relación:",
            "labelOffsetX": "En X:",
            "labelOffsetY": "En Y:",
            "labelOffsetZ": "En Z (desfase):",
            "labelRoll": "Giro en X:",
            "labelPitch": "Giro en Y:",
            "labelYaw": "Giro en Z:",
            "checkBoxFlip": "Invertir lado",
        },
        "combos": {},
    },
    # Extruir / Extruir corte: los botones de "Hasta la superficie" y "Hasta el sólido" quedan en
    # inglés en FreeCAD 1.1.4 (#27); el resto del panel lo traduce swui/feature_terms.py
    "PartDesignGui::TaskPadPocketParameters": {
        "labels": {
            "buttonFace": "Elegir cara",
            "buttonFace2": "Elegir cara",
            "buttonShape": "Elegir sólido",
            "buttonShape2": "Elegir sólido",
        },
        "combos": {},
    },
    "PartDesignGui::TaskPreviewParameters": {
        "labels": {
            "showFinalCheckBox": "Mostrar el resultado final",
            "showTransparentPreviewCheckBox": "Mostrar la vista previa superpuesta",
        },
        "combos": {},
    },
}


# Encabezados de las cajas del panel de tareas que FreeCAD 1.1.4 deja en inglés (vistos con el
# mouse en el barrido, 2026-10-30). Textos de SW 2018 donde los hay.
HEADERS = {
    "Pipe Parameters": "Perfil y trayecto",
    "Pipe parameters": "Perfil y trayecto",
    "Section Orientation": "Opciones",
    "Section orientation": "Opciones",
    "Section Transformation": "Transformación de la sección",
    "Helix parameters": "Parámetros de hélice",
    "Helix Parameters": "Parámetros de hélice",
    # FreeCAD traduce Pocket como "vaciado"; en SW Vaciado es otra operación (Shell)
    "Parámetros de vaciado": "Parámetros de corte",
    "Pocket parameters": "Parámetros de corte",
    # #166 (lo vio el álbum de referencia, 6/12): FreeCAD 1.1.4 los deja en inglés
    "Revolution Parameters": "Parámetros de revolución",
    "Revolution parameters": "Parámetros de revolución",
    "Groove Parameters": "Parámetros de revolución de corte",
    "Groove parameters": "Parámetros de revolución de corte",
}


def translate_headers(mw):
    """
    Encabezados del panel de tareas en castellano (solo los de la tabla). El encabezado de
    cada caja es un botón (QSint::ActionLabel), no una etiqueta: se miran los dos.
    """
    for kind in (QtWidgets.QLabel, QtWidgets.QAbstractButton):
        for widget in mw.findChildren(kind):
            text = widget.text()
            if text in HEADERS:
                widget.setText(HEADERS[text])


def root_names(name):
    """FreeCAD en Windows usa '__' en vez de '::' en los objectName."""
    return (name, name.replace("::", "__"))


def translate_items(items, table):
    """Textos de una lista -> los de SW; los que no están en la tabla quedan igual."""
    return [table.get(t, t) for t in items]


def _apply_root(root, spec):
    for name, text in spec["labels"].items():
        for w in root.findChildren(QtWidgets.QWidget, name):
            if isinstance(w, QtWidgets.QGroupBox):
                if w.title() != text:
                    w.setTitle(text)
            elif hasattr(w, "setText") and hasattr(w, "text"):
                # el botón de una referencia cambia su texto mientras elige ("Selecting…"): no pisar eso
                busy = isinstance(w, (QtWidgets.QPushButton, QtWidgets.QToolButton)) and w.isChecked()
                if w.text() != text and not busy:
                    w.setText(text)
    for name, table in spec["combos"].items():
        for combo in root.findChildren(QtWidgets.QComboBox, name):
            for i in range(combo.count()):
                old = combo.itemText(i)
                new = table.get(old, old)
                if new != old:
                    combo.setItemText(i, new)


def _path_active(root):
    """Barrido: si el perfil ya está y el trayecto no, dejar prendido "Elegir trayecto"."""
    if root.property("swui_path_armed"):
        return
    try:
        vp = FreeCADGui.ActiveDocument.getInEdit()
        obj = vp.Object if vp is not None else None
    except Exception:
        obj = None
    if obj is None or not hasattr(obj, "Spine") or obj.Spine or not obj.Profile:
        return
    for button in root.findChildren(QtWidgets.QAbstractButton, "buttonSpineBase"):
        if not button.isEnabled() or not button.isVisible():
            return  # todavía armándose: probar en el próximo tick (antes se daba por hecho)
        if button.isCheckable() and not button.isChecked():
            button.click()
        root.setProperty("swui_path_armed", True)


# --- Chequeo de compatibilidad (fase 6): ¿siguen estando los paneles y campos que se renombran? ------------------

CHECK = "textos_paneles"
# tipo del objeto en edición -> panel de FreeCAD que abre (en 1.1.4); sus campos están en las tablas de este
# módulo o en las de swui/feature_terms.py (del original, que se chequea desde acá)
EXPECT = {
    "PartDesign::Pad": "PartDesignGui::TaskPadPocketParameters",
    "PartDesign::Pocket": "PartDesignGui::TaskPadPocketParameters",
    "PartDesign::Revolution": "PartDesignGui::TaskRevolutionParameters",
    "PartDesign::Groove": "PartDesignGui::TaskRevolutionParameters",
    "PartDesign::AdditivePipe": "PartDesignGui::TaskPipeParameters",
    "PartDesign::SubtractivePipe": "PartDesignGui::TaskPipeParameters",
    "PartDesign::AdditiveHelix": "PartDesignGui::TaskHelixParameters",
    "PartDesign::SubtractiveHelix": "PartDesignGui::TaskHelixParameters",
}
# (Plano / Eje / Punto no van: en FreeWorks abren el panel SW propio; el TaskAttacher de FreeCAD sale solo en
# lugares de FreeCAD sin panel SW y su tabla queda sin chequeo propio: si cambia, quedan sus textos)
MIN_TICKS = 4  # el panel tarda en armarse: recién después de ~1,6 s abierto se puede decir que no está
_seen = {"obj": None, "ticks": 0, "root": "", "found": "", "names": [], "missing": []}


def _field_names(root):
    """Los campos del panel cuyos textos cambia FreeWorks (etiquetas y listas): todos tienen que estar (y las
    listas que se traducen por posición, con la misma cantidad de opciones)."""
    spec = DIALOGS.get(root, {})
    names = set(spec.get("labels", {})) | set(spec.get("combos", {}))
    try:
        from swui import feature_terms as ft

        for spec in ft.SPECS:
            if spec.get("root") == root:
                names |= set(spec.get("labels", {})) | set(spec.get("combos", {}))
    except Exception:
        pass
    return names


def _combo_counts(root):
    """Listas que feature_terms traduce por posición: {nombre: cantidad de opciones esperada} (si FreeCAD cambia
    la cantidad, feature_terms no las toca y quedan las de FreeCAD: #154 en 26.3)."""
    out = {}
    try:
        from swui import feature_terms as ft

        for spec in ft.SPECS:
            if spec.get("root") == root:
                out.update({k: len(v) for k, v in spec.get("combos", {}).items() if isinstance(v, (list, tuple))})
    except Exception:
        pass
    return out


def _look(mw, obj):
    """Mira el panel abierto para el chequeo: ¿está la raíz que se espera y alguno de sus campos?"""
    root = EXPECT.get(getattr(obj, "TypeId", ""))
    if root is None:
        return
    key = (obj.Document.Name, obj.Name)
    if _seen["obj"] != key:
        _seen.update(obj=key, ticks=0, root=root, found="", names=[], missing=[])
    _seen["ticks"] += 1
    fields = _field_names(root)
    for rn in root_names(root):
        for w in mw.findChildren(QtWidgets.QWidget, rn):
            missing = sorted(f for f in fields if not w.findChildren(QtWidgets.QWidget, f))
            for name, n in _combo_counts(root).items():
                box = w.findChild(QtWidgets.QComboBox, name)
                if box is not None and box.count() != n:
                    missing.append("%s (%d opciones; se esperaban %d)" % (name, box.count(), n))
            if not missing:
                _seen["found"] = "campos"
                return
            _seen["found"], _seen["missing"] = "faltan campos", missing
    if _seen["ticks"] >= MIN_TICKS:
        import re

        pat = re.compile(r"^(PartDesignGui|PartGui|TechDrawGui)(::|__)Task")
        _seen["names"] = sorted({w.objectName() for w in mw.findChildren(QtWidgets.QWidget)
                                 if pat.match(w.objectName() or "")})


def _check_panels():
    if not _seen["root"]:
        return None
    if _seen["found"] == "campos":
        return True
    if _seen["ticks"] < MIN_TICKS:
        return None
    if _seen["found"]:
        return (False, "al editar %s, el panel %s cambió" % (_seen["obj"][1], _seen["root"]),
                "campos que no están o cambiaron: %s" % ", ".join(_seen["missing"]))
    return (False, "al editar %s no se encontró el panel %s" % (_seen["obj"][1], _seen["root"]),
            "paneles de FreeCAD a la vista: %s" % (", ".join(_seen["names"]) or "-"))


def register_check():
    from swui.fork import compat_check

    compat_check.register(CHECK, "Términos de SW en los paneles de FreeCAD",
                          "los paneles de FreeCAD (Extruir, Revolución, Barrido, Hélice, Plano...) por el nombre de su "
                          "clase y de sus campos",
                          "los textos de FreeCAD (en castellano, sin los términos de SW)", check=_check_panels,
                          issue="#154", warn_only=True)


def _in_edit():
    try:
        vp = FreeCADGui.ActiveDocument.getInEdit()
        return vp.Object if vp is not None else None
    except Exception:
        return None


def tick():
    try:
        if FreeCADGui.activeWorkbench().name() != WB_NAME or not FreeCADGui.Control.activeDialog():
            if _seen["obj"] is not None:
                _seen.update(obj=None, ticks=0)  # sin panel: la próxima edición cuenta de nuevo (revisión del paso 3)
            return
    except Exception:
        return
    try:
        mw = FreeCADGui.getMainWindow()
        from swui.fork import compat_check

        if compat_check.state(CHECK) is None:
            # aparte: un problema del chequeo no tiene que apagar los términos SW (revisión del paso 3)
            try:
                obj = _in_edit()
                if obj is not None and obj.TypeId in EXPECT:
                    _look(mw, obj)
                    compat_check.use(CHECK)
                elif obj is None:
                    _seen.update(obj=None, ticks=0)  # terminó la edición: contar de nuevo la próxima
            except Exception:
                FreeCAD.Console.PrintLog("[SWUI fork] Chequeo de textos:\n%s\n" % traceback.format_exc())
        translate_headers(mw)
        for name, spec in DIALOGS.items():
            for root_name in root_names(name):
                for root in mw.findChildren(QtWidgets.QWidget, root_name):
                    _apply_root(root, spec)
                    if name == "PartDesignGui::TaskPipeParameters":
                        _path_active(root)
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Términos SW en diálogos:\n%s\n" % traceback.format_exc())
        _timer.stop()


_timer = None


# Nombres en el árbol que la tabla del original no trae (quedaba "AdditiveHelix"). SW arma la
# hélice como curva + barrido; acá es una operación sola, con el nombre del botón.
# Clave alemana como las del original (i18n.tree busca "Baum|<clave>" en cada idioma).
TREE_NAMES = {
    "PartDesign::AdditiveHelix": ("Helix", {"en": "Helix", "es": "Hélice"}),
    "PartDesign::SubtractiveHelix": ("Helix-Schnitt", {"en": "Cut-Helix", "es": "Cortar-Hélice"}),
}


def add_tree_names():
    from swui import i18n, naming
    langs = i18n.languages()
    for type_id, (key, names) in TREE_NAMES.items():
        naming.FEATURE_NAMES.setdefault(type_id, key)
        for code, mod in langs.items():
            mod.TEXTS.setdefault(i18n.TREE + key, names.get(code, names["en"]))


def install():
    global _timer
    register_check()
    add_tree_names()
    if _timer is None:
        _timer = QtCore.QTimer()
        _timer.setInterval(POLL_MS)
        _timer.timeout.connect(tick)
        _timer.start()
