# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Modo de prueba (fase 6, paso 4; plan aprobado por el usuario el 6/12, ver docs/ESTADO.md).

Con una versión de FreeCAD no probada (o a pedido, FreeWorks > Probar FreeWorks con esta versión...), prueba las
funciones de FreeWorks en un FreeCAD aparte y da UN solo resultado: qué funciona y qué no. Lo que no funciona queda
apagado con esa versión (compat_check.store_test_results), hasta probar de nuevo o "Prender todo de nuevo".

Cómo prueba: corre, de a una, pruebas de la batería (tools/fork/pruebas: las rápidas sin ventana y una lista corta
con ventana, sin las de medidas al azar, que necesitan Hypothesis) y un recorrido de todos los chequeos
(prueba_ventana_modo_chequeos). Al final saca las capturas del álbum de referencia (prueba_ventana_capturas, fase 6,
paso 5) en la carpeta de esa versión: no apagan nada (el aspecto lo juzga una persona con "Ver capturas"). Cada prueba en su propio FreeCAD, con COPIA de la configuración (-u / -s), en un
escritorio de Windows aparte que no se ve: no saca el foco ni el teclado al usuario (sonda r_foco, 6/12). Los
FreeCAD de prueba van en un "Job" de Windows que los corta si se cierra el FreeCAD del usuario.

La lógica va en funciones (`families`, `test_list`, `Run`, `run_blocking`, `summarize`, `summary_text`); la ventana
(`start_with_gui`) solo las llama.
"""

import json
import os
import queue
import shutil
import sys
import tempfile
import threading
import time
import traceback

import FreeCAD

from swui.fork import compat_check as cc

ADDON = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TESTS_DIR = os.path.join(ADDON, "tools", "fork", "pruebas")
LAUNCHER = os.path.join(TESTS_DIR, "_lanzar.py")
CHECKS_TEST = "prueba_ventana_modo_chequeos"  # recorre todos los chequeos y anota el resultado de cada uno
ALBUM_TEST = "prueba_ventana_capturas"  # las capturas del álbum (paso 5): la última, sin reintento, no apaga nada
# segundos por prueba, los mismos que la batería (correr.py; normalmente tardan 1 a 10 y 25 a 90); una prueba puede
# pedir más con TIEMPO_MAXIMO = N, y CONOCIDO_TIEMPO = "#N" dice que un corte por tiempo es un cuelgue ya registrado
RAPID_TIMEOUT, WINDOW_TIMEOUT = 240, 600
# Preferencias fijas en la COPIA de la configuración (como correr.py): las pruebas comparan textos en castellano y
# medidas en mm, y un amigo puede tener FreeCAD en inglés o en pulgadas (revisión del paso 4)
FIXED_PREFS = [
    (("BaseApp", "Preferences", "General"), "FCText", "Language", "Spanish (Argentina)"),
    (("BaseApp", "Preferences", "General"), "FCInt", "UseLocaleFormatting", "0"),
    (("BaseApp", "Preferences", "General"), "FCBool", "SubstituteDecimalSeparator", "0"),
    (("BaseApp", "Preferences", "Units"), "FCInt", "UserSchema", "0"),
    (("BaseApp", "Preferences", "Units"), "FCInt", "Decimals", "2"),
    (("BaseApp", "Preferences", "Mod", "SWUI", "Ribbon"), "FCText", "SWUI_ComponentLinearPattern",
     "SWUI_MirrorComponents"),
    (("BaseApp", "Preferences", "Mod", "SWUI", "Ribbon"), "FCText", "SWUI_MoveBodies", "SWUI_DeleteBodies"),
]

# Funciones de FreeWorks y las pruebas que las prueban. Clave de compat_check: una que ya existe (si apaga algo,
# lo apaga) o una nueva de acá (solo avisa: esas funciones no se pueden apagar solas). Pruebas: nombre del archivo
# sin ".py"; las "prueba_ventana_*" necesitan la ventana de FreeCAD.
_FAMILIES = [
    ("croquis_sw", "Croquis estilo SW (entidades, cotas, relaciones)",
     "las herramientas de croquis de FreeCAD siguen; revise lo que hagan las de FreeWorks",
     ["prueba_croquis_entidades", "prueba_croquis_cota_atada", "prueba_croquis_borrar_cota_formulas",
      "prueba_croquis_cota_sobra_funcion", "prueba_croquis_equidistanciar_recta", "prueba_esquina_pasos",
      "prueba_ventana_croquis_esc_linea"]),
    ("aristas_modelo", "Aristas del modelo dentro del croquis",
     "elija las aristas con Convertir entidades; revise que no se enganchen las tapadas",
     ["prueba_ventana_croquis_arista_tapada"]),
    ("operaciones_pieza", "Operaciones de pieza (extruir, redondeo, taladro, matrices, planos de referencia)",
     "las operaciones de Part Design de FreeCAD; revise el resultado de las de FreeWorks",
     ["prueba_taladro_cancelar_sin_aceptar", "prueba_taladro_perfil_arista", "prueba_suprimir_chaflan_hijos",
      "prueba_matrices_demasiadas", "prueba_matriz_copias_superpuestas", "prueba_referencia_plano_origen",
      "prueba_ventana_extruir_textos", "prueba_ventana_redondeo_cancelar"]),
    ("multicuerpo", "Varios sólidos en una pieza (alcance, eliminar y conservar sólidos)",
     "las operaciones de Part Design de FreeCAD con un sólido por Cuerpo",
     ["prueba_multicuerpo_quitar_alcance", "prueba_eliminar_solidos_reintentar",
      "prueba_ventana_conservar_solido_un_paso"]),
    ("mover_cara", "Mover y girar cara", "Extruir, Cortar y Ángulo de salida de FreeCAD",
     ["prueba_ventana_mover_cara_suelto_un_paso"]),
    ("chapa_sheetmetal", None, None,
     ["prueba_chapa_contenedor_pieza", "prueba_chapa_desarrollo_sigue", "prueba_chapa_cara_arriba_desarrollo",
      "prueba_muescas_plegado", "prueba_ventana_chapa_lineas_plegado"]),
    ("soldadas", "Piezas soldadas (miembros, esquinas, tapas y cartelas)",
     "revise las esquinas y los largos de los miembros antes de cortar",
     ["prueba_inglete_sigue_esqueleto", "prueba_tope_sigue_esqueleto", "prueba_tapa_cartela_casos",
      "prueba_tapa_cartela_siguen", "prueba_miembro_alargue_editado", "prueba_miembro_solo_rectas",
      "prueba_soldada_archivo_anterior", "prueba_soldada_copiar"]),
    ("ensamblaje_interno", None, None,
     ["prueba_relacion_no_salta_de_cara", "prueba_ventana_coincidente_90",
      "prueba_ventana_insertar_primero_fijo", "prueba_ventana_tangente_fija_quieta"]),
    ("editar_pieza_ensamblaje", "Editar una pieza dentro del ensamblaje",
     "abra la pieza en su propia ventana para cambiarla",
     ["prueba_ventana_editar_pieza", "prueba_ventana_editar_pieza_deshacer_cartel"]),
    ("configuraciones", "Configuraciones (piezas, chapa y ensamblajes)",
     "la tabla de configuración de la planilla de FreeCAD; revise cada configuración",
     ["prueba_config_agregar_con_error", "prueba_config_croquis_desactivado", "prueba_config_largo_redondeos",
      "prueba_config_padre_suprimido", "prueba_ventana_config_nueva_deshacer"]),
    ("ecuaciones_evaluar", "Ecuaciones, material y propiedades físicas",
     "las expresiones y la planilla de FreeCAD; revise los valores",
     ["prueba_ecuaciones_desborde_castellano", "prueba_ecuaciones_operacion_no_construye",
      "prueba_ecuaciones_varset_interno", "prueba_formulas_tras_rehacer", "prueba_material_quitado_nativo"]),
    ("arbol", None, None, ["prueba_clic_derecho_tabla", "prueba_ventana_arrastre_arbol"]),
    ("ancla_menu", None, None, ["prueba_ventana_clic_derecho_sw"]),
    ("archivos", "Abrir y guardar (sin quedar modificado, sin FreeWorks)",
     "guarde con otro nombre y revise el archivo al abrirlo",
     ["prueba_abrir_no_modifica", "prueba_guardar_sin_freeworks", "prueba_ventana_titulo_modificado"]),
    ("navegacion_sw", None, None, ["prueba_ventana_giro_como_sw"]),
    ("teclas_sw", "Teclas como SW (barra espaciadora = Medir)",
     "abra Medir desde la cinta (pestaña Evaluar); la barra espaciadora puede ocultar lo elegido",
     ["prueba_ventana_espacio_arbol"]),
    ("deshacer", "Deshacer y rehacer de las herramientas de FreeWorks",
     "guarde antes de probar algo nuevo y use Deshacer con cuidado",
     ["prueba_safe_ops", "prueba_transaccion_vacia", "prueba_transacciones_por_safe_ops"]),
    ("ia", "Puente con la IA", "el puente queda igual; revise lo que haga la IA",
     ["prueba_ia_script_documento_nuevo", "prueba_ia_script_otro_documento"]),
    ("comandos_nativos", None, None, ["prueba_comandos_nativos", "prueba_paneles_registrados"]),
]


def families():
    """[(clave, nombre, qué queda si no funciona, [pruebas])]; nombre y qué queda salen de compat_check si la clave
    ya existía allá."""
    out = []
    for key, label, fallback, tests in _FAMILIES:
        e = cc.entry(key)
        if label is None:
            label = e["label"] if e else key
            fallback = e["fallback"] if e else ""
        out.append((key, label, fallback, list(tests)))
    return out


def install():
    """Registrar las claves nuevas (solo avisan: lo que no funciona lo dice el resultado). Sin chequeo propio: las
    decide el modo de prueba."""
    for key, label, fallback, _tests in _FAMILIES:
        if label is not None and cc.entry(key) is None:
            cc.register(key, label, "nada interno de FreeCAD por sí mismo: lo prueba el modo de prueba",
                        fallback, check=None, when="diagnostico", warn_only=True)


def is_window_test(name):
    return name.startswith("prueba_ventana_")


def test_list():
    """Las pruebas a correr, en orden: el recorrido de los chequeos primero, después las rápidas, después las de
    ventana. Las que no están (copia de FreeWorks sin tools/) quedan afuera: el resultado dice "sin probar"."""
    names = [CHECKS_TEST]
    for _key, _label, _fallback, tests in _FAMILIES:
        names += [t for t in tests if t not in names]
    names.sort(key=lambda n: (n != CHECKS_TEST, is_window_test(n), n))
    return names + [ALBUM_TEST]


# --- Dónde está FreeCAD y su configuración ----------------------------------------------------------------------


def freecad_exe(window):
    """El FreeCAD (window=True) o FreeCADCmd que está corriendo ahora, o "" si no se encuentra."""
    home = FreeCAD.getHomePath()
    names = ("FreeCAD.exe", "freecad.exe") if window else ("FreeCADCmd.exe", "freecadcmd.exe")
    if sys.platform != "win32":
        names = ("FreeCAD", "freecad") if window else ("FreeCADCmd", "freecadcmd")
    for n in names:
        p = os.path.join(home, "bin", n)
        if os.path.isfile(p):
            return p
    return ""


def config_files():
    """(user.cfg, system.cfg) que usa este FreeCAD (los de -u / -s si se dieron)."""
    user = FreeCAD.ConfigGet("UserParameter") or os.path.join(FreeCAD.getUserConfigDir(), "user.cfg")
    system = FreeCAD.ConfigGet("SystemParameter") or os.path.join(FreeCAD.getUserConfigDir(), "system.cfg")
    return user, system


def fix_preferences(cfg):
    """Dejar en la copia de user.cfg las preferencias de FIXED_PREFS (nunca en la del usuario)."""
    import xml.etree.ElementTree as ET

    tree = ET.parse(cfg)
    root = tree.getroot()
    group = root.find("FCParamGroup[@Name='Root']")
    if group is None:
        group = ET.SubElement(root, "FCParamGroup", Name="Root")
    for steps, kind, name, value in FIXED_PREFS:
        g = group
        for step in steps:
            h = g.find("FCParamGroup[@Name='%s']" % step)
            if h is None:
                h = ET.SubElement(g, "FCParamGroup", Name=step)
            g = h
        e = g.find("%s[@Name='%s']" % (kind, name))
        if e is None:
            e = ET.SubElement(g, kind, Name=name)
        if kind == "FCText":
            e.text = value
        else:
            e.set("Value", value)
    tree.write(cfg, encoding="utf-8", xml_declaration=True)


def test_limits(path):
    """(segundos, ficha_del_cuelgue_conocido) de una prueba: TIEMPO_MAXIMO y CONOCIDO_TIEMPO, como correr.py."""
    import re

    limit = WINDOW_TIMEOUT if is_window_test(os.path.basename(path)) else RAPID_TIMEOUT
    known = ""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return limit, known
    m = re.search(r"^TIEMPO_MAXIMO\s*=\s*(\d+)", text, re.M)
    if m:
        limit = max(limit, int(m.group(1)))
    m = re.search(r'^CONOCIDO_TIEMPO\s*=\s*"(#\d+)"', text, re.M)
    if m:
        known = m.group(1)
    return limit, known


def clean_old_folders(days=1):
    """Borrar carpetas de corridas viejas que quedaron (FreeCAD cerrado a mitad de una prueba): solo las del modo
    de prueba, de más de `days` días."""
    base = tempfile.gettempdir()
    try:
        names = os.listdir(base)
    except OSError:
        return
    for n in names:
        p = os.path.join(base, n)
        try:
            if n.startswith("freeworks_modo_prueba_") and os.path.isdir(p) \
                    and time.time() - os.path.getmtime(p) > days * 86400:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass


def missing_requirements():
    """Lo que falta para poder probar (lista de textos en castellano; vacía si se puede)."""
    out = []
    if not os.path.isfile(LAUNCHER):
        out.append("las pruebas de FreeWorks (carpeta tools/fork/pruebas)")
    if not freecad_exe(True) or not freecad_exe(False):
        out.append("el programa FreeCAD en %s" % os.path.join(FreeCAD.getHomePath(), "bin"))
    if not os.path.isfile(config_files()[0]):
        out.append("la configuración de FreeCAD (user.cfg)")
    return out


# --- Lanzar un FreeCAD de prueba sin que se vea (Windows: escritorio aparte + Job) -------------------------------


class _Windows:
    """Escritorio de Windows aparte (lo que se abre ahí no se ve ni saca el foco) y un Job que corta los FreeCAD
    de prueba si se cierra este FreeCAD."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as W

        self.ct, self.W = ctypes, W
        self.u32 = ctypes.WinDLL("user32", use_last_error=True)
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.u32.CreateDesktopW.restype = W.HANDLE
        self.u32.CreateDesktopW.argtypes = [W.LPCWSTR, W.LPCWSTR, ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.c_void_p]
        self.u32.CloseDesktop.argtypes = [W.HANDLE]
        self.k32.CreateJobObjectW.restype = W.HANDLE
        self.k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, W.LPCWSTR]
        self.k32.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
        self.k32.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
        self.k32.ResumeThread.argtypes = [W.HANDLE]
        self.k32.CloseHandle.argtypes = [W.HANDLE]
        self.k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
        self.k32.WaitForSingleObject.restype = W.DWORD
        self.desktop_name = "FreeWorksPrueba%d" % os.getpid()
        self.desktop = self.u32.CreateDesktopW(self.desktop_name, None, None, 0, 0x10000000, None)  # GENERIC_ALL
        if not self.desktop:
            raise OSError("CreateDesktop: %d" % ctypes.get_last_error())
        self.job = self.k32.CreateJobObjectW(None, None)

        class LIMITS(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", W.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", W.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", W.DWORD), ("SchedulingClass", W.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rt", "wt", "ot")]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", LIMITS), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        info = EXT()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if self.job and not self.k32.SetInformationJobObject(self.job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.k32.CloseHandle(self.job)  # un Job que no corta al cerrar no sirve: se cortan por número (cancel)
            self.job = None

    def launch(self, args, env, out_path):
        """Lanza el proceso en el escritorio aparte, con la salida a out_path. Devuelve (pid, handle)."""
        import msvcrt

        ct, W = self.ct, self.W

        class SI(ct.Structure):
            _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
                        ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                        ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
                        ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                        ("lpReserved2", ct.c_void_p), ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE),
                        ("hStdError", W.HANDLE)]

        class PI(ct.Structure):
            _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD),
                        ("dwThreadId", W.DWORD)]

        out = open(out_path, "wb")  # noqa: SIM115 (se cierra abajo, después de lanzar)
        try:
            h = msvcrt.get_osfhandle(out.fileno())
            os.set_handle_inheritable(h, True)
            si = SI()
            si.cb = ct.sizeof(si)
            si.lpDesktop = self.desktop_name
            si.dwFlags = 0x100  # STARTF_USESTDHANDLES
            si.hStdOutput = si.hStdError = h
            pi = PI()
            cmd = " ".join('"%s"' % a if (" " in a or not a) else a for a in args)
            block = "".join("%s=%s\0" % kv for kv in env.items()) + "\0"
            flags = 0x4 | 0x400 | 0x08000000  # CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT | CREATE_NO_WINDOW
            ok = self.k32.CreateProcessW(None, ct.create_unicode_buffer(cmd), None, None, True, flags,
                                         ct.create_unicode_buffer(block), None, ct.byref(si), ct.byref(pi))
            if not ok:
                raise OSError("CreateProcess: %d" % ct.get_last_error())
            if self.job and not self.k32.AssignProcessToJobObject(self.job, pi.hProcess):
                FreeCAD.Console.PrintLog("[FreeWorks] Modo de prueba: el FreeCAD de prueba quedó sin Job (%d)\n"
                                         % ct.get_last_error())
            self.k32.ResumeThread(pi.hThread)
            self.k32.CloseHandle(pi.hThread)
            return pi.dwProcessId, pi.hProcess
        finally:
            out.close()

    def wait(self, handle, ms):
        """True si el proceso terminó."""
        return self.k32.WaitForSingleObject(handle, int(ms)) == 0

    def close_process(self, handle):
        self.k32.CloseHandle(handle)

    def close(self):
        try:
            if self.job:
                self.k32.CloseHandle(self.job)  # corta lo que haya quedado (KILL_ON_JOB_CLOSE)
            self.u32.CloseDesktop(self.desktop)
        except Exception:
            pass


class _Plain:
    """Fuera de Windows: el FreeCAD de prueba se ve (no hay escritorio aparte). Sin probar."""

    def launch(self, args, env, out_path):
        import subprocess

        out = open(out_path, "wb")  # noqa: SIM115
        try:
            p = subprocess.Popen(args, env=env, stdout=out, stderr=subprocess.STDOUT)
        finally:
            out.close()
        return p.pid, p

    def wait(self, handle, ms):
        try:
            handle.wait(timeout=ms / 1000.0)
            return True
        except Exception:
            return False

    def close_process(self, handle):
        pass

    def close(self):
        pass


def kill_pid(pid):
    """Cortar un FreeCAD de prueba y lo que haya lanzado, por su número (nunca por nombre)."""
    import subprocess

    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                           creationflags=0x08000000)
        else:
            os.kill(pid, 9)
    except Exception:
        pass


# --- La corrida -----------------------------------------------------------------------------------------------


class Run:
    """Una corrida del modo de prueba, en un hilo aparte (no frena FreeCAD). Los avisos de progreso van a
    `events` (una cola): ("empieza", i, total, prueba), ("termina", i, total, prueba, resultado), ("fin", datos)."""

    def __init__(self, tests=None, tests_dir=None):
        self.tests_dir = tests_dir or TESTS_DIR
        self.tests = list(tests) if tests is not None else test_list()
        self.events = queue.Queue()
        self.results = {}
        self.checks = {}  # clave -> [estado, motivo, detalle] (lo peor que se vio)
        self.cancelled = False
        self.done = False
        self.current_pid = None
        self.thread = None
        self.tmp = None
        self.started = None
        self.data = None
        self.checks_seen = False  # el recorrido de los chequeos (CHECKS_TEST) dejó su archivo
        self.album_dir = None  # dónde quedan las capturas del álbum de esta versión (si se sacan)
        if ALBUM_TEST in self.tests:
            try:
                from swui.fork import album

                self.album_dir = album.carpeta_version()
            except Exception:
                self.album_dir = None

    # -- control --
    def start(self):
        self.started = time.time()
        self.thread = threading.Thread(target=self._loop, name="FreeWorksModoPrueba", daemon=True)
        self.thread.start()
        return self

    def cancel(self):
        self.cancelled = True
        pid = self.current_pid
        if pid:
            kill_pid(pid)

    def wait(self, timeout=None):
        if self.thread is not None:
            self.thread.join(timeout)
        return self.done

    # -- trabajo --
    def _loop(self):
        launcher = None
        try:
            clean_old_folders()
            self.tmp = tempfile.mkdtemp(prefix="freeworks_modo_prueba_")
            launcher = _Windows() if sys.platform == "win32" else _Plain()
            total = len(self.tests)
            for i, name in enumerate(self.tests):
                if self.cancelled:
                    break
                self.events.put(("empieza", i, total, name))
                res = self._try(launcher, name)
                if not (res.get("ok") or res.get("conocido") or res.get("sin_probar") or self.cancelled
                        or name == ALBUM_TEST):
                    # otra vez, por las dudas (la PC cargada, un cuelgue suelto): solo una falla que se repite apaga
                    first = res
                    res = self._try(launcher, name)
                    res["reintentada"] = True
                    if not res.get("ok"):
                        res.setdefault("primera", _first_line(first.get("error")))
                res["nombre"] = name
                self.results[name] = res
                self.events.put(("termina", i, total, name, res))
        except Exception:
            self.results["(modo de prueba)"] = {"ok": False, "sin_probar": True, "nombre": "(modo de prueba)",
                                               "error": traceback.format_exc(limit=8)}
        finally:
            if launcher is not None:
                launcher.close()
            if self.tmp:
                shutil.rmtree(self.tmp, ignore_errors=True)
            album_info = None
            if self.album_dir and not self.cancelled:
                try:
                    from swui.fork import album

                    album_info = album.resumen(self.album_dir)
                except Exception:
                    album_info = None
            self.data = summarize(self.results, self.checks, cancelled=self.cancelled,
                                  seconds=time.time() - (self.started or time.time()), checks_seen=self.checks_seen,
                                  album=album_info)
            self.done = True
            self.events.put(("fin", self.data))

    def _try(self, launcher, name):
        try:
            return self._one(launcher, name)
        except Exception:
            return {"ok": False, "sin_probar": True, "error": traceback.format_exc(limit=6)}

    def _one(self, launcher, name):
        path = os.path.join(self.tests_dir, name + ".py")
        if not os.path.isfile(path):
            return {"ok": False, "sin_probar": True, "error": "no está la prueba %s" % name}
        window = is_window_test(name)
        exe = freecad_exe(window)
        if not exe:
            return {"ok": False, "sin_probar": True, "error": "no se encontró FreeCAD%s" % ("" if window else "Cmd")}
        work = tempfile.mkdtemp(prefix=name[:30] + "_", dir=self.tmp)
        user, system = config_files()
        cfg_user, cfg_system = os.path.join(work, "user.cfg"), os.path.join(work, "system.cfg")
        shutil.copy(user, cfg_user)
        fix_preferences(cfg_user)
        if os.path.isfile(system):
            shutil.copy(system, cfg_system)
        result = os.path.join(work, "resultado.json")
        checks = os.path.join(work, "chequeos.json")
        temp = os.path.join(work, "temp")
        os.makedirs(temp)
        env = dict(os.environ)
        album_test = name == ALBUM_TEST
        if album_test and self.album_dir:
            # las capturas de la corrida anterior con esta versión ya no valen: se borran recién ahora (cancelar
            # antes no las pierde) y, si no se puede preparar la carpeta, solo las capturas quedan sin probar
            try:
                shutil.rmtree(self.album_dir, ignore_errors=True)
                os.makedirs(self.album_dir, exist_ok=True)
            except OSError as exc:
                return {"ok": False, "sin_probar": True, "error": "no se pudo preparar la carpeta del álbum: %s" % exc}
        env.update({"FW_RESULTADO": result, "FW_PRUEBA": path, "FW_CHEQUEOS": checks, "FREECAD_USER_TEMP": temp,
                    "TEMP": temp, "TMP": temp, "PYTHONIOENCODING": "utf-8", cc.TEST_CHILD_ENV: "1"})
        for k in ("FW_COBERTURA", "FW_HORA_TOPE", "FW_ALBUM_SALIDA"):
            env.pop(k, None)
        if album_test:
            # las capturas no apagan nada: tampoco por los chequeos que se corran adentro (revisión del 7/12)
            env.pop("FW_CHEQUEOS", None)
            if self.album_dir:
                env["FW_ALBUM_SALIDA"] = self.album_dir
        launcher_py = os.path.join(self.tests_dir, "_lanzar.py")
        args = [exe, "-u", cfg_user, "-s", cfg_system, launcher_py]
        limit, known_hang = test_limits(path)
        t0 = time.time()
        pid, handle = launcher.launch(args, env, os.path.join(work, "salida.txt"))
        self.current_pid = pid
        timed_out = False
        try:
            while not launcher.wait(handle, 500):
                if self.cancelled:
                    kill_pid(pid)
                    break
                if time.time() - t0 > limit:
                    timed_out = True
                    kill_pid(pid)
                    break
            launcher.wait(handle, 5000)
        finally:
            self.current_pid = None
            launcher.close_process(handle)
        res = None
        if os.path.isfile(result):
            try:
                with open(result, encoding="utf-8") as fh:
                    res = json.load(fh)
            except ValueError:
                res = None
        if res is None:
            tail = ""
            try:
                with open(os.path.join(work, "salida.txt"), encoding="utf-8", errors="replace") as fh:
                    tail = fh.read()[-1500:]
            except OSError:
                pass
            if self.cancelled:
                res = {"ok": False, "sin_probar": True, "error": "cancelada"}
            else:
                res = {"ok": False, "error": ("se pasó de %d s (se colgó)" % limit if timed_out
                                              else "no dejó resultado") + (":\n" + tail if tail else "")}
                if timed_out and known_hang:
                    res["conocido"] = known_hang  # cuelgue suelto ya registrado (solo el corte por tiempo)
        if os.path.isfile(result + ".log"):
            try:
                with open(result + ".log", encoding="utf-8", errors="replace") as fh:
                    res["registro"] = fh.read()[-4000:]
            except OSError:
                pass
        if not album_test and self._merge_checks(checks) and name == CHECKS_TEST:
            self.checks_seen = True
        res["segundos"] = round(time.time() - t0, 1)
        return res

    def _merge_checks(self, path):
        """Juntar los chequeos que anotó una prueba (lo peor de cada uno). True si dejó su archivo."""
        if not os.path.isfile(path):
            return False
        try:
            with open(path, encoding="utf-8") as fh:
                seen = clean_checks(json.load(fh))
        except (OSError, ValueError):
            return False
        rank = {cc.FAIL: 3, cc.ERROR: 2, cc.OK: 1}
        for key, v in seen.items():
            old = self.checks.get(key)
            if old is None or rank.get(v[0], 0) > rank.get(old[0], 0):
                self.checks[key] = v
        return True


def run_blocking(tests=None, tests_dir=None, store=False, timeout=None):
    """Correr el modo de prueba y esperar (para guiones y pruebas). Devuelve los datos del resultado (summarize);
    con store=True los guarda para esta versión y apaga lo que no funciona."""
    r = Run(tests, tests_dir).start()
    r.wait(timeout)
    if not r.done:
        r.cancel()
        r.wait(30)
    if store and r.data:
        cc.store_test_results(r.data)  # no guarda una corrida cancelada ni una que no pudo probar nada
    return r.data


# --- Resultado -------------------------------------------------------------------------------------------------


def _first_line(error):
    lines = [x.strip() for x in str(error or "").strip().splitlines() if x.strip()]
    for x in reversed(lines):
        if x.startswith(("AssertionError", "Error", "RuntimeError", "Exception", "se pasó", "no dejó", "no está")):
            return x[:300]
    return lines[-1][:300] if lines else ""


def summarize(results, checks=None, cancelled=False, seconds=0.0, checks_seen=None, album=None):
    """Datos del resultado: {"version", "fecha", "segundos", "cancelada", "sin_resultado", "funciones": [{clave,
    nombre, estado, en_su_lugar, pruebas: [[nombre, estado, error]]}], "chequeos": {clave: [estado, motivo, detalle]},
    "fallas": {clave: [motivo, detalle]}} (fallas: lo que queda apagado). sin_resultado: no se pudo probar (no corrió
    ninguna prueba o falló el modo de prueba mismo): no se guarda ni se apaga nada. checks_seen: el recorrido de los
    chequeos dejó su archivo (None: no se sabe; se mira solo si corrió). album: album.resumen() de las capturas de
    esta versión, o None (no apagan nada)."""
    results = results if isinstance(results, dict) else {}
    checks = clean_checks(checks)
    funcs, fallas = [], {}
    for key, label, fallback, tests in families():
        rows, bad, ran = [], [], 0
        for t in tests:
            r = results.get(t)
            if not isinstance(r, dict) or r.get("sin_probar"):
                rows.append([t, "sin probar", str((r if isinstance(r, dict) else {}).get("error") or "")[:300]])
                continue
            ran += 1
            if r.get("ok") or r.get("conocido"):  # conocido: falló por su error ya registrado (#N)
                rows.append([t, cc.OK + (" (error conocido %s)" % r["conocido"]), ""] if not r.get("ok") else
                            [t, cc.OK, ""])
            else:
                rows.append([t, cc.FAIL, _first_line(r.get("error"))])
                bad.append(rows[-1])
        st = cc.FAIL if bad else (cc.OK if ran else "sin probar")
        ck = checks.get(key)
        if ck and ck[0] == cc.FAIL:
            st = cc.FAIL
        funcs.append({"clave": key, "nombre": label, "estado": st, "en_su_lugar": fallback, "pruebas": rows})
        if bad:
            fallas[key] = ["falló la prueba %s" % ", ".join(b[0] for b in bad),
                           "\n".join("%s: %s" % (b[0], b[2]) for b in bad)]
    for key, (st, reason, detail) in checks.items():
        if st == cc.FAIL and key not in fallas:
            fallas[key] = [reason or "el chequeo dio que no", detail or ""]
    rc = results.get(CHECKS_TEST)
    ran_checks = isinstance(rc, dict) and not rc.get("sin_probar") and checks_seen is not False
    ran_any = any(isinstance(results.get(t), dict) and not results[t].get("sin_probar")
                  for _k, _l, _f, tests in families() for t in tests)
    no_result = not cancelled and (not ran_any or "(modo de prueba)" in results)
    try:
        seconds = max(0, round(float(seconds or 0)))
    except (TypeError, ValueError):
        seconds = 0
    return {"version": cc.freecad_version(), "fecha": time.strftime("%d/%m/%Y %H:%M"), "segundos": seconds,
            "cancelada": bool(cancelled), "sin_resultado": bool(no_result), "funciones": funcs, "chequeos": checks, "chequeos_corridos": ran_checks,
            "fallas": fallas, "album": album if isinstance(album, dict) else None,
            "pruebas": {str(n): {"ok": bool(r.get("ok")), "segundos": r.get("segundos"),
                                 "sin_probar": bool(r.get("sin_probar")), "conocido": str(r.get("conocido") or ""),
                                 "reintentada": bool(r.get("reintentada")), "error": _first_line(r.get("error"))}
                        for n, r in results.items() if isinstance(r, dict)}}


def clean_checks(checks):
    """{clave: [estado, motivo, detalle]} solo con lo que está bien armado (estado conocido; textos)."""
    out = {}
    if not isinstance(checks, dict):
        return out
    for key, v in checks.items():
        if not isinstance(key, str) or not isinstance(v, (list, tuple)) or not v:
            continue
        if v[0] not in (cc.OK, cc.FAIL, cc.ERROR):
            continue
        out[key] = [v[0], str(v[1]) if len(v) > 1 and v[1] is not None else "",
                    str(v[2]) if len(v) > 2 and v[2] is not None else ""]
    return out


def _as(value, kind, default):
    return value if isinstance(value, kind) else default


def summary_text(data):
    """El resultado en castellano, para copiar o mandar. Acepta datos incompletos o mal armados (lo guardado en la
    configuración puede venir de otra versión de FreeWorks o estar roto)."""
    if not isinstance(data, dict) or not data:
        return "FreeWorks: sin resultado del modo de prueba"
    secs = _as(data.get("segundos"), (int, float), 0)
    lines = ["FreeWorks: modo de prueba con FreeCAD %s (%s, %d min)" % (
        data.get("version", "?"), data.get("fecha", "?"), round(secs / 60.0)), "=" * 60]
    tests = _as(data.get("pruebas"), dict, {})
    if data.get("cancelada"):
        lines += ["CANCELADA: no se apagó nada.", ""]
    elif data.get("sin_resultado"):
        lines += ["NO SE PUDO PROBAR: no se apagó nada.", ""]
        err = _as(tests.get("(modo de prueba)"), dict, {}).get("error")
        if err:
            lines += ["    %s" % err, ""]
    for f in _as(data.get("funciones"), list, []):
        if not isinstance(f, dict):
            continue
        lines.append("[%s] %s" % (f.get("estado", "?"), f.get("nombre", f.get("clave", "?"))))
        if f.get("estado") == cc.FAIL:
            lines.append("    en su lugar: %s" % f.get("en_su_lugar", ""))
            lines += ["    %s: %s" % (p[0], p[2]) for p in _as(f.get("pruebas"), list, [])
                      if isinstance(p, (list, tuple)) and len(p) > 2 and p[1] == cc.FAIL]
    checks = clean_checks(data.get("chequeos"))
    bad_checks = [(k, v) for k, v in sorted(checks.items()) if v[0] in (cc.FAIL, cc.ERROR)]
    lines += ["", "Chequeos internos: %d revisados, %d con problemas" % (len(checks), len(bad_checks))]
    for k, v in bad_checks:
        e = cc.entry(k)
        lines.append("[%s] %s (%s): %s" % (v[0], e["label"] if e else k, k, v[1]))
    if not data.get("chequeos_corridos"):
        lines.append("(el recorrido de los chequeos no corrió)")
    alb = _as(data.get("album"), dict, None)
    if alb:
        def names(key):
            return ", ".join(str(c) for c in _as(alb.get(key), list, [])) or "ninguna"
        lines += ["", "Capturas del álbum: %s sacadas; cambiaron: %s; sin aprobada para comparar: %s; sin sacar: %s; "
                      "nuevas: %s" % (alb.get("sacadas", "?"), names("cambiadas"), names("sin_aprobada"),
                                      names("sin_sacar"), names("otras")),
                  "    (en %s)" % alb.get("carpeta", "?")]
    off = sorted(str(k) for k in _as(data.get("fallas"), dict, {}))
    lines += ["", "Quedó apagado (o con aviso): %s" % (", ".join(off) if off else "nada")]
    lines += ["", "Pruebas:"]
    for n, p in sorted(tests.items(), key=lambda kv: str(kv[0])):
        p = _as(p, dict, {})
        mark = "BIEN " if p.get("ok") else ("SIN PROBAR" if p.get("sin_probar") else "FALLA")
        if p.get("reintentada"):
            mark += " (2.a vez)"
        lines.append("  %s %-50s %s s %s" % (mark, n, p.get("segundos"),
                                           p.get("error") or ""))
    return "\n".join(lines)


def save_report(data):
    """Guarda el resultado en un archivo de texto (carpeta de datos de FreeCAD / FreeWorks). Devuelve la ruta."""
    try:
        folder = os.path.join(FreeCAD.getUserAppDataDir(), "FreeWorks")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "modo_prueba_%s_%s.txt" % (data.get("version", "x"), time.strftime("%Y%m%d_%H%M")))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(summary_text(data))
        return path
    except Exception:
        return ""


# --- Con la ventana ---------------------------------------------------------------------------------------------

_gui = {"run": None, "timer": None, "status": None, "dialog": None}


def running():
    r = _gui["run"]
    return r is not None and not r.done


def current():
    return _gui["run"]


def start_with_gui(ask=True, tests=None, tests_dir=None):
    """Empezar el modo de prueba con su barra de progreso y la ventana del resultado. ask: preguntar antes (tiempo
    y memoria). Devuelve la corrida o None."""
    import FreeCADGui

    from swui.compat import QtCore, QtWidgets

    mw = FreeCADGui.getMainWindow()
    if running():
        QtWidgets.QMessageBox.information(mw, "FreeWorks", "La prueba de FreeWorks ya está corriendo.")
        return None
    missing = missing_requirements()
    if missing:
        QtWidgets.QMessageBox.information(mw, "FreeWorks", "No se puede probar: falta %s." % ", ".join(missing))
        return None
    if ask:
        box = QtWidgets.QMessageBox(mw)
        box.setObjectName("SWUI_ModoPruebaPregunta")
        box.setWindowTitle("Probar FreeWorks con esta versión de FreeCAD")
        box.setIcon(QtWidgets.QMessageBox.Icon.Question)
        box.setText("Se prueban todas las funciones de FreeWorks en un FreeCAD aparte, que no se ve; usted puede "
                    "seguir trabajando. Tarda unos 20 minutos y usa cerca de 1 GB más de memoria.\n\nAl terminar, "
                    "una sola ventana dice qué funciona y qué no, y lo que no funciona queda apagado.")
        yes = box.addButton(cc.TEST_MODE_BUTTON, QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancelar", QtWidgets.QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not yes:
            return None
    run = Run(tests, tests_dir).start()
    _gui["run"] = run
    _show_status(run)
    timer = QtCore.QTimer()
    timer.setInterval(500)
    timer.timeout.connect(_poll)
    timer.start()
    _gui["timer"] = timer
    return run


def _show_status(run):
    import FreeCADGui

    from swui.compat import QtWidgets

    bar = FreeCADGui.getMainWindow().statusBar()
    # FreeWorks oculta la barra de estado (como SW): mientras prueba se muestra, y después vuelve como estaba
    _gui["bar_hidden"] = not bar.isVisible()
    bar.show()
    w = QtWidgets.QWidget()
    w.setObjectName("SWUI_ModoPruebaEstado")
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    label = QtWidgets.QLabel("Probando FreeWorks con esta versión de FreeCAD...")
    label.setObjectName("SWUI_ModoPruebaTexto")
    stop = QtWidgets.QPushButton("Cancelar")
    stop.setObjectName("SWUI_ModoPruebaCancelar")
    stop.clicked.connect(lambda: (run.cancel(), label.setText("Cancelando la prueba de FreeWorks...")))
    lay.addWidget(label)
    lay.addWidget(stop)
    bar.addPermanentWidget(w)
    _gui["status"] = (w, label)


def _poll():
    run = _gui["run"]
    if run is None:
        return
    status = _gui["status"]
    while True:
        try:
            ev = run.events.get_nowait()
        except queue.Empty:
            break
        if ev[0] == "empieza" and status and not run.cancelled:
            fam = next((f[1] for f in families() if ev[3] in f[3]), "chequeos")
            status[1].setText("Probando FreeWorks con esta versión: %d de %d (%s)" % (ev[1] + 1, ev[2], fam))
        elif ev[0] == "fin":
            _finish(ev[1])


def _finish(data):
    import FreeCADGui

    if _gui["timer"] is not None:
        _gui["timer"].stop()
        _gui["timer"] = None
    bar = FreeCADGui.getMainWindow().statusBar()
    if _gui["status"] is not None:
        try:
            bar.removeWidget(_gui["status"][0])
            _gui["status"][0].deleteLater()
        except Exception:
            pass
        _gui["status"] = None
    if data.get("cancelada"):
        bar.showMessage("Prueba de FreeWorks cancelada: no se apagó nada.", 8000)
        if _gui.pop("bar_hidden", False):
            from swui.compat import QtCore

            QtCore.QTimer.singleShot(8000, bar.hide)  # que se alcance a leer
        return
    if _gui.pop("bar_hidden", False):
        bar.hide()
    cc.store_test_results(data)  # una corrida que no pudo probar nada no se guarda (sin_resultado)
    path = save_report(data)
    FreeCAD.Console.PrintMessage("[FreeWorks] Modo de prueba terminado: %d funciones apagadas o con aviso. %s\n"
                                 % (len(data.get("fallas") or {}), path))
    show_result(data, path)


def show_result(data, path=""):
    """La ventana del resultado: cada función con funciona / no funciona / sin probar y qué queda en su lugar."""
    import FreeCADGui

    from swui.compat import QtCore, QtWidgets

    dlg = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    dlg.setObjectName("SWUI_ModoPruebaResultado")
    dlg.setWindowTitle("FreeWorks con FreeCAD %s: resultado de la prueba" % data.get("version", "?"))
    dlg.resize(760, 520)
    lay = QtWidgets.QVBoxLayout(dlg)
    bad = [f for f in data.get("funciones", []) if f["estado"] == cc.FAIL]
    if data.get("sin_resultado"):
        text = ("No se pudo probar FreeWorks con esta versión: no se apagó nada. El detalle está en el informe "
                "(Copiar informe).")
    elif not bad and not data.get("fallas"):
        untested = [f for f in data.get("funciones", []) if f.get("estado") == "sin probar"]
        text = ("Todo funciona con esta versión." if not untested else
                "Funciona todo lo que se probó; quedaron %d sin probar." % len(untested))
    else:
        text = ("No funciona bien: %d. Lo que se puede apagar quedó apagado (queda lo de FreeCAD); lo demás dice "
                "qué hacer." % len(data.get("fallas") or {}))
    minutes = round((data.get("segundos") or 0) / 60.0)
    alb = data.get("album") if isinstance(data.get("album"), dict) else None
    if alb and not data.get("sin_resultado"):
        try:
            from swui.fork import album

            text += "  " + album.frase(alb)
        except Exception:
            pass
    head = QtWidgets.QLabel(text + ("  Tardó %d min." % minutes if minutes else "  Tardó menos de 1 min."))
    head.setWordWrap(True)
    lay.addWidget(head)
    table = QtWidgets.QTreeWidget()
    table.setObjectName("SWUI_ModoPruebaTabla")
    table.setHeaderLabels(["Función", "Resultado", "En su lugar / qué pasó"])
    table.setRootIsDecorated(False)
    def add(label, result, why):
        item = QtWidgets.QTreeWidgetItem([label, result, why])
        for col, text in enumerate((label, result, why)):
            item.setToolTip(col, text)  # los textos largos se leen enteros al pasar el mouse
        table.addTopLevelItem(item)

    for f in sorted(data.get("funciones", []), key=lambda x: ({cc.FAIL: 0, "sin probar": 1}.get(x["estado"], 2))):
        e = cc.entry(f["clave"])
        off = f["clave"] in (data.get("fallas") or {}) and e is not None and not e.get("warn_only")
        st = {cc.OK: "funciona", cc.FAIL: "apagada" if off else "no funciona"}.get(f["estado"], f["estado"])
        why = f["en_su_lugar"] if f["estado"] == cc.FAIL else ""
        label = f["nombre"]
        if label == f["clave"] and e is not None:  # resultado armado sin la ventana: el nombre de acá
            label, why = e["label"], (e["fallback"] if f["estado"] == cc.FAIL else why)
        add(label, st, why)
    names = {f["clave"] for f in data.get("funciones", [])}
    for key, (st, reason, _detail) in sorted((data.get("chequeos") or {}).items()):
        if key in names or st not in (cc.FAIL, cc.ERROR):
            continue
        e = cc.entry(key)
        res = "no funciona" if st == cc.FAIL else "no se pudo chequear"
        if st == cc.FAIL and e is not None and not e.get("warn_only"):
            res = "apagada"
        add(e["label"] if e else key, res, (e["fallback"] if e else "") or reason)
    # la función a lo sumo 330 px (si no, el resultado queda fuera de la vista); el resultado siempre a la vista
    table.resizeColumnToContents(0)
    table.setColumnWidth(0, min(table.columnWidth(0), 330))
    table.setColumnWidth(1, 95)
    lay.addWidget(table)
    if path:
        where = QtWidgets.QLabel("El informe completo quedó en: %s" % path)
        where.setWordWrap(True)
        where.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(where)
    row = QtWidgets.QHBoxLayout()
    copy = QtWidgets.QPushButton("Copiar informe")
    again = QtWidgets.QPushButton("Prender todo de nuevo")
    again.setObjectName("SWUI_ModoPruebaPrender")
    close = QtWidgets.QPushButton("Cerrar")
    row.addWidget(copy)
    if alb and os.path.isdir(str(alb.get("carpeta") or "")):
        pics = QtWidgets.QPushButton("Ver capturas")
        pics.setObjectName("SWUI_ModoPruebaCapturas")
        pics.setToolTip("Abre una página con cada pantalla en SolidWorks 2018, la aprobada de FreeWorks y cómo se ve "
                        "con esta versión de FreeCAD.")

        def do_pictures():
            try:
                from swui.fork import album

                album.abrir(album.armar_pagina(version_dir=alb["carpeta"], version=str(data.get("version", ""))))
            except Exception:
                FreeCAD.Console.PrintError("[FreeWorks] Álbum de capturas:\n%s\n" % traceback.format_exc())

        pics.clicked.connect(do_pictures)
        row.addWidget(pics)
    row.addWidget(again)
    row.addStretch(1)
    row.addWidget(close)
    lay.addLayout(row)

    def do_copy():
        QtWidgets.QApplication.clipboard().setText(summary_text(data))
        copy.setText("Copiado")

    def do_again():
        cc.clear_test_results()
        again.setText("Prendido (vale hasta probar de nuevo)")
        again.setEnabled(False)

    copy.clicked.connect(do_copy)
    again.clicked.connect(do_again)
    close.clicked.connect(dlg.close)
    _gui["dialog"] = dlg
    dlg.show()
    return dlg
