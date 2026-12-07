# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Álbum de referencia (fase 6, paso 5; aprobado por el usuario el 6/12/2026).

Para el día en que no haya SolidWorks para comparar: una página con las pantallas principales de FreeWorks, cada
una al lado de la misma pantalla en SolidWorks 2018 (misma pieza, mismo paso), y, después de un modo de prueba con
otra versión de FreeCAD, una tercera columna con cómo se ve en esa versión.

- Las capturas de FreeWorks aprobadas por el usuario están en `tools/fork/pruebas/capturas/aprobadas/` (las saca
  `prueba_ventana_capturas.py`, que también las compara en la batería).
- Las de SolidWorks NO van al repositorio (son pantallas de Dassault): quedan en una carpeta de la PC
  (`carpeta_sw()`), con una copia aparte que guarda el usuario.
- El modo de prueba corre `prueba_ventana_capturas.py` con FW_ALBUM_SALIDA: deja cada captura de esa versión y
  `album.json` ({clave: {"fraccion": parte distinta de la aprobada o None, "error": texto}}) en `carpeta_version()`.
  Comparar lo hace la prueba (tiene la ventana y sabe qué zona no se compara); acá solo se lee y se arma la página.
  Una pantalla que cambió NO apaga nada: el aspecto lo juzga una persona.

Funciones públicas (la ventana del resultado y el menú solo las llaman): `armar_pagina`, `resumen`, `abrir`.
"""

import html
import json
import math
import os
import pathlib

import FreeCAD

ADDON = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PARAM = "User parameter:BaseApp/Preferences/Mod/SWUI/Album"
DATOS = "album.json"
# parte de la pantalla (sin la vista 3D ni la barra de estado) que tiene que cambiar para marcarla: 0,1 %, elegido por
# el usuario el 7/12. Más ancho que el de la batería (prueba_ventana_capturas.TOLERANCIA, 0,02 %) a propósito: en 26.3
# una raya de 1 píxel en la cinta (0,03-0,06 %) marcaba 31 de 32 pantallas. En 1.1.4, entre dos corridas, 0,00 %; un
# texto cambiado en un panel, 0,11 % (se sigue marcando)
UMBRAL = 0.001

# (clave, sección, título, cómo se saca la de SolidWorks: la misma pieza y el mismo paso que la de FreeWorks)
PIEZA = "pieza: prisma de 40 x 30 x 20 mm con un agujero pasante de Ø6 a (10, 5) del centro"
PANTALLAS = [
    ("cinta_00_Operaciones", "Interfaz", "Cinta: Operaciones", "pieza nueva vacía, pestaña Operaciones al frente"),
    ("cinta_01_Croquis", "Interfaz", "Cinta: Croquis", "pieza nueva vacía, pestaña Croquis al frente"),
    ("cinta_02_Evaluar", "Interfaz", "Cinta: Evaluar", "pieza nueva vacía, pestaña Evaluar al frente"),
    ("cinta_03_Chapa", "Interfaz", "Cinta: Chapa", "pieza nueva vacía, pestaña Chapa metálica al frente"),
    ("cinta_04_Piezassoldadas", "Interfaz", "Cinta: Piezas soldadas",
     "pieza nueva vacía, pestaña Piezas soldadas al frente"),
    ("cinta_05_Ver", "Interfaz", "Cinta: Ver", "pieza nueva vacía, pestaña Ver al frente (si no está, la barra Ver)"),
    ("cinta_06_Ensamblaje", "Interfaz", "Cinta: Ensamblaje", "ensamblaje nuevo vacío, pestaña Ensamblaje al frente"),
    ("cinta_07_Dibujo", "Interfaz", "Cinta: Dibujo", "dibujo nuevo vacío, pestaña Diseño de dibujo al frente"),
    ("arbol_operaciones", "Interfaz", "Árbol de operaciones",
     "pieza: croquis rectangular de 60 x 40 extruido 20, un corte y un redondeo; vista isométrica"),
    ("menu_operacion_arbol", "Interfaz", "Clic derecho en una operación del árbol",
     "pieza de 60 x 40 x 20 extruida, clic derecho sobre Extruir1 en el árbol"),
    ("menu_cara_vista", "Interfaz", "Clic derecho en una cara", "la misma pieza, clic derecho sobre la cara de arriba"),
    ("croquis_colores", "Croquis", "Croquis abierto: definido y sin definir",
     "croquis en Planta con un rectángulo de 60 x 40 desde el origen con una sola cota (60): unas líneas en negro y "
     "otras en azul"),
    ("croquis_relaciones", "Croquis", "Croquis: elegir dos líneas (relaciones)",
     "el mismo croquis, con dos líneas elegidas: el panel muestra las relaciones que se pueden agregar"),
    ("panel_extruir", "Pieza", "Extruir", "croquis rectangular en Planta, Extruir abierto con la vista previa"),
    ("panel_cortar", "Pieza", "Cortar extruido", PIEZA + "; croquis en la cara de arriba, Cortar extruido abierto"),
    ("panel_revolucion", "Pieza", "Revolución", "croquis con un perfil y una línea constructiva, Revolución abierta"),
    ("panel_redondeo", "Pieza", "Redondeo", PIEZA + "; Redondeo con aristas elegidas"),
    ("panel_chaflan", "Pieza", "Chaflán", PIEZA + "; Chaflán con aristas elegidas"),
    ("panel_matriz_lineal", "Pieza", "Matriz lineal", PIEZA + "; Matriz lineal del agujero"),
    ("panel_matriz_circular", "Pieza", "Matriz circular", PIEZA + "; Matriz circular del agujero"),
    ("panel_simetria", "Pieza", "Simetría", PIEZA + "; Simetría del agujero"),
    ("panel_taladro", "Pieza", "Asistente para taladro", PIEZA + "; Asistente para taladro, pestaña Tipo"),
    ("panel_plano", "Pieza", "Plano de referencia", PIEZA + "; Plano con una cara elegida"),
    ("panel_mover_cara", "Pieza", "Mover cara", PIEZA + "; Mover cara con la cara de arriba elegida"),
    ("panel_brida_base", "Chapa", "Brida base", "croquis abierto (un perfil), Brida base abierta"),
    ("panel_brida_arista", "Chapa", "Brida de arista", "chapa de una brida base, Brida de arista en una arista de arriba"),
    ("chapa_desarrollo", "Chapa", "Chapa desplegada", "la misma chapa con una brida de arista, Aplanar"),
    ("panel_relacion", "Ensamblaje", "Relación de posición", "ensamblaje con dos piezas, Relación de posición abierta"),
    ("dialogo_ecuaciones", "Evaluar", "Ecuaciones", "pieza nueva, Herramientas > Ecuaciones"),
    ("propiedades_fisicas", "Evaluar", "Propiedades físicas", PIEZA + ", de acero; Evaluar > Propiedades físicas"),
    ("medir", "Evaluar", "Medir", PIEZA + "; Evaluar > Medir con dos caras opuestas elegidas"),
    ("panel_miembro", "Piezas soldadas", "Miembro estructural",
     "croquis de un marco rectangular, Miembro estructural abierto"),
]
CLAVES = [p[0] for p in PANTALLAS]


def carpeta_aprobadas():
    return os.path.join(ADDON, "tools", "fork", "pruebas", "capturas", "aprobadas")


def carpeta_sw():
    """La carpeta con las capturas de SolidWorks: la de la preferencia Mod/SWUI/Album > CarpetaSW (sin interfaz:
    se cambia en el editor de parámetros), o la primera que exista de las de siempre; si no hay ninguna, la de la
    carpeta personal (puede no existir: en otra PC no hay)."""
    elegida = FreeCAD.ParamGet(PARAM).GetString("CarpetaSW", "")
    if elegida:
        return elegida
    casa = os.path.join(os.path.expanduser("~"), "FreeWorks-referencias", "SolidWorks")
    for c in (os.path.join("D:" + os.sep, "FreeWorks-referencias", "SolidWorks"), casa):
        if os.path.isdir(c):
            return c
    return casa


def carpeta_version(version=None):
    """Donde el modo de prueba deja las capturas de una versión de FreeCAD (carpeta de datos de FreeCAD)."""
    if version is None:
        from swui.fork import compat_check as cc

        version = cc.freecad_version()
    limpia = "".join(c if c.isalnum() or c in "._-" else "_" for c in str(version))[:40].strip(".") or "x"
    return os.path.join(FreeCAD.getUserAppDataDir(), "FreeWorks", "album", limpia)


def leer_datos(carpeta):
    """{clave: {"fraccion": float o None, "error": texto, "nota": texto}} de album.json; {} si no hay o está roto.
    Puede traer claves que no están en el álbum (una pestaña nueva de la cinta en otra versión)."""
    try:
        with open(os.path.join(carpeta, DATOS), encoding="utf-8") as fh:
            datos = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(datos, dict):
        return {}
    out = {}
    for clave, v in datos.items():
        if not isinstance(clave, str) or not isinstance(v, dict):
            continue
        f = v.get("fraccion")
        ok = isinstance(f, (int, float)) and not isinstance(f, bool) and math.isfinite(f)
        out[clave] = {"fraccion": max(0.0, min(1.0, float(f))) if ok else None,
                      "error": str(v.get("error") or "")[:500], "nota": str(v.get("nota") or "")[:300]}
    return out


def cambio(dato):
    """True si la pantalla se sacó y cambió más que el umbral respecto de la aprobada."""
    if not dato or dato.get("error"):
        return False
    f = dato.get("fraccion")
    return f is not None and f > UMBRAL


def _clasificar(datos):
    """{"sacadas", "cambiadas", "sin_aprobada" (sacadas sin aprobada con qué comparar), "sin_sacar", "otras" (claves
    que no están en el álbum)}: listas de claves, las del álbum en su orden."""
    sacadas = [c for c in CLAVES if c in datos and not datos[c]["error"]]
    return {"sacadas": sacadas, "cambiadas": [c for c in sacadas if cambio(datos[c])],
            "sin_aprobada": [c for c in sacadas if datos[c]["fraccion"] is None],
            "sin_sacar": [c for c in CLAVES if c not in sacadas],
            "otras": sorted(c for c in datos if c not in CLAVES)}


def resumen(carpeta):
    """Para el resultado del modo de prueba: {"carpeta", "sacadas" (cuántas), "cambiadas", "sin_aprobada",
    "sin_sacar", "otras": [claves]}; None si la corrida no dejó capturas."""
    datos = leer_datos(carpeta)
    if not datos:
        return None
    c = _clasificar(datos)
    return {"carpeta": carpeta, "sacadas": len(c["sacadas"]), "cambiadas": c["cambiadas"],
            "sin_aprobada": c["sin_aprobada"], "sin_sacar": c["sin_sacar"], "otras": c["otras"]}


def frase(res):
    """Una frase en castellano sobre las pantallas, para el resultado del modo de prueba ("" sin resumen). Nunca dice
    que no cambió nada si hubo pantallas sin comparar (sin sacar o sin aprobada)."""
    if not isinstance(res, dict):
        return ""
    partes = []
    n = len(res.get("cambiadas") or [])
    if n:
        partes.append("%d se ven distintas de las aprobadas" % n)
    for clave, texto in (("sin_sacar", "%d no se pudieron sacar"), ("sin_aprobada", "%d sin aprobada para comparar"),
                         ("otras", "%d nuevas en esta versión")):
        if res.get(clave):
            partes.append(texto % len(res[clave]))
    if not partes:
        return "Pantallas: ninguna cambió respecto de las aprobadas."
    return "Pantallas: %s (Ver capturas; no se apaga nada por eso)." % ", ".join(partes)


def _enlaces(claves):
    return ", ".join('<a href="#%s">%s</a>' % (c, html.escape(t)) for c, _s, t, _h in PANTALLAS if c in claves)


def _uri(path):
    """file:// bien armado (también rutas de red y nombres con #, % o espacios)."""
    return pathlib.Path(os.path.abspath(path)).as_uri()


def _imagen(path, alt):
    if path and os.path.isfile(path):
        u = html.escape(_uri(path), quote=True)
        return '<a href="%s"><img src="%s" alt="%s"></a>' % (u, u, html.escape(alt, quote=True))
    return '<div class="falta">%s</div>' % html.escape(alt)


def armar_pagina(destino=None, version_dir=None, sw_dir=None, aprobadas_dir=None, version=""):
    """Escribe la página del álbum y devuelve su ruta. Columnas: SolidWorks 2018 (si hay carpeta), FreeWorks
    aprobada y, con version_dir, cómo se ve en esa versión de FreeCAD (marcada si cambió). destino: archivo .html
    (por omisión, album.html en version_dir o en la carpeta de datos de FreeWorks)."""
    sw_dir = sw_dir if sw_dir is not None else carpeta_sw()
    aprobadas_dir = aprobadas_dir or carpeta_aprobadas()
    datos = leer_datos(version_dir) if version_dir else {}
    if destino is None:
        base = version_dir or os.path.join(FreeCAD.getUserAppDataDir(), "FreeWorks", "album")
        os.makedirs(base, exist_ok=True)
        destino = os.path.join(base, "album.html")
    elif os.path.dirname(destino):
        os.makedirs(os.path.dirname(destino), exist_ok=True)
    hay_sw = bool(sw_dir) and os.path.isdir(sw_dir)
    cols = ["SolidWorks 2018", "FreeWorks aprobada (FreeCAD 1.1.4)"]
    if version_dir:
        cols.append("FreeWorks con FreeCAD %s" % (version or os.path.basename(version_dir)))
    cl = _clasificar(datos)
    partes = ["<!DOCTYPE html>", '<html lang="es"><head><meta charset="utf-8">',
              "<title>FreeWorks: álbum de referencia</title>", "<style>", _CSS, "</style></head><body>",
              "<h1>FreeWorks: álbum de referencia</h1>",
              "<p>Cada pantalla de FreeWorks al lado de la misma en SolidWorks 2018 (misma pieza, mismo paso). "
              "Clic en una imagen para verla grande.</p>"]
    if not hay_sw:
        partes.append('<p class="aviso">En esta PC no están las capturas de SolidWorks (%s).</p>'
                      % html.escape(sw_dir or ""))
    if version_dir:
        if not datos:
            partes.append('<p class="aviso">La prueba no dejó capturas de esta versión.</p>')
        else:
            if cl["cambiadas"]:
                partes.append('<p class="aviso">Cambiaron %d de %d pantallas: %s.</p>' % (
                    len(cl["cambiadas"]), len(CLAVES), _enlaces(cl["cambiadas"])))
            elif not cl["sin_sacar"] and not cl["sin_aprobada"]:
                partes.append('<p class="bien">Ninguna pantalla cambió respecto de la aprobada.</p>')
            else:
                partes.append('<p class="bien">De las que se pudieron comparar, ninguna cambió.</p>')
            if cl["sin_aprobada"]:
                partes.append('<p class="aviso">Sin aprobada para comparar (mírelas): %s.</p>'
                              % _enlaces(cl["sin_aprobada"]))
            if cl["sin_sacar"]:
                partes.append('<p class="aviso">No se pudieron sacar %d: %s.</p>' % (
                    len(cl["sin_sacar"]), _enlaces(cl["sin_sacar"])))
            if cl["otras"]:
                partes.append('<p class="aviso">Hay %d pantallas que no están en el álbum (al final): puede ser una '
                              'pestaña nueva o cambiada de la cinta.</p>' % len(cl["otras"]))
    seccion = None
    for clave, sec, titulo, como in PANTALLAS:
        if sec != seccion:
            partes.append("<h2>%s</h2>" % html.escape(sec))
            seccion = sec
        dato = datos.get(clave)
        marca = ""
        if version_dir:
            if dato is None:
                marca = '<span class="marca">no se sacó</span>'
            elif dato["error"]:
                marca = '<span class="marca">no se pudo sacar: %s</span>' % html.escape(dato["error"])
            elif dato["fraccion"] is None:
                marca = '<span class="marca">sin aprobada para comparar</span>'
            elif cambio(dato):
                marca = '<span class="marca">cambió el %s %%</span>' % ("%.2f" % (100 * dato["fraccion"])).replace(".", ",")
            else:
                marca = '<span class="igual">igual</span>'
            if dato is not None and dato.get("nota"):
                marca += ' <span class="nota">%s</span>' % html.escape(dato["nota"])
        partes.append('<div class="pantalla" id="%s"><h3>%s %s</h3><p class="como">%s</p><table><tr>%s</tr><tr>' % (
            clave, html.escape(titulo), marca, html.escape("En SolidWorks: " + como), "".join(
                "<th>%s</th>" % html.escape(c) for c in cols)))
        celdas = [_imagen(os.path.join(sw_dir, clave + ".png") if hay_sw else "", "sin captura de SolidWorks"),
                  _imagen(os.path.join(aprobadas_dir, clave + ".png"), "sin captura aprobada")]
        if version_dir:
            celdas.append(_imagen(os.path.join(version_dir, clave + ".png"), "no se sacó en esta versión"))
        partes.append("".join("<td>%s</td>" % c for c in celdas) + "</tr></table></div>")
    if cl["otras"]:
        partes.append("<h2>Pantallas que no están en el álbum</h2>")
        for clave in cl["otras"]:
            partes.append('<div class="pantalla"><h3>%s</h3><table><tr><th>%s</th></tr><tr><td>%s</td></tr></table>'
                          '</div>' % (html.escape(clave), html.escape(cols[-1]), _imagen(
                              os.path.join(version_dir, os.path.basename(clave) + ".png"), "sin imagen")))
    partes.append("</body></html>")
    with open(destino, "w", encoding="utf-8") as fh:
        fh.write("\n".join(partes))
    return destino


_CSS = """body{font-family:Segoe UI,Arial,sans-serif;background:#f4f4f4;color:#222;margin:16px}
h1{font-size:20px;margin:0 0 6px}h2{font-size:17px;margin:22px 0 6px;border-bottom:2px solid #c8c8c8}
h3{font-size:14px;margin:0 0 2px}.como{margin:0 0 6px;color:#555;font-size:12px}
.pantalla{background:#fff;border:1px solid #ddd;padding:8px;margin:8px 0}
table{width:100%;border-collapse:collapse;table-layout:fixed}th{font-size:12px;text-align:left;color:#444}
td{vertical-align:top;padding:2px}img{width:100%;border:1px solid #ccc}
.falta{border:1px dashed #bbb;color:#888;padding:40px 8px;text-align:center;font-size:12px}
.marca{background:#c0392b;color:#fff;font-size:11px;padding:1px 6px;border-radius:3px;margin-left:6px}
.igual{background:#2e7d32;color:#fff;font-size:11px;padding:1px 6px;border-radius:3px;margin-left:6px}
.nota{color:#8a5a00;font-size:11px}.aviso{background:#fff3cd;border:1px solid #e0c36a;padding:6px}.bien{background:#e3f2e3;padding:6px}"""


def abrir(path):
    """Abre la página en el navegador de la PC."""
    from swui.compat import QtCore, QtGui

    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))


def ver_album():
    """El álbum sin modo de prueba: SolidWorks y FreeWorks aprobada (menú FreeWorks)."""
    abrir(armar_pagina())


class _AlbumCommand:
    def GetResources(self):
        return {"MenuText": "Álbum de referencia (SolidWorks y FreeWorks)...",
                "ToolTip": "Abre una página con las pantallas principales de FreeWorks al lado de las mismas en "
                           "SolidWorks 2018, para comparar."}

    def IsActive(self):
        return True

    def Activated(self):
        import traceback

        try:
            ver_album()
        except Exception:
            FreeCAD.Console.PrintError("[FreeWorks] Álbum de referencia:\n%s\n" % traceback.format_exc())


ALBUM_COMMAND = "SWUI_ReferenceAlbum"


def install():
    import FreeCADGui

    FreeCADGui.addCommand(ALBUM_COMMAND, _AlbumCommand())
