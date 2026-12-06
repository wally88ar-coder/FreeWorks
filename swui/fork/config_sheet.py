# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Configuraciones en chapa (etapa 2 de 5).

- Espesor y Profundidad de la Brida base aparecen como cotas con doble clic (instant_dims),
  así que se configuran como cualquier cota ("Esta configuración / Todas").
- Los paneles del fork (Brida base, redondeo...) con un valor atado a la tabla de diseño lo
  cambian solo en la configuración activa (antes lo salteaban, como a una ecuación).
- Al cambiar de configuración, el desarrollo (Chapa desplegada) vuelve a elegir su cara fija:
  SheetMetal la guarda por número ("Face15") y si la configuración suprime algo las caras se
  renumeran y el desarrollo queda en error (probado 01/11).
- Exportar DXF en una pieza con configuraciones pregunta "Esta configuración / Todas las
  configuraciones"; el nombre lleva la configuración: Pieza-Config_2mm_Material.dxf.
"""

import os
import traceback

import FreeCAD

from swui.compat import QtWidgets
from swui.fork import configurations as cf

SHEET_DIMS = (("Thickness", "Espesor"), ("Length", "Profundidad"))


def _sm():
    from swui.fork import sheet_metal as sm

    return sm


def _flats(doc):
    sm = _sm()
    return [f for f in (sm.flat_of(b) for b in sm.sheet_bodies(doc)) if f is not None]


def refresh_flats(doc):
    """Que cada desarrollo apunte a la cara fija que corresponde a la configuración activa."""
    sm = _sm()
    changed = False
    for body in sm.sheet_bodies(doc):
        flat = sm.flat_of(body)
        if flat is None:
            continue
        try:
            face = sm.fixed_face(body)
            link = sm.flat_link(flat, body, face) if face else None
            # apuntando a la pieza entera: todo el vínculo; a una operación (Editar croquis sobre el desarrollo):
            # como antes, solo si cambió la cara (con el contenedor el camino es "Cuerpo.Operación.Cara": se compara la
            # cara sola, revisión del 30/11)
            if link and (flat.baseObject != link if sm.points_to_body(flat, body)
                         else [str(s).split(".")[-1] for s in flat.baseObject[1]] != [face]):
                flat.baseObject = link  # con el contenedor "Pieza", a través de él (#139)
                changed = True
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Cara fija:\n%s\n" % traceback.format_exc())
    if changed or any("Touched" in f.State for f in _flats(doc)):
        with sm._active(doc):
            doc.recompute()
    _hide_flat_sketches(doc)
    return changed


def _hide_flat_sketches(doc):
    """SheetMetal vuelve a crear visibles los croquis del desarrollo en cada recálculo."""
    try:
        from swui.fork import sheet_panels as sp

        for flat in _flats(doc):
            sp._sketches_follow(flat)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Croquis del desarrollo:\n%s\n" % traceback.format_exc())


def _move_faces(doc):
    try:
        from swui.fork import move_face as mfc

        return list(mfc.marked(doc, every=True))
    except Exception:
        return []


def _activate_skipping_flats(doc, name, original):
    """
    Cambiar de configuración sin recalcular todavía los desarrollos ni los Mover cara: con la
    cara vieja ("Face6" que en la otra configuración no existe o es otra) FreeCAD mostraba el
    error "Chapa desplegada1: Invalid shape name ?Face6" o "Sub shape not found" antes de que el
    fork la corrigiera (visto con el mouse, 01/11). Primero el resto, después las caras (Mover
    cara por su forma, desarrollo por la cara fija), recién ahí ellos.
    """
    flats, moves = _flats(doc), _move_faces(doc)
    body = cf.owner(doc)
    if ((not flats and not moves) or body is None or name not in cf.names(doc)
            or getattr(body, "TypeId", "") == cf.ASSEMBLY):
        return original(doc, name)  # ensamblaje: lo maneja config_asm
    skip, skip_flats = set(), set()
    for f in flats + moves:
        skip.add(f)
        skip.update(f.InListRecursive)
    for f in flats:
        skip_flats.add(f)
        skip_flats.update(f.InListRecursive)
    cf.before_activate(doc, name)
    if getattr(body, cf.PROP) != name:
        setattr(body, cf.PROP, name)
    doc.recompute([o for o in doc.Objects if o not in skip])
    if moves:
        _relink_moves(doc)
        # lo que quedó sin recalcular (los Mover cara y lo de después); el desarrollo, más tarde
        doc.recompute([o for o in doc.Objects if o not in skip_flats])
    return None


def _relink_moves(doc):
    from swui.fork import move_face as mfc

    mfc._quiet[doc.Name] = True
    try:
        for _i in range(len(_move_faces(doc)) + 1):
            if not mfc.relink_doc(doc):
                break
            doc.recompute()
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Mover cara por configuración:\n%s\n" % traceback.format_exc())
    finally:
        mfc._quiet.pop(doc.Name, None)


def _hook_activate():
    if getattr(cf.activate, "_swui_sheet", False):
        return
    original = cf.activate

    def activate(doc, name, _original=original):
        _activate_skipping_flats(doc, name, _original)
        try:
            refresh_flats(doc)
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Desarrollo por configuración:\n%s\n" % traceback.format_exc())

    activate._swui_sheet = True
    cf.activate = activate


def _hook_part_name():
    sm = _sm()
    if getattr(sm.part_name, "_swui_conf", False):
        return
    original = sm.part_name

    def part_name(body, _original=original):
        name = _original(body)
        doc = body.Document
        if cf.owner(doc) is not None and cf.configured(doc):
            name += "-" + cf.active(doc)
        return name

    part_name._swui_conf = True
    sm.part_name = part_name


def _hook_panels():
    from swui.fork import dress_up_panel as dp

    if getattr(dp.SwPanel._set, "_swui_conf", False):
        return
    original = dp.SwPanel._set

    def _set(self, prop, value, _original=original):
        obj = self.obj
        try:
            alias = cf.bound_alias(obj, prop)
        except Exception:
            alias = None
        if not alias:
            return _original(self, prop, value)
        old = getattr(obj, prop)
        old = getattr(old, "Value", old)
        if isinstance(old, (int, float)) and abs(float(old) - float(value)) <= 1e-9:
            return
        cf.configure(obj.Document, ("prop", obj, prop), value, "this")

    _set._swui_conf = True
    dp.SwPanel._set = _set


def _is_base_bend(obj):
    proxy = getattr(obj, "Proxy", None)
    return proxy is not None and type(proxy).__name__ == "SMBaseBend"


def _hook_dims():
    from swui.fork import instant_dims as idm

    if getattr(idm.feature_dims, "_swui_sheet", False):
        return
    original = idm.feature_dims

    def feature_dims(obj, _original=original):
        out = _original(obj)
        if not _is_base_bend(obj):
            return out
        try:
            bb = obj.Shape.BoundBox
            locked = idm._expressions(obj)
            spots = (FreeCAD.Vector(bb.XMin, bb.YMin, bb.ZMax), FreeCAD.Vector(bb.XMax, bb.YMax, bb.ZMin))
            for (prop, _title), at in zip(SHEET_DIMS, spots):
                if obj.TypeId and prop in obj.PropertiesList:
                    if prop == "Length" and getattr(obj, "Length", None) is None:
                        continue
                    value = getattr(obj, prop).Value
                    text = ("e" if prop == "Thickness" else "") + idm.fmt(value)
                    out.append(idm.Dim(text, value, "length", ("prop", obj, prop), [], at, (),
                                       any(p.lstrip(".") == prop for p in locked)))
        except Exception:
            FreeCAD.Console.PrintLog("[SWUI fork] Cotas de chapa:\n%s\n" % traceback.format_exc())
        return out

    feature_dims._swui_sheet = True
    idm.feature_dims = feature_dims


# --- DXF de todas las configuraciones ------------------------------------------------


NOTCH_WARNINGS = []  # puntas de plegado sin muesca del último export_configs (las muestra quien exporta)


def export_configs(body, folder):
    """Un DXF por configuración en folder; deja activa la que estaba. Devuelve (hechos, fallados)."""
    sm = _sm()
    from swui.fork import sheet_panels as sp

    doc = body.Document
    was = cf.active(doc)
    done, failed = [], []
    del NOTCH_WARNINGS[:]
    new = sm.flat_of(body) is None
    try:
        for name in cf.names(doc):
            try:
                cf.activate(doc, name)
                with sm._active(doc):
                    sm.ensure_flat(body, sketches=True)
                    doc.recompute()
                fname = sm.dxf_filename(sm.part_name(body), sm.thickness(body), sm.material_name(body))
                sm.write_dxf(body, os.path.join(folder, fname))
                done.append(fname)
                NOTCH_WARNINGS.extend("%s: %s" % (fname, a) for a in sm.LAST_NOTCH_WARNINGS)
            except Exception as exc:
                FreeCAD.Console.PrintError("[SWUI fork] DXF de %s:\n%s\n" % (name, traceback.format_exc()))
                failed.append("%s (%s)" % (name, exc))
    finally:
        cf.activate(doc, was)
        added = sm.flat_of(body) if new else None
        if added is not None:
            try:
                sp._drop_flat(added)
                doc.recompute()
            except Exception:
                FreeCAD.Console.PrintLog("[SWUI fork] Borrar desarrollo:\n%s\n" % traceback.format_exc())
    return done, failed


def _ask_scope():
    from swui.fork import sheet_panels as sp

    box = QtWidgets.QMessageBox(sp._mw())
    box.setWindowTitle("Exportar DXF")
    box.setIcon(QtWidgets.QMessageBox.Icon.Question)
    box.setText("La pieza tiene configuraciones. ¿Qué DXF exportar?")
    this = box.addButton("Esta configuración", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    every = box.addButton("Todas las configuraciones", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Cancelar", QtWidgets.QMessageBox.ButtonRole.RejectRole)
    box.exec()
    clicked = box.clickedButton()
    return "this" if clicked is this else "all" if clicked is every else None


def _hook_export():
    from swui.fork import sheet_panels as sp

    if getattr(sp.export_dxf, "_swui_conf", False):
        return
    original = sp.export_dxf

    def export_dxf(_original=original):
        doc = FreeCAD.ActiveDocument
        if doc is None or sp._is_assembly(doc) or not cf.configured(doc):
            return _original()
        if not sp._ready_to_start():  # chapa apagada por el chequeo, sin SheetMetal o con un panel abierto
            return None
        scope = _ask_scope()
        if scope is None:
            return None
        if scope == "this":
            return _original()
        body = sp.target_body()
        if body is None:
            return None
        if doc.FileName:
            folder = os.path.dirname(doc.FileName)
        else:
            folder = QtWidgets.QFileDialog.getExistingDirectory(sp._mw(), "Carpeta para los DXF")
            if not folder:
                return None
        sm = _sm()
        was = cf.active(doc)
        names = []
        for name in cf.names(doc):  # nombres que van a salir, para preguntar antes de pisar
            names.append(sm.dxf_filename(sm.part_name(body).rsplit("-" + was, 1)[0] + "-" + name,
                                         sm.thickness(body), sm.material_name(body)))
        existing = [n for n in names if os.path.exists(os.path.join(folder, n))]
        if existing and not sp._ask_overwrite(existing):
            return None
        done, failed = export_configs(body, folder)
        text = "DXF guardados en %s (%s):\n%s" % (folder, sp.notch_note(), "\n".join(done) or "(ninguno)")
        if failed:
            text += "\n\nNo se pudieron exportar:\n" + "\n".join(failed)
        if NOTCH_WARNINGS:
            text += "\n\nPuntas de plegado sin muesca:\n" + "\n".join(NOTCH_WARNINGS)
        FreeCAD.Console.PrintMessage("[SWUI fork] %s\n" % text)
        sp._info(text)
        return done

    export_dxf._swui_conf = True
    sp.export_dxf = export_dxf
    # los comandos de la cinta guardaron la función vieja: que busquen la del módulo
    if not getattr(sp._Command.Activated, "_swui_conf", False):
        def Activated(self):
            fn = self.run
            current = getattr(sp, getattr(fn, "__name__", ""), None)
            if callable(current) and getattr(current, "_swui_conf", False):
                fn = current
            fn()

        Activated._swui_conf = True
        sp._Command.Activated = Activated


def _flat_lost(flat):
    """¿El desarrollo quedó con la cara fija perdida ("?Face6") o inválido?"""
    try:
        subs = list(flat.baseObject[1]) if flat.baseObject else []
    except Exception:
        subs = []
    return "Invalid" in flat.State or any(str(x).startswith("?") or ".?" in str(x) for x in subs)


class _DocObserver:
    """
    Después de cualquier cambio en la pieza (un corte de ensamblaje, una operación nueva...) las
    caras se renumeran y el desarrollo perdía su cara fija: FreeCAD avisaba "Chapa desplegada1:
    Invalid shape name ?Face6" y quedaba en error hasta exportar (visto con el mouse 01/11).
    Ahora se vuelve a elegir la cara fija y se recalcula solo.
    """

    def slotRecomputedDocument(self, doc):
        if _state.get("fixing"):
            return
        try:
            lost = [f for f in _flats(doc) if _flat_lost(f)]
        except Exception:
            return
        name = doc.Name
        if not lost:
            _state["tries"].pop(name, None)
            return
        tries = _state["tries"].get(name, 0)
        if tries >= 2:  # no hay cara fija que sirva: que quede el error de FreeCAD a la vista
            return
        _state["tries"][name] = tries + 1
        from swui.compat import QtCore

        QtCore.QTimer.singleShot(0, lambda: _fix_later(name))


def _fix_later(name):
    doc = FreeCAD.listDocuments().get(name)
    if doc is None:
        return
    _state["fixing"] = True
    try:
        if not refresh_flats(doc):
            for flat in [f for f in _flats(doc) if _flat_lost(f)]:
                flat.touch()  # misma cara pero quedó en error: probar de nuevo con la pieza al día
            doc.recompute()
            _hide_flat_sketches(doc)
    except Exception:
        FreeCAD.Console.PrintLog("[SWUI fork] Cara fija del desarrollo:\n%s\n" % traceback.format_exc())
    finally:
        _state["fixing"] = False


_state = {"fixing": False, "observer": None, "tries": {}}


def install():
    if _state["observer"] is None:
        _state["observer"] = _DocObserver()
        FreeCAD.addDocumentObserver(_state["observer"])
    _hook_activate()
    _hook_part_name()
    _hook_panels()
    _hook_dims()
    _hook_export()
