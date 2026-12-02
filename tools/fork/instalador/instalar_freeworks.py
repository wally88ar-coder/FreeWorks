# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Ayudante del instalador con un clic de FreeWorks (plan aprobado por el usuario el 01/12).

El instalador (Inno Setup, FreeWorks.iss) baja los archivos, comprueba sus huellas, instala FreeCAD si hace falta y
después corre esto con el Python de FreeCAD (`python.exe -I instalar_freeworks.py ...`). Esto no baja nada: instala
desde los archivos ya bajados, así se prueba sin internet (tools/fork/pruebas/prueba_instalador_ayudante.py).

Funciones públicas (la lógica entera; el instalador solo junta los datos y las llama):
  instalar(mod_dir, registro, sheetmetal_zip, networkx_whl, freeworks_zip, huellas=None, freecad=None) -> dict
  desinstalar(registro) -> dict

Qué hace instalar, como lo haría el Administrador de complementos de FreeCAD 1.1.4:
  - SheetMetal en Mod/sheetmetal (id del catálogo), si no hay ningún SheetMetal; con su renglón en Mod/manifest.json
    si ese archivo ya existe (si no existe, el Administrador lo arma solo la primera vez).
  - networkx en AdditionalPythonPackages/pyXY (donde el Administrador pone las dependencias), si no está.
  - FreeWorks en Mod/FreeWorks (el nombre que usa el Administrador para un repositorio personalizado); si ya está ahí,
    lo reemplaza por la versión bajada. Una copia de desarrollo (otra carpeta, o con .git) no se toca: avisa y no
    instala otra (FreeCAD cargaría dos).
  - Anota en el registro (JSON) qué puso, sumado a lo de corridas anteriores: desinstalar saca solo eso.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

FREEWORKS = "FreeWorks"  # nombre del paquete (package.xml) y de la carpeta que usa el Administrador
SHEETMETAL_ID = "sheetmetal"  # id del catálogo del Administrador (carpeta que crea al instalarlo)
SHEETMETAL_NAME = "SheetMetal Workbench"  # <name> de su package.xml
NETWORKX = "networkx"


class ErrorInstalacion(Exception):
    """Algo que impide instalar; el texto va tal cual al usuario (castellano)."""


# ---------------------------------------------------------------- utilidades

def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for bloque in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def nombre_paquete(carpeta):
    """El <name> del package.xml de la carpeta, o None."""
    ruta = os.path.join(carpeta, "package.xml")
    if not os.path.isfile(ruta):
        return None
    try:
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            texto = fh.read()
    except OSError:
        return None
    m = re.search(r"<name>\s*([^<]*?)\s*</name>", texto)
    return m.group(1) if m else None


def carpetas(mod_dir):
    if not os.path.isdir(mod_dir):
        return []
    return [os.path.join(mod_dir, n) for n in sorted(os.listdir(mod_dir))
            if os.path.isdir(os.path.join(mod_dir, n))]


def buscar_freeworks(mod_dir):
    """Carpetas de Mod con FreeWorks adentro."""
    return [c for c in carpetas(mod_dir) if nombre_paquete(c) == FREEWORKS]


def es_desarrollo(carpeta):
    """Copia de desarrollo: otra carpeta que la del Administrador, o con .git (clonada a mano)."""
    return os.path.basename(os.path.normpath(carpeta)) != FREEWORKS or os.path.exists(os.path.join(carpeta, ".git"))


def hay_sheetmetal(mod_dir):
    for c in carpetas(mod_dir):
        if os.path.basename(c).lower() == SHEETMETAL_ID or nombre_paquete(c) == SHEETMETAL_NAME:
            return c
    return None


def carpeta_paquetes(mod_dir):
    """AdditionalPythonPackages/pyXY al lado de Mod (addonmanager_utilities.get_pip_target_directory, 1.1.4)."""
    return os.path.normpath(os.path.join(mod_dir, "..", "AdditionalPythonPackages",
                                         "py%d%d" % sys.version_info[:2]))


def revisar_huella(ruta, esperada, que):
    if not esperada:
        return
    if huella(ruta).lower() != esperada.lower():
        raise ErrorInstalacion("El archivo bajado de %s no coincide con el esperado (puede haber llegado cortado). "
                               "Vuelva a ejecutar el instalador." % que)


def revisar_zip(ruta, que, debe_tener):
    """Que el zip abra entero, sin rutas que salgan del destino, y traiga debe_tener (en la raíz o en la carpeta
    raíz única de GitHub). No extrae nada."""
    try:
        with zipfile.ZipFile(ruta) as z:
            nombres = z.namelist()
            if z.testzip() is not None:
                raise zipfile.BadZipFile()
    except (zipfile.BadZipFile, OSError):
        raise ErrorInstalacion("El archivo bajado de %s está dañado. Vuelva a ejecutar el instalador." % que)
    for n in nombres:
        partes = n.replace("\\", "/").split("/")
        if n.startswith(("/", "\\")) or ".." in partes or ":" in partes[0]:
            raise ErrorInstalacion("El archivo de %s trae rutas raras; no se instala." % que)
    planos = [n.replace("\\", "/") for n in nombres]
    if debe_tener not in planos and not any(n.count("/") == 1 and n.split("/", 1)[1] == debe_tener for n in planos):
        raise ErrorInstalacion("El archivo bajado de %s no es el esperado." % que)


def extraer_raiz(zip_ruta, destino, que):
    """Extrae un zip de GitHub (una sola carpeta raíz) en destino y devuelve esa carpeta."""
    try:
        with zipfile.ZipFile(zip_ruta) as z:
            for n in z.namelist():  # nada fuera del destino
                partes = n.replace("\\", "/").split("/")
                if n.startswith(("/", "\\")) or ".." in partes or ":" in partes[0]:
                    raise ErrorInstalacion("El archivo de %s trae rutas raras; no se instala." % que)
            z.extractall(destino)
    except zipfile.BadZipFile:
        raise ErrorInstalacion("El archivo bajado de %s está dañado. Vuelva a ejecutar el instalador." % que)
    raices = [os.path.join(destino, n) for n in os.listdir(destino)]
    raices = [r for r in raices if os.path.isdir(r)]
    if len(raices) != 1:
        raise ErrorInstalacion("El archivo de %s no tiene la forma esperada." % que)
    return raices[0]


def poner(origen, destino):
    """Mueve origen a destino; si destino existe, lo reemplaza (el viejo se borra recién al final)."""
    viejo = None
    if os.path.exists(destino):
        viejo = destino + ".anterior-" + datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        os.rename(destino, viejo)
    try:
        shutil.move(origen, destino)
    except Exception:
        if viejo:
            os.rename(viejo, destino)
        raise
    if viejo:
        shutil.rmtree(viejo, ignore_errors=True)


def leer_registro(registro):
    if registro and os.path.isfile(registro):
        try:
            with open(registro, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            pass
    return {}


def escribir_registro(registro, datos):
    os.makedirs(os.path.dirname(os.path.abspath(registro)), exist_ok=True)
    tmp = registro + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, registro)


def _manifest(mod_dir):
    return os.path.join(mod_dir, "manifest.json")


def _anotar_manifest(mod_dir, version):
    """Renglón de SheetMetal en el manifest del Administrador, como lo deja él (solo si el archivo ya existe)."""
    ruta = _manifest(mod_dir)
    if not os.path.isfile(ruta):
        return False
    with open(ruta, encoding="utf-8") as fh:
        datos = json.load(fh)
    if SHEETMETAL_ID in datos:
        return False
    ahora = datetime.datetime.now(datetime.timezone.utc).isoformat()
    datos[SHEETMETAL_ID] = {"addon_id": SHEETMETAL_ID, "migrated": False, "first_installed": ahora,
                            "last_updated": ahora, "branch_display_name": "master", "extra_files": [],
                            "freecad_version": (version or "1.1.4").split(".")}
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, indent=2)
    return True


def _sacar_manifest(mod_dir):
    ruta = _manifest(mod_dir)
    if not os.path.isfile(ruta):
        return
    try:
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        if datos.pop(SHEETMETAL_ID, None) is not None:
            with open(ruta, "w", encoding="utf-8") as fh:
                json.dump(datos, fh, indent=2)
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------- instalar / desinstalar

def instalar(mod_dir, registro, sheetmetal_zip, networkx_whl, freeworks_zip, huellas=None, freecad=None):
    """Instala SheetMetal, networkx y FreeWorks en la configuración de FreeCAD cuya carpeta Mod es mod_dir.

    huellas: {"sheetmetal": sha256, "networkx": sha256} (se vuelven a revisar acá; el instalador ya las revisó).
    freecad: {"nuestro": bool, "carpeta": str, "desinstalador": str} (lo anota para desinstalar).
    Devuelve {"hecho": [...], "avisos": [...], "registro": {...}}. Si algo impide instalar, ErrorInstalacion (antes
    de tocar nada, salvo lo ya terminado: cada parte queda entera o no queda).
    """
    huellas = huellas or {}
    mod_dir = os.path.normpath(mod_dir)
    hecho, avisos = [], []
    reg = leer_registro(registro)
    reg.setdefault("instalado", {})
    reg["mod"] = mod_dir
    if freecad:
        anterior = reg.get("freecad") or {}
        if anterior.get("nuestro") and not freecad.get("nuestro"):
            freecad = dict(anterior)  # una segunda corrida no olvida que FreeCAD lo puso el instalador
        reg["freecad"] = freecad
    os.makedirs(mod_dir, exist_ok=True)

    # todo lo que se puede revisar sin tocar nada, primero (así no queda una parte puesta y otra no)
    for ruta, que, clave in ((sheetmetal_zip, "SheetMetal", "sheetmetal"), (networkx_whl, "networkx", "networkx"),
                             (freeworks_zip, "FreeWorks", None)):
        if not ruta or not os.path.isfile(ruta):
            raise ErrorInstalacion("Falta el archivo bajado de %s." % que)
        if clave:
            revisar_huella(ruta, huellas.get(clave), que)
        revisar_zip(ruta, que, NETWORKX + "/__init__.py" if clave == "networkx" else "package.xml")

    trabajo = tempfile.mkdtemp(prefix="fw-instalar-")
    try:
        # SheetMetal
        ya = hay_sheetmetal(mod_dir)
        if ya:
            avisos.append("SheetMetal ya estaba instalado (%s): se deja como está." % os.path.basename(ya))
        else:
            raiz = extraer_raiz(sheetmetal_zip, os.path.join(trabajo, "sm"), "SheetMetal")
            if nombre_paquete(raiz) != SHEETMETAL_NAME:
                raise ErrorInstalacion("El archivo de SheetMetal no es el esperado.")
            poner(raiz, os.path.join(mod_dir, SHEETMETAL_ID))
            _anotar_manifest(mod_dir, (freecad or {}).get("version"))
            reg["instalado"]["sheetmetal"] = True
            hecho.append("SheetMetal")

        # networkx (una rueda de Python es un zip: se extrae tal cual en la carpeta de paquetes)
        paquetes = carpeta_paquetes(mod_dir)
        if os.path.isdir(os.path.join(paquetes, NETWORKX)):
            avisos.append("networkx ya estaba instalado: se deja como está.")
        else:
            os.makedirs(paquetes, exist_ok=True)
            destino = os.path.join(trabajo, "nx")
            try:
                with zipfile.ZipFile(networkx_whl) as z:
                    nombres = z.namelist()
                    if not any(n.startswith(NETWORKX + "/") for n in nombres):
                        raise ErrorInstalacion("El archivo de networkx no es el esperado.")
                    z.extractall(destino)
            except zipfile.BadZipFile:
                raise ErrorInstalacion("El archivo bajado de networkx está dañado. Vuelva a ejecutar el instalador.")
            puestas = []
            for n in sorted(os.listdir(destino)):
                poner(os.path.join(destino, n), os.path.join(paquetes, n))
                puestas.append(n)
            reg["instalado"]["networkx"] = puestas
            hecho.append("networkx")

        # FreeWorks
        encontradas = buscar_freeworks(mod_dir)
        desarrollo = [c for c in encontradas if es_desarrollo(c)]
        if desarrollo:
            avisos.append("Hay una copia de FreeWorks para desarrollo (%s): no se toca ni se instala otra."
                          % ", ".join(os.path.basename(c) for c in desarrollo))
        else:
            raiz = extraer_raiz(freeworks_zip, os.path.join(trabajo, "fw"), "FreeWorks")
            if nombre_paquete(raiz) != FREEWORKS:
                raise ErrorInstalacion("El archivo bajado de FreeWorks no es el esperado.")
            destino = os.path.join(mod_dir, FREEWORKS)
            habia = os.path.isdir(destino)
            poner(raiz, destino)
            reg["instalado"]["freeworks"] = True
            hecho.append("FreeWorks (actualizado)" if habia else "FreeWorks")
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)
        if registro:
            escribir_registro(registro, reg)
    return {"hecho": hecho, "avisos": avisos, "registro": reg}


def desinstalar(registro):
    """Saca lo que el registro dice que puso el instalador (FreeCAD lo saca el instalador, con su desinstalador).
    Devuelve {"sacado": [...], "registro": {...}}."""
    reg = leer_registro(registro)
    mod_dir = reg.get("mod")
    inst = reg.get("instalado", {})
    sacado = []
    if mod_dir:
        fw = os.path.join(mod_dir, FREEWORKS)
        if inst.get("freeworks") and os.path.isdir(fw) and not es_desarrollo(fw):
            shutil.rmtree(fw, ignore_errors=True)
            sacado.append("FreeWorks")
        sm = os.path.join(mod_dir, SHEETMETAL_ID)
        if inst.get("sheetmetal") and os.path.isdir(sm):
            shutil.rmtree(sm, ignore_errors=True)
            _sacar_manifest(mod_dir)
            sacado.append("SheetMetal")
        if inst.get("networkx"):
            paquetes = carpeta_paquetes(mod_dir)
            for n in inst["networkx"]:
                if n and os.sep not in n and "/" not in n and n not in (".", ".."):
                    ruta = os.path.join(paquetes, n)
                    if os.path.isdir(ruta):
                        shutil.rmtree(ruta, ignore_errors=True)
                    elif os.path.isfile(ruta):
                        os.remove(ruta)
            sacado.append("networkx")
    return {"sacado": sacado, "registro": reg}


# ---------------------------------------------------------------- línea de comandos (la usa el instalador)

def main(argv=None):
    p = argparse.ArgumentParser(description="Ayudante del instalador de FreeWorks")
    sub = p.add_subparsers(dest="accion", required=True)
    i = sub.add_parser("instalar")
    i.add_argument("--mod", required=True)
    i.add_argument("--registro", required=True)
    i.add_argument("--sheetmetal", required=True)
    i.add_argument("--networkx", required=True)
    i.add_argument("--freeworks", required=True)
    i.add_argument("--fuentes", help="fuentes.json, para revisar las huellas")
    i.add_argument("--freecad-nuestro", default="0")
    i.add_argument("--freecad-carpeta", default="")
    i.add_argument("--freecad-desinstalador", default="")
    i.add_argument("--salida", help="JSON con el resultado (lo lee el instalador)")
    d = sub.add_parser("desinstalar")
    d.add_argument("--registro", required=True)
    d.add_argument("--salida")
    a = p.parse_args(argv)
    res = {}
    codigo = 0
    try:
        if a.accion == "instalar":
            huellas = {}
            if a.fuentes:
                with open(a.fuentes, encoding="utf-8") as fh:
                    f = json.load(fh)
                huellas = {k: f[k]["sha256"] for k in ("sheetmetal", "networkx")}
            freecad = {"nuestro": a.freecad_nuestro == "1", "carpeta": a.freecad_carpeta,
                       "desinstalador": a.freecad_desinstalador}
            res = instalar(a.mod, a.registro, a.sheetmetal, a.networkx, a.freeworks, huellas, freecad)
        else:
            res = desinstalar(a.registro)
        res.pop("registro", None)
        res["ok"] = True
    except ErrorInstalacion as e:
        res, codigo = {"ok": False, "error": str(e)}, 2
    except Exception as e:  # lo inesperado también llega al usuario, con el detalle técnico
        res, codigo = {"ok": False, "error": "Error inesperado: %s: %s" % (type(e).__name__, e)}, 3
    texto = json.dumps(res, ensure_ascii=False, indent=2)
    if a.salida:
        with open(a.salida, "w", encoding="utf-8") as fh:
            fh.write(texto)
    print(texto)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
