# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Instalación de cero (18/11): FreeWorks como corresponde desde el PRIMER arranque.

Con una configuración de FreeCAD nueva (instalación nueva, o se borró la carpeta de configuración), FreeWorks
recién se ponía como banco de arranque la primera vez que alguien lo elegía (always_swui.install corre en
Initialize), y el asistente de primer arranque de FreeCAD ("Welcome to FreeCAD") grababa el idioma "English"
porque el parámetro estaba vacío: el primer arranque quedaba en Part Design, en inglés y con las barras de
FreeCAD (lo vio el usuario el 17/11 al reinstalar). Se arreglaba solo reiniciando.

Esto corre desde InitGui.py al arrancar FreeCAD (antes de que FreeCAD active el banco de arranque y muestre el
asistente) y, solo si "Usar siempre FreeWorks" está activo:
  - pone FreeWorks como banco de arranque (lo mismo que always_swui.set_autoload, con su respaldo);
  - anota ocultas las barras generales de FreeCAD que todavía no tienen nada anotado;
  - si el idioma de FreeCAD no está elegido, lo pone en castellano (el asistente lo muestra elegido), una sola vez
    por configuración. Un idioma ya elegido no se toca nunca.
  - Esc nunca sale del croquis, como SW (decisión del usuario del 21/11; #111): apaga la casilla nativa del croquis
    "Esc puede salir del modo de edición" (LeaveSketchWithEscape), una sola vez por configuración: si después el
    usuario la vuelve a prender en Preferencias > Croquis, queda prendida.

Y siempre (aunque no se use siempre FreeWorks), desde el instalador con un clic (01/12, plan aprobado por el usuario):
  - el repositorio de FreeWorks (rama "release") en los Repositorios personalizados del Administrador de complementos,
    para que avise las versiones nuevas a quien lo instaló con el instalador o copiando la carpeta. Una sola vez por
    configuración, si falta, y solo si FreeWorks está en la carpeta de complementos con el nombre "FreeWorks" (como
    lo deja el Administrador): una copia de desarrollo (otra carpeta, como la del usuario) no lo agrega, porque el
    Administrador ofrecería instalar una segunda copia.
"""

import os

import FreeCAD

GENERAL = "User parameter:BaseApp/Preferences/General"
LANGUAGE_KEY = "Language"
LANGUAGE = "Spanish (Argentina)"  # nombre que usa FreeCAD 1.1.4 (el que eligió el usuario)
OWN = "User parameter:BaseApp/Preferences/Mod/SWUI"
LANGUAGE_DONE = "FirstRunLanguage"  # el idioma se revisa UNA vez por configuración (revisión del 18/11, hallazgo 10)
TOOLBARS = "User parameter:BaseApp/MainWindow/Toolbars"
# barras generales de FreeCAD (nombres internos de 1.1.4) que FreeWorks no muestra; "Workbench" es el selector
SKETCHER = "User parameter:BaseApp/Preferences/Mod/Sketcher"
ESC_LEAVES = "LeaveSketchWithEscape"  # casilla nativa "Esc puede salir del modo de edición del croquis"
ESC_DONE = "FirstRunSketchEsc"  # se apaga UNA vez por configuración (21/11)
ESC_CHANGED = "FirstRunSketchEscChanged"  # la apagó FreeWorks (no el usuario): solo entonces se vuelve a prender
HIDDEN_TOOLBARS = ("File", "Edit", "Clipboard", "Workbench", "Macro", "View", "Individual Views", "Structure", "Help")
ADDONS = "User parameter:BaseApp/Preferences/Addons"  # preferencias del Administrador de complementos (1.1.4)
CUSTOM_REPOS = "CustomRepositories"  # renglones "url rama" (addonmanager_workers_startup._get_custom_addons)
REPO_URL = "https://github.com/wally88ar-coder/FreeWorks"
REPO_BRANCH = "release"
INSTALLED_NAME = "FreeWorks"  # carpeta que usa el Administrador (último pedazo de la URL)
REPO_DONE = "FirstRunRepository"  # se revisa UNA vez por configuración


def _url_as_read(line):
    """La URL de un renglón tal como la saca el Administrador al arrancar (_get_custom_addons, 1.1.4): lo de antes
    del primer espacio (todo, si no hay espacio), sin una "/" final y cortada en ".git". Un renglón que el Administrador
    lee mal (tabulador, espacio adelante, ".GIT") no cuenta como presente: así el de FreeWorks igual queda bien."""
    line = line.rstrip("\r")
    url = line.split(" ")[0] if " " in line else line
    if url.endswith("/"):
        url = url[:-1]
    return url.split(".git")[0]


def merge_repository(text):
    """Texto de CustomRepositories con el repositorio de FreeWorks agregado al final. None si ya estaba (con
    cualquier rama; GitHub no distingue mayúsculas): lo que eligió el usuario no se toca, ni sus renglones vacíos."""
    text = text or ""
    for ln in text.split("\n"):
        if _url_as_read(ln).lower() == REPO_URL.lower():
            return None
    if text.strip() and not text.endswith("\n"):
        text += "\n"
    elif not text.strip():
        text = ""
    return text + "%s %s" % (REPO_URL, REPO_BRANCH)


def installed_as_addon(package_dir=None, mod_dir=None):
    """¿FreeWorks está en la carpeta de complementos del usuario con el nombre que usa el Administrador?"""
    if package_dir is None:
        package_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if mod_dir is None:
        mod_dir = os.path.join(FreeCAD.getUserAppDataDir(), "Mod")
    package_dir = os.path.normcase(os.path.normpath(package_dir))
    return package_dir == os.path.normcase(os.path.normpath(os.path.join(mod_dir, INSTALLED_NAME)))


def apply_repository(package_dir=None, mod_dir=None, own=None, addons=None):
    """El repositorio de FreeWorks en el Administrador de complementos (ver arriba). True si lo agregó.
    own / addons: grupos de parámetros (por omisión los de FreeCAD; las pruebas pasan unos propios)."""
    own = own if own is not None else FreeCAD.ParamGet(OWN)
    if own.GetBool(REPO_DONE, False):
        return False
    if not installed_as_addon(package_dir, mod_dir):
        return False  # copia de desarrollo: no se marca hecho, por si después se instala bien
    addons = addons if addons is not None else FreeCAD.ParamGet(ADDONS)
    merged = merge_repository(addons.GetString(CUSTOM_REPOS, ""))
    if merged is not None:
        addons.SetString(CUSTOM_REPOS, merged)
    own.SetBool(REPO_DONE, True)  # después de escribir: si algo falla antes, se intenta de nuevo al otro arranque
    return merged is not None


def apply():
    """Lo del primer arranque. Devuelve qué cambió (lista de textos), para el registro y las pruebas."""
    from swui.fork import always_swui

    changed = []
    try:
        if apply_repository():
            changed.append("repositorio")
    except Exception as exc:  # nunca frena el arranque
        FreeCAD.Console.PrintLog("[SWUI fork] repositorio de FreeWorks: %s\n" % exc)
    if not always_swui.enabled():
        return changed
    general = FreeCAD.ParamGet(GENERAL)
    if general.GetString(always_swui.AUTOLOAD, "") != always_swui.WB_NAME:
        always_swui.set_autoload(True)
        changed.append("banco de arranque")
    # barras: FreeCAD recuerda en la configuración cuáles se ven; con una nueva no hay nada y muestra todas (layout
    # las oculta al entrar, pero en el primer arranque FreeCAD las vuelve a mostrar después: medido el 18/11, #101).
    # Se anotan ocultas solo las que no tienen nada anotado: lo que eligió el usuario no se toca.
    bars = FreeCAD.ParamGet(TOOLBARS)
    known = set(bars.GetBools())
    for name in HIDDEN_TOOLBARS:
        if name not in known:
            bars.SetBool(name, False)
            changed.append("barra " + name)
    own = FreeCAD.ParamGet(OWN)
    if not own.GetBool(LANGUAGE_DONE, False):
        # una sola vez: si después alguien vacía el idioma a propósito (FreeCAD toma el del sistema), no se insiste
        own.SetBool(LANGUAGE_DONE, True)
        if not general.GetString(LANGUAGE_KEY, ""):
            general.SetString(LANGUAGE_KEY, LANGUAGE)
            changed.append("idioma")
    if apply_esc():
        changed.append("Esc en el croquis")
    return changed


def apply_esc():
    """Esc nunca sale del croquis (decisión del usuario del 21/11): apaga la casilla nativa una sola vez por
    configuración. True si la cambió."""
    own = FreeCAD.ParamGet(OWN)
    if own.GetBool(ESC_DONE, False):
        return False
    own.SetBool(ESC_DONE, True)
    sk = FreeCAD.ParamGet(SKETCHER)
    if not sk.GetBool(ESC_LEAVES, True):
        return False
    sk.SetBool(ESC_LEAVES, False)
    own.SetBool(ESC_CHANGED, True)
    return True


def release_toolbars():
    """Al dejar de usar siempre FreeWorks: las barras generales de FreeCAD vuelven a estar a la vista en los otros
    bancos (en FreeWorks las sigue ocultando layout.enter), y Esc vuelve a salir del croquis como en FreeCAD (si lo
    había apagado FreeWorks; la próxima vez que se use siempre FreeWorks se apaga de nuevo)."""
    bars = FreeCAD.ParamGet(TOOLBARS)
    for name in HIDDEN_TOOLBARS:
        bars.SetBool(name, True)
    own = FreeCAD.ParamGet(OWN)
    if own.GetBool(ESC_CHANGED, False):
        FreeCAD.ParamGet(SKETCHER).SetBool(ESC_LEAVES, True)
    own.SetBool(ESC_CHANGED, False)
    own.SetBool(ESC_DONE, False)
