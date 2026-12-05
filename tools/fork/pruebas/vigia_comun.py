# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Prueba vigía de la fase 6 (paso 2): busca en swui/ los enganches al funcionamiento interno de FreeCAD, para que
ninguno nuevo entre sin su chequeo de compatibilidad (docs/COMPAT_INVENTARIO.md). Parte del escáner del
inventario (D:/FreeCAD-26.3-mesa/sondas/escanear_enganches.py), afinado para pocas falsas alarmas: solo cuenta

  clase:<C++>      el nombre de una clase de la INTERFAZ de FreeCAD ("Gui::TreeWidget", "PartDesignGui::...",
                   "QSint::..."); los tipos de objeto ("PartDesign::Pad", "App::Link") son estables: no cuentan;
  import:<módulo>  un módulo interno de otro banco o addon (UtilsAssembly, JointObject, SheetMetalCmd, Show...);
  reemplaza:<x>    una asignación a algo de un módulo de FreeCAD (reemplazar una función de FreeCAD);
  pref:<ruta>      una preferencia de FreeCAD que no es de FreeWorks ("User parameter:BaseApp/Preferences/View").

Lo aceptado está en datos/vigia_enganches.json: "con_chequeo" (módulo -> {señal: clave del chequeo}, la clave
tiene que estar registrada con compat_check.register en algún módulo) y "deuda" (módulo -> [señales] todavía
sin chequeo: el paso 3 las va pasando a "con_chequeo"). Límite: no ve enganches de comportamiento ni nombres
armados con variables (eso, el diagnóstico completo y el revisor).

Comandos nativos: `comandos_nombrados()` junta los nombres de comandos de FreeCAD que FreeWorks usa
("Std_Placement", "Sketcher_Symmetry"...), para compararlos con los que registra FreeCAD
(datos/comandos_1.1.4.txt, sacado de FreeCAD 1.1.4 con la sonda p_comandos).

Sin FreeCAD: `python vigia_comun.py --mostrar` lista lo encontrado; `--regenerar` reescribe la deuda con lo de
hoy (solo al armar la lista; después, la deuda solo puede bajar).
"""

import ast
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(os.path.dirname(os.path.dirname(AQUI)))
SWUI = os.path.join(ADDON, "swui")
DATOS = os.path.join(AQUI, "datos", "vigia_enganches.json")
COMANDOS_11 = os.path.join(AQUI, "datos", "comandos_1.1.4.txt")
UNICO = "fork/fc_internals.py"  # el módulo único: sus señales van todas en "con_chequeo"

CLASE = re.compile(r"""["']((?:Gui|PartGui|PartDesignGui|SketcherGui|AssemblyGui|TechDrawGui|MatGui|QSint|"""
                   r"""SpreadsheetGui|MeasureGui|MeshGui|DraftGui)::[A-Za-z0-9_:]+)["']""")
PREF = re.compile(r"""User parameter:BaseApp/(?!Preferences/Mod/(?:SWUI|LikeSolidWorks|FreeWorks))[A-Za-z/]+""")
INTERNOS = {"UtilsAssembly", "JointObject", "CommandCreateJoint", "CommandInsertLink", "CommandCreateAssembly",
            "CommandCreateView", "CommandSolveAssembly", "Preferences", "SheetMetalCmd", "SheetMetalUnfolder",
            "SheetMetalUnfoldCmd", "SheetMetalBaseCmd", "SheetMetalBend", "SheetMetalTools", "SheetMetalLogger",
            "Show", "TechDrawGui", "PartDesignGui", "SketcherGui", "AssemblyGui", "MeasureGui", "MatGui", "PartGui",
            "ImportGui", "WizardShaft", "InvoluteGearFeature", "SprocketFeature", "Fasteners", "FastenersCmd",
            "freecad", "draftutils", "draftguitools", "DraftGui"}
FC = {"FreeCAD", "FreeCADGui", "App", "Gui", "Part", "Sketcher", "PartDesign", "TechDraw", "Spreadsheet",
      "Assembly", "Measure", "Materials", "Draft", "Import", "Mesh"}
COMANDO = re.compile(r"""["']((?:Std|Part|PartDesign|Sketcher|Assembly|TechDraw|Spreadsheet|Measure|Materials?|"""
                     r"""SheetMetal|SMx?|Draft|Import|Mesh|Start)_[A-Za-z0-9_]+)["']""")

# comandos nombrados que no existen en 1.1.4 A PROPÓSITO (prueba_comandos_nativos)
PROPOSITO = {
    "Assembly_CreateJoint": "prefijo: se arman Assembly_CreateJointFixed, ...Revolute, etc.",
    "Sketcher_External": "alternativa: se prueba primero Sketcher_External y si no está, el de 1.1.4",
    "Std_DrawStyleAsIs": "nombre de ícono (Std_DrawStyle es un grupo)",
    "Std_DrawStyleHiddenLine": "nombre de ícono",
    "Std_DrawStyleShaded": "nombre de ícono",
    "Std_DrawStyleWireframe": "nombre de ícono",
    "Std_MassProperties": "llega en 26.3: Propiedades físicas cede a lo nativo si está (#161)",
    "TechDraw_ExportPagePDF": "alternativa: comando de otras versiones de TechDraw",
}

def _modulos():
    for carpeta, _d, archivos in os.walk(SWUI):
        if "__pycache__" in carpeta:
            continue
        for f in sorted(archivos):
            if f.endswith(".py"):
                ruta = os.path.join(carpeta, f)
                yield os.path.relpath(ruta, SWUI).replace("\\", "/"), ruta


def _sin_comentarios(texto):
    return "\n".join("" if ln.lstrip().startswith("#") else ln for ln in texto.splitlines())


def _alias_y_imports(arbol):
    alias, internos = set(), set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            for a in n.names:
                partes = a.name.split(".")
                if partes[0] in FC or partes[0] in INTERNOS:
                    alias.add(a.asname or partes[0])  # reemplazar algo de un módulo interno también cuenta
                for p in partes:
                    if p in INTERNOS:
                        internos.add(a.name)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            partes = n.module.split(".")
            if partes[0] in FC or partes[0] in INTERNOS:
                for a in n.names:
                    alias.add(a.asname or a.name)
            if any(p in INTERNOS for p in partes):
                internos.add(n.module)
            for a in n.names:
                if a.name in INTERNOS and partes[0] in FC:
                    internos.add(n.module + "." + a.name)
    return alias, internos


def _reemplazos(arbol, alias):
    out = set()
    for n in ast.walk(arbol):
        objetivos = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AugAssign) else []
        for t in objetivos:
            if isinstance(t, ast.Attribute):
                base, nombres = t.value, []
                while isinstance(base, ast.Attribute):
                    nombres.append(base.attr)
                    base = base.value
                if isinstance(base, ast.Name) and base.id in alias:
                    out.add(".".join([base.id] + nombres[::-1] + [t.attr]))
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "setattr" and n.args:
            a0 = n.args[0]
            if isinstance(a0, ast.Name) and a0.id in alias:
                nombre = n.args[1].value if len(n.args) > 1 and isinstance(n.args[1], ast.Constant) else "?"
                out.add("%s.%s" % (a0.id, nombre))
    return out


def senales(texto):
    """Las señales de enganche de un módulo (conjunto de textos "tipo:valor")."""
    limpio = _sin_comentarios(texto)
    out = {"clase:" + m.group(1) for m in CLASE.finditer(limpio)}
    out |= {"pref:" + m.group(0).rstrip("/") for m in PREF.finditer(limpio)}
    try:
        arbol = ast.parse(texto)
    except SyntaxError as exc:
        return {"error:" + str(exc)}
    alias, internos = _alias_y_imports(arbol)
    out |= {"import:" + i for i in internos}
    out |= {"reemplaza:" + r for r in _reemplazos(arbol, alias)}
    return out


def escanear():
    """{módulo relativo a swui: [señales ordenadas]} de los que tienen alguna."""
    res = {}
    for rel, ruta in _modulos():
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            s = senales(fh.read())
        if s:
            res[rel] = sorted(s)
    return res


def claves_registradas():
    """Claves de chequeo registradas en el código (compat_check.register("clave", ...) o CHECK = "clave")."""
    pat = re.compile(r"""(?:register\(\s*|CHECK\s*=\s*)["']([a-z_0-9]+)["']""")
    out = set()
    for _rel, ruta in _modulos():
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            out |= set(pat.findall(fh.read()))
    return out


def comandos_nombrados():
    """{comando nativo: [módulos]} de los nombres de comandos de FreeCAD que aparecen en el código de FreeWorks."""
    out = {}
    for rel, ruta in _modulos():
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            limpio = _sin_comentarios(fh.read())
        for m in COMANDO.finditer(limpio):
            out.setdefault(m.group(1), set()).add(rel)
    return {k: sorted(v) for k, v in out.items()}


def leer_datos():
    with open(DATOS, encoding="utf-8") as fh:
        return json.load(fh)


def comparar(hallado, datos):
    """(nuevas, sobrantes, sin_clave): señales nuevas sin anotar; anotadas que ya no están; con_chequeo cuya
    clave no está registrada."""
    deuda = {m: set(v) for m, v in datos.get("deuda", {}).items()}
    con = {m: dict(v) for m, v in datos.get("con_chequeo", {}).items()}
    claves = claves_registradas()
    nuevas, sobrantes, sin_clave = [], [], []
    for mod, ss in hallado.items():
        aceptadas = deuda.get(mod, set()) | set(con.get(mod, {}))
        for s in ss:
            if s not in aceptadas:
                nuevas.append("%s  %s" % (mod, s))
    for mod in set(deuda) | set(con):
        tiene = set(hallado.get(mod, []))
        for s in sorted(deuda.get(mod, set()) | set(con.get(mod, {}))):
            if s not in tiene:
                sobrantes.append("%s  %s" % (mod, s))
    for mod, d in con.items():
        for s, clave in d.items():
            if clave not in claves:
                sin_clave.append("%s  %s -> %s" % (mod, s, clave))
    return sorted(nuevas), sorted(sobrantes), sorted(sin_clave)


def _regenerar():
    hallado = escanear()
    try:
        datos = leer_datos()
    except (OSError, ValueError):
        datos = {}
    con = datos.get("con_chequeo", {})
    deuda = {}
    for mod, ss in hallado.items():
        resto = [s for s in ss if s not in con.get(mod, {})]
        if resto:
            deuda[mod] = resto
    nuevo = {"_que": "Prueba vigía (fase 6): señales de enganche interno aceptadas. con_chequeo: módulo -> "
                     "{señal: clave de compat_check}; deuda: módulo -> señales todavía sin chequeo (el paso 3 las "
                     "pasa a con_chequeo). Ver tools/fork/pruebas/vigia_comun.py.",
             "con_chequeo": con, "deuda": deuda}
    with open(DATOS, "w", encoding="utf-8") as fh:
        json.dump(nuevo, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print("deuda: %d módulos, %d señales" % (len(deuda), sum(len(v) for v in deuda.values())))


if __name__ == "__main__":
    if "--regenerar" in sys.argv:
        _regenerar()
    else:
        h = escanear()
        for mod, ss in sorted(h.items()):
            print(mod)
            for s in ss:
                print("    " + s)
        print("%d módulos, %d señales" % (len(h), sum(len(v) for v in h.values())))
