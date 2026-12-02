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
  - Todo o nada: primero revisa los tres archivos; si algo falla a mitad, saca lo que puso en esta corrida.
  - Los temporales y lo reemplazado van a una carpeta al lado de Mod (nunca adentro: FreeCAD cargaría lo que quede).
  - Anota en el registro (JSON, y un .ini para el desinstalador de Inno) qué puso, sumado a lo de corridas
    anteriores: desinstalar saca solo eso.
  - Mensajes para el usuario en <salida>.txt (castellano, en la página de códigos de Windows, que Inno lee bien).

Revisión del 01/12 (agente revisor): temporales fuera de Mod, todo o nada, manifest roto no frena, networkx se deja
si queda un SheetMetal que lo usa, mensajes con tildes legibles en el instalador, códigos de salida propios.
"""

import argparse
import configparser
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
TEMPORAL = "FreeWorks-instalador-temp"  # al lado de Mod (mismo disco: los movimientos son instantáneos)
COD_ERROR = 10  # ErrorInstalacion (2 es el de argparse)
COD_INESPERADO = 11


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
    texto = re.sub(r"<!--.*?-->", "", texto, flags=re.S)  # un <name> comentado no cuenta (atacante, 01/12)
    m = re.search(r"<name>\s*([^<]*?)\s*</name>", texto)
    return m.group(1) if m else None


def carpetas(mod_dir):
    if not os.path.isdir(mod_dir):
        return []
    return [os.path.join(mod_dir, n) for n in sorted(os.listdir(mod_dir))
            if os.path.isdir(os.path.join(mod_dir, n))]


def buscar_freeworks(mod_dir):
    """Carpetas de Mod con FreeWorks adentro (sin restos de versiones anteriores del instalador)."""
    return [c for c in carpetas(mod_dir) if nombre_paquete(c) == FREEWORKS and ".anterior-" not in os.path.basename(c)]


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


def nombre_suelto(n):
    """Un nombre de carpeta o archivo sin rutas (lo que se acepta del registro para borrar)."""
    return bool(n) and n not in (".", "..") and not any(c in n for c in "/\\:") and n == n.strip()


def nombre_networkx(n):
    """Lo único que desinstalar acepta borrar de la carpeta de paquetes: networkx y su dist-info (atacante, 01/12)."""
    return isinstance(n, str) and (n == NETWORKX or re.fullmatch(NETWORKX + r"-[0-9][0-9A-Za-z.]*\.dist-info", n) is not None)


def mod_valida(mod_dir):
    """Una carpeta Mod de FreeCAD 1.1 (...\v1-1\Mod), absoluta, de verdad (no un enlace ni un junction)."""
    if not isinstance(mod_dir, str) or not os.path.isabs(mod_dir):
        return False
    normal = os.path.normpath(mod_dir)
    padre = os.path.dirname(normal)
    if os.path.basename(normal) != "Mod" or os.path.basename(padre).lower() != "v1-1":
        return False
    return os.path.isdir(normal) and os.path.normcase(os.path.realpath(normal)) == os.path.normcase(normal)


def revisar_huella(ruta, esperada, que):
    """esperada None = no se revisa (llamada sin huellas); una huella vacía o mal escrita es un error."""
    if esperada is None:
        return
    if not isinstance(esperada, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", esperada):
        raise ErrorInstalacion("Falta la huella esperada de %s: no se instala." % que)
    if huella(ruta).lower() != esperada.lower():
        raise ErrorInstalacion("El archivo bajado de %s no coincide con el esperado (puede haber llegado cortado). "
                               "Vuelva a ejecutar el instalador." % que)


def revisar_zip(ruta, que, debe_tener, una_raiz=False):
    """Que el zip abra entero, sin rutas que salgan del destino, y traiga debe_tener (en la raíz o en la carpeta
    raíz única de GitHub; una_raiz: todo adentro de UNA carpeta, como los zips de GitHub). No extrae nada."""
    try:
        with zipfile.ZipFile(ruta) as z:
            nombres = z.namelist()
            if z.testzip() is not None:
                raise zipfile.BadZipFile()
    except (zipfile.BadZipFile, OSError, EOFError, ValueError):
        raise ErrorInstalacion("El archivo bajado de %s está dañado. Vuelva a ejecutar el instalador." % que)
    for n in nombres:
        partes = n.replace("\\", "/").split("/")
        if n.startswith(("/", "\\")) or ".." in partes or ":" in n:
            raise ErrorInstalacion("El archivo de %s trae rutas raras; no se instala." % que)
    planos = [n.replace("\\", "/") for n in nombres]
    if una_raiz and (len({n.split("/", 1)[0] for n in planos}) != 1 or any("/" not in n for n in planos)):
        raise ErrorInstalacion("El archivo bajado de %s no es el esperado." % que)
    if debe_tener not in planos and not any(n.count("/") == 1 and n.split("/", 1)[1] == debe_tener for n in planos):
        raise ErrorInstalacion("El archivo bajado de %s no es el esperado." % que)


def extraer_raiz(zip_ruta, destino, que):
    """Extrae un zip de GitHub (una sola carpeta raíz; ya revisado) en destino y devuelve esa carpeta."""
    with zipfile.ZipFile(zip_ruta) as z:
        z.extractall(destino)
    raices = [os.path.join(destino, n) for n in os.listdir(destino)]
    raices = [r for r in raices if os.path.isdir(r)]
    if len(raices) != 1:
        raise ErrorInstalacion("El archivo de %s no tiene la forma esperada." % que)
    return raices[0]


def poner(origen, destino, trabajo):
    """Mueve origen a destino; si destino existe, lo reemplaza. Lo viejo va a trabajo (fuera de Mod) y se borra al
    final con la carpeta de trabajo. Devuelve la ruta de lo viejo (o None), para poder volverlo a su lugar."""
    viejo = None
    if os.path.exists(destino):
        viejo = os.path.join(trabajo, "anterior-" + os.path.basename(destino))
        os.rename(destino, viejo)
    try:
        shutil.move(origen, destino)
    except Exception:
        if os.path.exists(destino):
            shutil.rmtree(destino, ignore_errors=True)
        if viejo and not os.path.exists(destino):
            os.rename(viejo, destino)
        raise
    return viejo


def leer_registro(registro):
    if registro and os.path.isfile(registro):
        try:
            with open(registro, encoding="utf-8-sig") as fh:
                datos = json.load(fh)
            if isinstance(datos, dict):
                return datos
        except (OSError, ValueError):
            pass
    return {}


def escribir_registro(registro, datos):
    """El registro en JSON y, al lado, el mismo resumen en .ini (lo lee el desinstalador de Inno si no hay Python)."""
    os.makedirs(os.path.dirname(os.path.abspath(registro)), exist_ok=True)
    tmp = registro + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, registro)
    ini = configparser.ConfigParser(interpolation=None)
    inst = datos.get("instalado", {})
    mod = datos.get("mod", "")
    ini["registro"] = {
        "mod": mod,
        "paquetes": carpeta_paquetes(mod) if mod else "",
        "freeworks": "1" if inst.get("freeworks") else "0",
        "sheetmetal": "1" if inst.get("sheetmetal") else "0",
        "networkx": "|".join(n for n in (inst.get("networkx") or []) if nombre_networkx(n)),
    }
    # UTF-16 con BOM: Windows (GetPrivateProfileStringW, lo que usa Inno) lo lee con cualquier letra del nombre de
    # usuario; en la página de códigos se perdían las que no están (revisión del 01/12)
    with open(os.path.splitext(registro)[0] + ".ini", "w", encoding="utf-16") as fh:
        ini.write(fh)


def _manifest(mod_dir):
    return os.path.join(mod_dir, "manifest.json")


def _anotar_manifest(mod_dir, version):
    """Renglón de SheetMetal en el manifest del Administrador, como lo deja él (solo si el archivo ya existe). Es una
    ayuda para el Administrador: si el archivo está roto, no se toca y no frena la instalación."""
    ruta = _manifest(mod_dir)
    try:
        if not os.path.isfile(ruta):
            return False
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        if not isinstance(datos, dict) or SHEETMETAL_ID in datos:
            return False
        ahora = datetime.datetime.now(datetime.timezone.utc).isoformat()
        datos[SHEETMETAL_ID] = {"addon_id": SHEETMETAL_ID, "migrated": False, "first_installed": ahora,
                                "last_updated": ahora, "branch_display_name": "master", "extra_files": [],
                                "freecad_version": (version or "1.1.4").split(".")}
        with open(ruta, "w", encoding="utf-8") as fh:
            json.dump(datos, fh, indent=2)
        return True
    except (OSError, ValueError):
        return False


def _sacar_manifest(mod_dir):
    ruta = _manifest(mod_dir)
    if not os.path.isfile(ruta):
        return
    try:
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        if isinstance(datos, dict) and datos.pop(SHEETMETAL_ID, None) is not None:
            with open(ruta, "w", encoding="utf-8") as fh:
                json.dump(datos, fh, indent=2)
    except (OSError, ValueError):
        pass


def _sacar_solo_lectura(funcion, ruta, _info):
    """Para rmtree: un archivo de solo lectura se vuelve escribible y se intenta de nuevo."""
    try:
        os.chmod(ruta, 0o666)
        funcion(ruta)
    except OSError:
        pass


def _borrar(ruta):
    """Borra una carpeta o archivo (también de solo lectura). True si ya no está (algo abierto por otro programa
    puede impedirlo: entonces False, y quien llama no dice que lo sacó)."""
    if os.path.isdir(ruta) and not os.path.islink(ruta):
        shutil.rmtree(ruta, onerror=_sacar_solo_lectura)
    elif os.path.lexists(ruta):
        try:
            os.chmod(ruta, 0o666)
            os.remove(ruta)
        except OSError:
            pass
    return not os.path.lexists(ruta)


# ---------------------------------------------------------------- instalar / desinstalar

def instalar(mod_dir, registro, sheetmetal_zip, networkx_whl, freeworks_zip, huellas=None, freecad=None):
    """Instala SheetMetal, networkx y FreeWorks en la configuración de FreeCAD cuya carpeta Mod es mod_dir.

    huellas: {"sheetmetal": sha256, "networkx": sha256} (se vuelven a revisar acá; el instalador ya las revisó).
    freecad: {"nuestro": bool, "carpeta": str, "desinstalador": str} (lo anota; una corrida posterior no olvida que
    FreeCAD lo puso el instalador ni cuál era).
    Devuelve {"hecho": [...], "avisos": [...], "registro": {...}}. Si algo impide instalar, ErrorInstalacion y no
    queda nada de esta corrida (lo de corridas anteriores queda como estaba).
    """
    huellas = huellas or {}
    mod_dir = os.path.normpath(os.path.abspath(mod_dir))
    if os.path.basename(mod_dir) != "Mod" or (os.path.exists(mod_dir) and not os.path.isdir(mod_dir)):
        raise ErrorInstalacion("La carpeta de complementos de FreeCAD no es válida: %s" % mod_dir)
    hecho, avisos = [], []
    reg = leer_registro(registro)
    if not isinstance(reg.get("instalado"), dict):
        reg["instalado"] = {}
    reg["mod"] = mod_dir
    if freecad is not None:
        anterior = reg.get("freecad") if isinstance(reg.get("freecad"), dict) else {}
        reg["freecad"] = dict(anterior) if anterior.get("nuestro") else dict(freecad)

    # todo lo que se puede revisar sin tocar nada, primero
    for ruta, que, clave in ((sheetmetal_zip, "SheetMetal", "sheetmetal"), (networkx_whl, "networkx", "networkx"),
                             (freeworks_zip, "FreeWorks", None)):
        if not ruta or not os.path.isfile(ruta):
            raise ErrorInstalacion("Falta el archivo bajado de %s." % que)
        if clave:
            revisar_huella(ruta, (huellas[clave] or "") if clave in huellas else None, que)
        if clave == "networkx":
            revisar_zip(ruta, que, NETWORKX + "/__init__.py")
        else:
            revisar_zip(ruta, que, "package.xml", una_raiz=True)

    os.makedirs(mod_dir, exist_ok=True)
    base_temp = os.path.join(os.path.dirname(mod_dir), TEMPORAL)
    os.makedirs(base_temp, exist_ok=True)
    trabajo = tempfile.mkdtemp(prefix="corrida-", dir=base_temp)
    puestos = []  # (destino, viejo) de esta corrida, para deshacer si algo falla
    nuevo = {}
    try:
        # SheetMetal
        ya = hay_sheetmetal(mod_dir)
        if ya:
            if reg["instalado"].get("sheetmetal") is not True:  # el que puso este instalador no es noticia
                avisos.append("SheetMetal ya estaba instalado (%s): se deja como está." % os.path.basename(ya))
        else:
            raiz = extraer_raiz(sheetmetal_zip, os.path.join(trabajo, "sm"), "SheetMetal")
            if nombre_paquete(raiz) != SHEETMETAL_NAME:
                raise ErrorInstalacion("El archivo de SheetMetal no es el esperado.")
            destino = os.path.join(mod_dir, SHEETMETAL_ID)
            puestos.append((destino, poner(raiz, destino, trabajo)))
            nuevo["sheetmetal"] = True
            hecho.append("SheetMetal")

        # networkx (una rueda de Python es un zip: se extrae tal cual en la carpeta de paquetes)
        paquetes = carpeta_paquetes(mod_dir)
        if os.path.isfile(os.path.join(paquetes, NETWORKX, "__init__.py")):
            if not reg["instalado"].get("networkx"):
                avisos.append("networkx ya estaba instalado: se deja como está.")
        else:
            os.makedirs(paquetes, exist_ok=True)
            destino_nx = os.path.join(trabajo, "nx")
            with zipfile.ZipFile(networkx_whl) as z:
                z.extractall(destino_nx)
            nombres = []
            for n in sorted(os.listdir(destino_nx)):
                destino = os.path.join(paquetes, n)
                if os.path.lexists(destino):
                    continue  # lo que ya estaba es del usuario: ni se pisa ni se anota
                puestos.append((destino, poner(os.path.join(destino_nx, n), destino, trabajo)))
                nombres.append(n)
            nuevo["networkx"] = nombres
            hecho.append("networkx")

        # FreeWorks
        encontradas = buscar_freeworks(mod_dir)
        desarrollo = [c for c in encontradas if es_desarrollo(c)]
        ajena = os.path.join(mod_dir, FREEWORKS)
        if os.path.lexists(ajena) and nombre_paquete(ajena) != FREEWORKS:
            avisos.append("Hay una carpeta %s que no es una instalación de FreeWorks: no se toca ni se instala "
                          "FreeWorks. Muévala a otro lugar y vuelva a ejecutar el instalador." % FREEWORKS)
        elif desarrollo:
            avisos.append("Hay una copia de FreeWorks para desarrollo (%s): no se toca ni se instala otra."
                          % ", ".join(os.path.basename(c) for c in desarrollo))
        else:
            raiz = extraer_raiz(freeworks_zip, os.path.join(trabajo, "fw"), "FreeWorks")
            if nombre_paquete(raiz) != FREEWORKS:
                raise ErrorInstalacion("El archivo bajado de FreeWorks no es el esperado.")
            destino = os.path.join(mod_dir, FREEWORKS)
            habia = os.path.isdir(destino)
            puestos.append((destino, poner(raiz, destino, trabajo)))
            nuevo["freeworks"] = True
            hecho.append("FreeWorks (actualizado)" if habia else "FreeWorks")
    except BaseException:
        # deshacer esta corrida, de atrás para adelante: lo nuevo se saca y lo reemplazado vuelve a su lugar
        for destino, viejo in reversed(puestos):
            _borrar(destino)
            if viejo and os.path.exists(viejo) and not os.path.exists(destino):
                os.rename(viejo, destino)
        _borrar(trabajo)
        try:
            os.rmdir(base_temp)
        except OSError:
            pass
        raise
    # recién con todo puesto: manifest (ayuda, no frena), registro y limpieza
    if nuevo.get("sheetmetal") and _anotar_manifest(mod_dir, (freecad or {}).get("version")):
        nuevo["manifest"] = True
    for clave, valor in nuevo.items():
        reg["instalado"][clave] = valor
    if registro:
        escribir_registro(registro, reg)
    _borrar(trabajo)
    try:
        os.rmdir(base_temp)  # solo si quedó vacía
    except OSError:
        pass
    return {"hecho": hecho, "avisos": avisos, "registro": reg}


def desinstalar(registro):
    """Saca lo que el registro dice que puso el instalador (FreeCAD lo saca el instalador, con su desinstalador).

    Solo lo que sigue siendo lo que puso: Mod/FreeWorks con el package.xml de FreeWorks (y sin .git), Mod/sheetmetal con
    el de SheetMetal, y los nombres de networkx anotados. Nunca una copia de desarrollo, nada fuera de la carpeta Mod
    del registro y de su carpeta de paquetes, ni networkx si queda algún SheetMetal que lo usa. Lo que no se puede
    sacar (un archivo abierto) se avisa, no se cuenta como sacado. Al terminar, el registro queda vacío: otra corrida no
    saca nada (lo que el usuario ponga después es suyo).
    Devuelve {"sacado": [...], "avisos": [...], "registro": {...}}."""
    reg = leer_registro(registro)
    mod_dir = reg.get("mod")
    inst = reg.get("instalado") if isinstance(reg.get("instalado"), dict) else {}
    sacado, avisos = [], []
    if not mod_valida(mod_dir):
        return {"sacado": sacado, "avisos": ["No se encontró qué había instalado: no se sacó nada."], "registro": reg}

    queda = {}

    def sacar(ruta, que):
        if _borrar(ruta):
            sacado.append(que)
        else:
            queda[que.lower()] = "parcial"  # ya se reconoció como lo instalado; puede haber quedado a medias
            avisos.append("No se pudo sacar %s (%s): puede tener un archivo abierto. Bórrelo a mano." % (que, ruta))

    fw = os.path.join(mod_dir, FREEWORKS)
    if os.path.isdir(fw) and not es_desarrollo(fw) and (
            (inst.get("freeworks") is True and nombre_paquete(fw) == FREEWORKS) or inst.get("freeworks") == "parcial"):
        sacar(fw, "FreeWorks")
    sm = os.path.join(mod_dir, SHEETMETAL_ID)
    if os.path.isdir(sm) and ((inst.get("sheetmetal") is True and nombre_paquete(sm) == SHEETMETAL_NAME)
                              or inst.get("sheetmetal") == "parcial"):
        sacar(sm, "SheetMetal")
        if inst.get("manifest") is True:
            _sacar_manifest(mod_dir)
    nx = inst.get("networkx")
    if isinstance(nx, list) and nx:
        if hay_sheetmetal(mod_dir):
            avisos.append("networkx queda: lo usa el SheetMetal que sigue instalado.")
        else:
            paquetes = carpeta_paquetes(mod_dir)
            quedan = [n for n in nx if nombre_networkx(n) and not _borrar(os.path.join(paquetes, n))]
            if quedan:
                queda["networkx"] = quedan
                avisos.append("No se pudo sacar todo networkx (%s)." % ", ".join(quedan))
            else:
                sacado.append("networkx")
    _borrar(os.path.join(os.path.dirname(mod_dir), TEMPORAL))  # restos de una instalación cortada
    if registro and os.path.isfile(registro):
        vacio = dict(reg)
        vacio["instalado"] = queda  # lo que no se pudo sacar se intenta de nuevo la próxima vez
        escribir_registro(registro, vacio)
    return {"sacado": sacado, "avisos": avisos, "registro": reg}


# ---------------------------------------------------------------- línea de comandos (la usa el instalador)

def _escribir_mensaje(salida, texto):
    """<salida>.txt con el texto para el usuario, en la página de códigos de Windows (Inno lo lee así)."""
    if not salida:
        return
    try:
        with open(salida + ".txt", "w", encoding="mbcs" if os.name == "nt" else "utf-8", errors="replace") as fh:
            fh.write(texto)
    except OSError:
        pass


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
    i.add_argument("--freecad-nuestro", default="0", choices=("0", "1"))
    i.add_argument("--freecad-carpeta", default="")
    i.add_argument("--freecad-desinstalador", default="")
    i.add_argument("--salida", help="JSON con el resultado (y <salida>.txt con el mensaje para el usuario)")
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
                try:
                    with open(a.fuentes, encoding="utf-8") as fh:
                        f = json.load(fh)
                    huellas = {k: f[k]["sha256"] for k in ("sheetmetal", "networkx")}
                except (OSError, ValueError, KeyError, TypeError):
                    raise ErrorInstalacion("Falta la lista de huellas esperadas del instalador: no se instala.")
            freecad = {"nuestro": a.freecad_nuestro == "1", "carpeta": a.freecad_carpeta,
                       "desinstalador": a.freecad_desinstalador}
            res = instalar(a.mod, a.registro, a.sheetmetal, a.networkx, a.freeworks, huellas, freecad)
        else:
            res = desinstalar(a.registro)
        res.pop("registro", None)
        res["ok"] = True
        _escribir_mensaje(a.salida, "\r\n".join(res.get("avisos", [])))
    except ErrorInstalacion as e:
        res, codigo = {"ok": False, "error": str(e)}, COD_ERROR
        _escribir_mensaje(a.salida, str(e))
    except Exception as e:  # lo inesperado también llega al usuario, con el detalle técnico
        res, codigo = {"ok": False, "error": "Error inesperado: %s: %s" % (type(e).__name__, e)}, COD_INESPERADO
        _escribir_mensaje(a.salida, res["error"])
    texto = json.dumps(res, ensure_ascii=False, indent=2)
    if a.salida:
        with open(a.salida, "w", encoding="utf-8") as fh:
            fh.write(texto)
    print(texto)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
