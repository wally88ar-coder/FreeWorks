# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Corre la batería de pruebas (ver LEEME.md). Con el Python de FreeCAD:

    D:/Freecad/bin/python.exe tools/fork/pruebas/correr.py            (rápida: FreeCADCmd)
    D:/Freecad/bin/python.exe tools/fork/pruebas/correr.py completa   (rápida + con ventana)
    D:/Freecad/bin/python.exe tools/fork/pruebas/correr.py solo_ventana
    ... correr.py rapida --cobertura      (además, mapa de cobertura en docs/MAPA_PRUEBAS.md)
    ... correr.py sin_ventana             (rápida + al azar: todo lo que no abre ventanas)
    ... correr.py prueba_inglete          (solo las pruebas cuyo nombre contiene eso)

Cada prueba corre en su propio FreeCAD (una a la vez, para cuidar la memoria). Las de ventana
usan una COPIA de la configuración del usuario, nunca la suya.

Resultado de cada una: BIEN, FALLA, CONOCIDO (#N: error abierto, no frena) o ARREGLADO? (tenía
CONOCIDO pero ahora pasa: sacarle el CONOCIDO y cerrar la Issue). Sale con código 1 si hay
alguna FALLA o ARREGLADO?, para que el enganche de git frene el commit.

Variables: FW_FREECAD (carpeta bin de FreeCAD, por omisión D:/Freecad/bin), FW_HERRAMIENTAS
(carpeta con coverage y ruff, por omisión %LOCALAPPDATA%/FreeWorks-dev/pkgs), FW_CFG_ORIGEN
(configuración que se COPIA para cada prueba, por omisión la de %APPDATA%/FreeCAD/v1-1). Para
probar en otra versión de FreeCAD sin tocar la del usuario, ver "Otra versión de FreeCAD" en LEEME.md.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(os.path.dirname(os.path.dirname(AQUI)))
BIN = os.environ.get("FW_FREECAD", "D:/Freecad/bin")
HERRAMIENTAS = os.environ.get("FW_HERRAMIENTAS",
                              os.path.join(os.environ.get("LOCALAPPDATA", ""), "FreeWorks-dev", "pkgs"))
# de dónde se copia la configuración de cada prueba (nunca se usa la original): por omisión la del
# FreeCAD 1.1 del usuario; para otra versión (26.3), FW_CFG_ORIGEN
CFG_ORIGEN = os.environ.get("FW_CFG_ORIGEN") or os.path.join(os.environ.get("APPDATA", ""), "FreeCAD", "v1-1",
                                                               "user.cfg")
_VENT = os.environ.get("FW_TIEMPO_VENTANA", "600")
_VENT = int(_VENT) if _VENT.isdigit() else 600
TIEMPO = {"rapida": 240, "azar": _VENT, "completa": _VENT}


def tipo(ruta):
    with open(ruta, encoding="utf-8") as fh:
        texto = fh.read()
    m = re.search(r'^TIPO\s*=\s*["\'](\w+)["\']', texto, re.M)
    return m.group(1) if m else "rapida"


def tiempo_propio(ruta):
    """Segundos que la prueba pide para sí (TIEMPO_MAXIMO = N en el archivo), si los pide: las largas
    a propósito (fuzzing de campos en ~25 paneles) no entran en el tope de su clase. 0: no pide."""
    with open(ruta, encoding="utf-8") as fh:
        m = re.search(r"^TIEMPO_MAXIMO\s*=\s*(\d+)", fh.read(), re.M)
    return int(m.group(1)) if m else 0


def matar(proc):
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def tiempo_para(clase, propio=0):
    """Segundos que puede durar una prueba: el de su clase (o el que pide la prueba, si es más),
    recortado por la hora tope de la corrida de noche (FW_HORA_TOPE, en segundos desde la época), si
    la hay. None: ya no hay tiempo."""
    limite = max(TIEMPO[clase], propio)
    tope = os.environ.get("FW_HORA_TOPE")
    if tope:
        queda = float(tope) - time.time() - 60
        if queda < 120:
            return None
        limite = min(limite, int(queda))
    return limite


# Preferencias que cambian lo que se ve y que el usuario cambia con el uso (17/11: al reinstalar FreeCAD se
# borró su configuración y las capturas de referencia dejaron de coincidir). En la COPIA de la prueba se
# fijan a lo de las capturas aprobadas: 2 decimales y la variante que muestra cada botón desplegable.
FIJAS = [
    (("BaseApp", "Preferences", "Units"), "FCInt", "Decimals", "2"),
    (("BaseApp", "Preferences", "Mod", "SWUI", "Ribbon"), "FCText", "SWUI_ComponentLinearPattern", "SWUI_MirrorComponents"),
    (("BaseApp", "Preferences", "Mod", "SWUI", "Ribbon"), "FCText", "SWUI_MoveBodies", "SWUI_DeleteBodies"),
]


def fijar_preferencias(cfg):
    import xml.etree.ElementTree as ET

    arbol = ET.parse(cfg)
    raiz = arbol.getroot()
    grupo0 = raiz.find("FCParamGroup[@Name='Root']")
    if grupo0 is None:
        grupo0 = ET.SubElement(raiz, "FCParamGroup", Name="Root")
    for camino, tipo_xml, nombre, valor in FIJAS:
        g = grupo0
        for parte in camino:
            h = g.find("FCParamGroup[@Name='%s']" % parte)
            if h is None:
                h = ET.SubElement(g, "FCParamGroup", Name=parte)
            g = h
        e = g.find("%s[@Name='%s']" % (tipo_xml, nombre))
        if e is None:
            e = ET.SubElement(g, tipo_xml, Name=nombre)
        if tipo_xml == "FCText":
            e.text = valor
        else:
            e.set("Value", valor)
    arbol.write(cfg, encoding="utf-8", xml_declaration=True)


def correr_una(ruta, clase, cobertura, tmp):
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    limite = tiempo_para(clase, tiempo_propio(ruta))
    if limite is None:
        return {"nombre": nombre, "segundos": 0.0, "que": "", "conocido": "", "ok": False, "saltada": True,
                "error": "no corrió: llegó la hora tope de la corrida de noche"}
    salida = os.path.join(tmp, nombre + ".json")
    env = dict(os.environ, FW_RESULTADO=salida, FW_HERRAMIENTAS=HERRAMIENTAS, PYTHONIOENCODING="utf-8",
               FW_PRUEBA=ruta)
    # carpeta de temporales PROPIA de cada prueba (ahí FreeCAD guarda la recuperación de documentos):
    # una prueba cortada por tiempo dejaba su recuperación en la del usuario, y la siguiente prueba
    # (y el FreeCAD del usuario) arrancaba con la ventana "Recuperación de documentos" (09/11)
    temporales = os.path.join(tmp, "temp_" + nombre)
    os.makedirs(temporales, exist_ok=True)
    env["FREECAD_USER_TEMP"] = temporales
    lanzar = os.path.join(AQUI, "_lanzar.py")
    if cobertura:
        env["FW_COBERTURA"] = os.path.join(tmp, ".coverage." + nombre)
    # SIEMPRE una COPIA de la configuración (-u), también en FreeCADCmd: sin -u, FreeCADCmd regraba
    # al salir el user.cfg de la versión que corre (18/11), y con otra versión de FreeCAD (26.3, 4/12)
    # sería la configuración real de esa versión
    cfg_dir = os.path.join(tmp, "cfg_" + nombre)
    os.makedirs(cfg_dir)
    cfg = os.path.join(cfg_dir, "user.cfg")
    if os.path.exists(CFG_ORIGEN):
        shutil.copy(CFG_ORIGEN, cfg)
        if clase == "completa":
            fijar_preferencias(cfg)
    # y la de sistema (-s): FreeCAD la regraba al salir; 26.3 sin carpeta propia escribía la del 1.1 (4/12)
    sistema = os.path.join(cfg_dir, "system.cfg")
    exe = "freecad.exe" if clase == "completa" else "freecadcmd.exe"
    cmd = [os.path.join(BIN, exe), "-u", cfg, "-s", sistema, lanzar]
    t0 = time.time()
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=AQUI)
    cortada = False
    try:
        out, _ = proc.communicate(timeout=limite)
    except subprocess.TimeoutExpired:
        matar(proc)
        out = b"(se paso de tiempo y se corto)"
        cortada = True
    seg = time.time() - t0
    res = None
    if os.path.exists(salida):
        try:
            with open(salida, encoding="utf-8") as fh:
                res = json.load(fh)
        except ValueError:
            res = {"que": "", "conocido": "", "ok": False, "error": "resultado a medio escribir"}
    if res is None:
        res = {"que": "", "conocido": "", "ok": False,
               "error": "no dejo resultado:\n" + out.decode("utf-8", "replace")[-1500:]}
        if os.path.exists(salida + ".log"):
            with open(salida + ".log", encoding="utf-8") as fh:
                res["error"] += "\nregistro de la prueba:\n" + fh.read()
    if cortada and not res.get("ok"):
        # cuelgue ya registrado (de vez en cuando, sin causa encontrada): CONOCIDO_TIEMPO = "#N" en
        # la prueba; vale SOLO para el corte por tiempo (si falla por otra cosa, es una falla)
        import re
        with open(ruta, encoding="utf-8") as fh:
            m = re.search(r'^CONOCIDO_TIEMPO\s*=\s*"(#\d+)"', fh.read(), re.M)
        if m:
            res["conocido"] = m.group(1)
            res["error"] = "se pasó de tiempo (%s): %s" % (m.group(1), res.get("error", ""))
    res["nombre"], res["segundos"] = nombre, round(seg, 1)
    if os.path.exists(salida + ".log"):
        with open(salida + ".log", encoding="utf-8") as fh:
            res["registro"] = fh.read()
    return res


def guardar_registro(res):
    """El registro paso a paso de una prueba que falló, en un archivo (#127: la batería no lo mostraba y una falla
    que no se repitió corrida sola quedó sin saber en qué difirió). Devuelve la ruta o ""."""
    if not res.get("registro") and not res.get("error"):
        return ""
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    carpeta = os.path.join(base, "FreeWorks-dev", "fallas")
    try:
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, "%s_%s.log" % (time.strftime("%Y-%m-%d_%H%M%S"), res.get("nombre", "prueba")))
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write("%s\n\nERROR:\n%s\n\nREGISTRO:\n%s" % (res.get("nombre", ""), res.get("error", ""),
                                                        res.get("registro", "")))
        return ruta
    except OSError:
        return ""


def veredicto(res):
    if res["ok"]:
        return "ARREGLADO?" if res.get("conocido") else "BIEN"
    return "CONOCIDO" if res.get("conocido") else "FALLA"


A_MANO = ("<!-- a mano: desde acá -->", "<!-- a mano: hasta acá -->")


def bloque_a_mano(ruta):
    """Los renglones entre las dos marcas A_MANO del mapa anterior (marcas incluidas), o []."""
    try:
        with open(ruta, encoding="utf-8-sig") as fh:
            renglones = [r.rstrip() for r in fh.read().splitlines()]
    except OSError:
        return []
    except ValueError:  # no es UTF-8 (guardado en ANSI por un editor)
        print("\nAVISO: %s no está en UTF-8: se pierde la lista escrita a mano (está en git)" % ruta)
        return []
    limpios = [r.strip() for r in renglones]
    try:
        desde = limpios.index(A_MANO[0])
        hasta = limpios.index(A_MANO[1], desde)
    except ValueError:
        if any("a mano:" in r for r in renglones):
            print("\nAVISO: las marcas '<!-- a mano -->' de %s están rotas: se pierde la lista escrita a mano "
                  "(está en git)" % ruta)
        return []
    return [A_MANO[0]] + renglones[desde + 1:hasta] + [A_MANO[1]]


def mapa_cobertura(tmp):
    sys.path.insert(0, HERRAMIENTAS)
    import coverage
    datos = glob.glob(os.path.join(tmp, ".coverage.*"))
    if not datos:
        return
    cov = coverage.Coverage(data_file=os.path.join(tmp, ".coverage"))
    cov.combine(datos)
    cov.save()
    filas = []
    # todo FreeWorks (paso 9 del plan de calidad): lo del original (swui/) y lo del fork (swui/fork/)
    raiz = os.path.join(ADDON, "swui")
    medidos = {os.path.normcase(m) for m in cov.get_data().measured_files()}
    for ruta in sorted(glob.glob(os.path.join(raiz, "**", "*.py"), recursive=True)):
        rel = os.path.relpath(ruta, raiz).replace("\\", "/")
        if rel.startswith("fork/ia/terceros") or "/lang/" in "/" + rel:
            continue
        try:
            _f, ejecutables, _x, faltan, _t = cov.analysis2(ruta)
        except Exception:
            continue
        total = len(ejecutables)
        if not total:
            continue
        hechas = total - len(faltan) if os.path.normcase(ruta) in medidos else 0
        filas.append((rel, total, hechas))
    filas.sort(key=lambda f: (f[2] / f[1], -f[1]))
    total = sum(f[1] for f in filas)
    hechas = sum(f[2] for f in filas)
    lineas = ["# Mapa de pruebas (cobertura)", "",
              "Generado por `tools/fork/pruebas/correr.py --cobertura` el %s. Qué parte del código de "
              "FreeWorks (`swui/`: lo del original y `fork/`, lo propio) ejecutó la batería. Es un **mapa** para elegir qué probar, no una meta: que una "
              "línea se ejecute no quiere decir que esté bien probada (`docs/PLAN_CALIDAD.md`, paso 6)."
              % time.strftime("%d/%m/%Y %H:%M"), "",
              "Total: %d de %d líneas (%.0f %%). Módulos sin ninguna línea probada: %d de %d." % (
                  hechas, total, 100.0 * hechas / max(total, 1), sum(1 for f in filas if not f[2]), len(filas)),
              "", "| Módulo | Líneas | Probadas | % |", "|---|---:|---:|---:|"]
    for rel, n, h in filas:
        lineas.append("| `%s` | %d | %d | %.0f |" % (rel, n, h, 100.0 * h / n))
    destino = os.environ.get("FW_MAPA") or os.path.join(ADDON, "docs", "MAPA_PRUEBAS.md")
    # la lista en castellano "Qué no tocan las pruebas" se escribe a mano (2/12): se conserva al regenerar,
    # antes de la tabla, para no perderla en la corrida siguiente
    a_mano = bloque_a_mano(destino)
    if a_mano:
        tabla = lineas.index("| Módulo | Líneas | Probadas | % |")
        lineas[tabla:tabla] = a_mano + [""]
    with open(destino, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lineas) + "\n")
    print("\nMapa de cobertura: docs/MAPA_PRUEBAS.md (%.0f %% de las líneas)" % (100.0 * hechas / max(total, 1)))


def main(args):
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # acentos bien en la consola de git
    except Exception:
        pass
    cobertura = "--cobertura" in args
    detalle = "--detalle" in args  # muestra el registro de cada prueba (qué hizo, paso a paso)
    args = [a for a in args if a not in ("--cobertura", "--detalle")]
    modo = "rapida"
    if args and args[0] in ("rapida", "completa", "solo_ventana", "solo_azar", "sin_ventana"):
        modo = args.pop(0)
    filtro = args[0] if args else ""
    pruebas = sorted(glob.glob(os.path.join(AQUI, "prueba_*.py")))
    elegidas = []
    for ruta in pruebas:
        if filtro and filtro not in os.path.basename(ruta):
            continue
        clase = tipo(ruta)
        # "azar": sin ventana pero lenta (medidas al azar): en la entrega y de noche, no en cada commit
        if (modo == "rapida" and clase != "rapida") or (modo == "solo_ventana" and clase != "completa")                 or (modo == "sin_ventana" and clase == "completa")                 or (modo == "solo_azar" and clase != "azar"):
            continue
        elegidas.append((ruta, clase))
    if not elegidas:
        print("Ninguna prueba para %r (modo %s)." % (filtro, modo))
        return 1
    if os.path.normcase(os.path.normpath(BIN)) != os.path.normcase(os.path.normpath("D:/Freecad/bin"))             and not os.environ.get("FREECAD_USER_HOME"):
        # otra versión de FreeCAD sin carpeta propia usa la del 1.1 del usuario (Mod, macros, materiales):
        # sin FREECAD_USER_HOME (carpeta que exista) no se corre nada (ver LEEME, "Otra versión de FreeCAD")
        print("FW_FREECAD apunta a otro FreeCAD y falta FREECAD_USER_HOME: no se corre (ver LEEME.md).")
        return 1
    tmp = tempfile.mkdtemp(prefix="fw_bateria_")
    resultados = []
    for ruta, clase in elegidas:
        if os.environ.get("FW_HORA_TOPE"):
            print("EMPIEZA     %s" % os.path.basename(ruta), flush=True)
        res = correr_una(ruta, clase, cobertura, tmp)
        if res.get("saltada"):
            print("SALTADA     %-45s (hora tope)" % res["nombre"], flush=True)
            continue
        v = veredicto(res)
        resultados.append((v, res))
        extra = (" " + res["conocido"]) if res.get("conocido") else ""
        print("%-11s %-45s %5.1f s%s" % (v, res["nombre"], res["segundos"], extra), flush=True)
        if detalle and res.get("registro"):
            print("    " + res["registro"].strip().replace("\n", "\n    "))
        if v == "FALLA":
            print("    " + res["error"].strip().replace("\n", "\n    "))
            guardado = guardar_registro(res)
            if guardado:
                print("    registro paso a paso: %s" % guardado)
        elif v == "CONOCIDO":  # la última línea: que falle por el error conocido y no por otra cosa
            print("    " + res["error"].strip().splitlines()[-1])
            # un intermitente que volvió a salir (#91, 1/12): sin el registro no se sabe en qué paso
            guardado = guardar_registro(res)
            if guardado:
                print("    registro paso a paso: %s" % guardado)
    if cobertura:
        mapa_cobertura(tmp)
    malos = [r for v, r in resultados if v in ("FALLA", "ARREGLADO?")]
    cuenta = {}
    for v, _r in resultados:
        cuenta[v] = cuenta.get(v, 0) + 1
    print("\n%d pruebas: %s" % (len(resultados), ", ".join("%s %d" % kv for kv in sorted(cuenta.items()))))
    if any(v == "ARREGLADO?" for v, _r in resultados):
        print("ARREGLADO?: la prueba de un error conocido ahora pasa. Sacarle CONOCIDO y cerrar la Issue.")
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if malos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
