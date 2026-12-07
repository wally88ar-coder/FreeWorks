# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Capturas de referencia (plan de calidad, paso 9; álbum de referencia, fase 6, paso 5), con la ventana a
1366 x 705 (la pantalla del usuario): las pantallas de `swui/fork/album.py` (PANTALLAS): cada pestaña de la cinta,
el árbol de operaciones, los dos clics derechos como SW, el croquis (definido / sin definir y con dos líneas
elegidas), los paneles principales de pieza, chapa, ensamblaje y soldadas, la chapa desplegada y las ventanas de
Ecuaciones, Propiedades físicas y Medir.
En la batería: cada foto se compara con la aprobada por el usuario (`capturas/aprobadas/`); si cambia más de un
0,02 % de los píxeles comparados (sin la barra de estado ni el dibujo de la vista 3D, que se corre un píxel de una
corrida a otra), falla y deja la foto nueva y una imagen con las diferencias en `capturas/nuevas/`. Una foto sin
aprobada queda en `nuevas/` para que el usuario la mire y la apruebe (copiándola a `aprobadas/`); mientras falte
alguna, la prueba da CONOCIDO (no compara todo), salvo que haya otro problema (eso es FALLA). Tiene que haber una
foto por cada pantalla del álbum, ni más ni menos.
En el modo de prueba (FW_ALBUM_SALIDA = una carpeta): deja ahí todas las fotos y `album.json` con cuánto cambió
cada una respecto de la aprobada (o por qué no se pudo sacar); no falla por diferencias: el aspecto lo juzga una
persona en el álbum.
Lo que esto controla: que un cambio no desarme sin querer el aspecto SW (cinta cortada, textos en inglés, paneles
corridos). Lo que no: si el aspecto es parecido a SW (eso lo juzga el usuario, con el álbum)."""
TIPO = "completa"
TIEMPO_MAXIMO = 900

import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402

import FreeCAD  # noqa: E402

from _base import traza  # noqa: E402
from azar_comun import bombear, limpiar  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
APROBADAS = os.path.join(AQUI, "capturas", "aprobadas")
NUEVAS = os.path.join(AQUI, "capturas", "nuevas")
SALIDA = os.environ.get("FW_ALBUM_SALIDA", "")  # modo de prueba: guardar todo para el álbum, sin fallar
ANCHO, ALTO = 1366, 705  # la ventana de FreeCAD maximizada en la pantalla del usuario (1366 x 768)
# fracción de los píxeles comparados que puede cambiar: sin cambios da 0,00 % (dos corridas, 09/11); un texto de un
# panel cambiado da 0,11 % (Redondeo). El álbum marca "cambió" con una más ancha (album.UMBRAL, 0,1 %, elegida por el
# usuario el 7/12): la batería sigue estricta
TOLERANCIA = 0.0002
DIFERENTE = 40      # cuánto tiene que cambiar un píxel (0-255 por canal) para contar
V = FreeCAD.Vector


class _Estado:
    def __init__(self):
        self.problemas, self.pendientes, self.vistas = [], [], []
        self.album = {}

    def anotar(self, clave, fraccion=None, error="", nota=""):
        self.album[clave] = {"fraccion": fraccion, "error": error, "nota": nota}
        if SALIDA:  # después de cada foto: si FreeCAD se cae a mitad, queda lo sacado
            ruta = os.path.join(SALIDA, "album.json")
            with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(self.album, fh, ensure_ascii=False, indent=1)
            os.replace(ruta + ".tmp", ruta)  # entero o el de antes: un corte a mitad no lo deja roto

    def fallo(self, clave, texto):
        self.problemas.append("%s: %s" % (clave, texto))
        self.anotar(clave, None, texto[:500])


def _ventana():
    import FreeCADGui
    return FreeCADGui.getMainWindow()


def _tamano_fijo():
    """La ventana a 1366 x 705 aunque el user.cfg copiado diga otra cosa (si el usuario cambia el
    tamaño de su FreeCAD, las fotos no tienen que fallar por eso)."""
    mw = _ventana()
    if (mw.width(), mw.height()) != (ANCHO, ALTO):
        traza("  ventana de %dx%d: se lleva a %dx%d" % (mw.width(), mw.height(), ANCHO, ALTO))
        if mw.isMaximized() or mw.isFullScreen():
            mw.showNormal()
        mw.resize(ANCHO, ALTO)
        bombear(800)


def _zona_vista():
    """El rectángulo de la vista 3D (en coordenadas de la ventana), que NO se compara: el dibujo de
    la pieza se corre uno o dos píxeles de una corrida a otra (probado: 1-2,5 % de la ventana con la
    misma pieza). La prueba controla la interfaz (cinta, paneles, textos), no el dibujo 3D. Los
    paneles de Tareas están en el panel izquierdo, afuera de esta zona (comprobado en las fotos del
    09/11). Sin documento abierto no hay vista: None."""
    from PySide import QtCore, QtWidgets
    mw = _ventana()
    mdi = mw.findChild(QtWidgets.QMdiArea)
    if mdi is None:
        return None
    arriba = mdi.mapTo(mw, QtCore.QPoint(0, 0))
    # sin las pestañas de documentos de abajo (Inicio / Captura), que sí se comparan
    return QtCore.QRect(arriba.x(), arriba.y(), mdi.width(), max(0, mdi.height() - 30))


def diferencia(img, ref, excluir=None, sin_abajo=0):
    """(fracción de los píxeles comparados que cambiaron, imagen con los cambios en rojo). Mismo tamaño."""
    from PySide import QtGui
    img = img.convertToFormat(QtGui.QImage.Format.Format_RGB32)
    ref = ref.convertToFormat(QtGui.QImage.Format.Format_RGB32)
    alto = img.height() - sin_abajo
    distintos = comparados = 0
    marca = QtGui.QImage(img)
    for y in range(0, alto, 2):  # un píxel de cada cuatro alcanza y es 4 veces más rápido
        for x in range(0, img.width(), 2):
            if excluir is not None and excluir.contains(x, y):
                continue
            comparados += 1
            a, b = img.pixel(x, y), ref.pixel(x, y)
            if a != b and max(abs(((a >> s) & 255) - ((b >> s) & 255)) for s in (0, 8, 16)) > DIFERENTE:
                distintos += 1
                marca.setPixel(x, y, 0xFFFF0000)
    return distintos / float(max(1, comparados)), marca


def _registrar(est, nombre, img, excluir=None, sin_abajo=0):
    """Compara la foto con la aprobada; en el modo de prueba la guarda para el álbum. `excluir`: rectángulo que no
    se compara; `sin_abajo`: renglones de abajo que no se comparan (la barra de estado)."""
    from PySide import QtGui
    est.vistas.append(nombre)
    img = img.convertToFormat(QtGui.QImage.Format.Format_RGB32)
    ruta_ref = os.path.join(APROBADAS, nombre + ".png")
    if SALIDA:
        img.save(os.path.join(SALIDA, nombre + ".png"))
    else:
        os.makedirs(NUEVAS, exist_ok=True)
    if not os.path.exists(ruta_ref):
        if not SALIDA:
            img.save(os.path.join(NUEVAS, nombre + ".png"))
        est.pendientes.append(nombre)
        est.anotar(nombre, None)
        return
    ref = QtGui.QImage(ruta_ref)
    if ref.size() != img.size():
        if not SALIDA:
            img.save(os.path.join(NUEVAS, nombre + ".png"))
        est.problemas.append("%s: cambió el tamaño (%sx%s, aprobada %sx%s)" % (
            nombre, img.width(), img.height(), ref.width(), ref.height()))
        # otro tamaño: cambió todo (con la escala de Windows distinta de 100 % pasa en todas)
        est.anotar(nombre, 1.0, nota="otro tamaño (%dx%d; la aprobada, %dx%d): ¿escala de Windows distinta de 100 %%?"
                   % (img.width(), img.height(), ref.width(), ref.height()))
        return
    fraccion, marca = diferencia(img, ref, excluir, sin_abajo)
    traza("  %s: %.2f %% distinto" % (nombre, 100 * fraccion))
    est.anotar(nombre, round(fraccion, 6))
    if fraccion > TOLERANCIA:
        if not SALIDA:
            img.save(os.path.join(NUEVAS, nombre + ".png"))
            marca.save(os.path.join(NUEVAS, nombre + "_diferencias.png"))
        est.problemas.append("%s: cambió el %.2f %% de lo comparado (ver capturas/nuevas)" % (nombre, 100 * fraccion))


def _foto(est, nombre):
    """Foto de la ventana entera (sin comparar la vista 3D ni la barra de estado)."""
    bombear(800)
    _registrar(est, nombre, _ventana().grab().toImage(), excluir=_zona_vista(), sin_abajo=30)


def _foto_de(est, nombre, widget):
    """Foto de una ventana aparte (Ecuaciones, Propiedades físicas, Medir)."""
    bombear(800)
    _registrar(est, nombre, widget.grab().toImage())


def _vista_iso():
    import FreeCADGui
    FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    bombear(400)


def _pestanas():
    """Las pestañas de la cinta (la barra que tiene "Operaciones")."""
    from PySide import QtWidgets
    for barra in _ventana().findChildren(QtWidgets.QTabBar):
        textos = [barra.tabText(i) for i in range(barra.count())]
        if any("Operaciones" in t for t in textos):
            return barra, textos
    return None, []


# --- Cada pantalla ------------------------------------------------------------------------------------------------


def _con_panel(est, nombre, cls):
    """Arma la pieza del caso, abre su panel, saca la foto y cancela."""
    from mono_comun import correr
    caso = cls()
    limpiar()
    doc = FreeCAD.newDocument("Captura")
    doc.UndoMode = 1
    correr(caso.preparar(doc))
    caso.doc = getattr(caso, "doc", None) or doc
    caso.doc.recompute()
    _vista_iso()
    correr(caso.abrir(random.Random(1)))
    correr(caso.elegir(random.Random(1)))
    _foto(est, nombre)
    correr(caso.cancelar())
    try:
        caso.cerrar()
    except Exception:
        pass


def _paneles():
    """(clave, caso) de los paneles que salen de los casos de las reglas de paneles."""
    import casos_pieza
    import casos_pieza2
    from casos_ensamblaje import Relacion
    from casos_grupo3 import BridaArista, BridaBase, Taladro
    from casos_soldadas import Miembro
    # los 5 primeros: los de antes del álbum, en su orden de siempre
    return [("panel_redondeo", casos_pieza.Redondeo), ("panel_extruir", casos_pieza2.Extruir),
            ("panel_brida_base", BridaBase), ("panel_miembro", Miembro), ("panel_relacion", Relacion),
            ("panel_cortar", casos_pieza2.ExtruirCorte), ("panel_revolucion", casos_pieza2.Revolucion),
            ("panel_chaflan", casos_pieza.Chaflan), ("panel_matriz_lineal", casos_pieza.MatrizLineal),
            ("panel_matriz_circular", casos_pieza.MatrizCircular), ("panel_simetria", casos_pieza.Simetria),
            ("panel_taladro", Taladro), ("panel_plano", casos_pieza2.Plano),
            ("panel_mover_cara", casos_pieza2.MoverCara), ("panel_brida_arista", BridaArista)]


def _cinta(est):
    """Una foto con cada pestaña de la cinta al frente, con un documento vacío."""
    limpiar()
    FreeCAD.newDocument("Captura")
    barra, textos = _pestanas()
    assert barra is not None, "no encontré la cinta (barra de pestañas con Operaciones)"
    for i, texto in enumerate(textos):
        barra.setCurrentIndex(i)
        _foto(est, "cinta_%02d_%s" % (i, "".join(c for c in texto if c.isalnum())))


def _arbol(est):
    """Pieza como en SW: Extruir1, Cortar-Extruir1 (pasante) y Redondeo1, con el árbol a la vista."""
    import Part
    from menu_comun import pieza
    limpiar()
    doc, body, sk, pad = pieza()
    doc.Label = "Pieza1"
    sk.Label, pad.Label = "Croquis1", "Extruir1"
    sk2 = body.newObject("Sketcher::SketchObject", "Croquis2")
    sk2.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk2.MapMode = "FlatFace"
    sk2.AttachmentOffset = FreeCAD.Placement(V(0, 0, 20), FreeCAD.Rotation())
    sk2.addGeometry(Part.Circle(V(30, 20, 0), V(0, 0, 1), 5))
    sk2.Label = "Croquis2"
    corte = body.newObject("PartDesign::Pocket", "Corte")
    corte.Profile = sk2
    corte.Type = "ThroughAll"
    corte.Label = "Cortar-Extruir1"
    doc.recompute()
    vertical = ["Edge%d" % (i + 1) for i, e in enumerate(corte.Shape.Edges)
                if e.Curve.__class__.__name__ == "Line" and abs(e.Vertexes[0].Point.x - 60) < 1e-6
                and abs(e.Vertexes[0].Point.y - 40) < 1e-6 and abs(e.Vertexes[-1].Point.x - 60) < 1e-6
                and abs(e.Vertexes[-1].Point.y - 40) < 1e-6]
    assert vertical, "no encontré la arista vertical de la esquina para el redondeo"
    red = body.newObject("PartDesign::Fillet", "Redondeo")
    red.Base = (corte, vertical[:1])
    red.Radius = 5
    red.Label = "Redondeo1"
    doc.recompute()
    _vista_iso()
    _origen_cerrado(body)
    _foto(est, "arbol_operaciones")


def _origen_cerrado(body):
    """Como SW: nada elegido y el Origen cerrado en el árbol (abierto tapa las operaciones)."""
    import FreeCADGui
    from menu_comun import item
    FreeCADGui.Selection.clearSelection()
    bombear(400)
    origen = item(body.Origin.Label)
    if origen is not None:
        origen.setExpanded(False)
        bombear(200)


def _croquis(est):
    """Croquis abierto con un rectángulo a medio definir (negro y azul) y después dos líneas elegidas."""
    import FreeCADGui
    import Part
    import Sketcher
    limpiar()
    doc = FreeCAD.newDocument("Captura")
    body = doc.addObject("PartDesign::Body", "Body")
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
    sk = body.newObject("Sketcher::SketchObject", "Croquis")
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(60, 0, 0), V(60, 40, 0), V(0, 40, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    sk.addConstraint(Sketcher.Constraint("Horizontal", 0))
    sk.addConstraint(Sketcher.Constraint("Horizontal", 2))
    sk.addConstraint(Sketcher.Constraint("Vertical", 1))
    sk.addConstraint(Sketcher.Constraint("Vertical", 3))
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 60))
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(sk.Name)
    bombear(1500)
    try:
        FreeCADGui.SendMsgToActiveView("ViewFit")
        _foto(est, "croquis_colores")
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        FreeCADGui.Selection.addSelection(doc.Name, sk.Name, "Edge3")
        bombear(1200)
        _foto(est, "croquis_relaciones")
    finally:
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.ActiveDocument.resetEdit()
        bombear(600)


def _desarrollo(est):
    """Chapa con una brida de arista, desplegada (Aplanar)."""
    import FreeCADGui
    from casos_grupo3 import BridaArista, correr_cinta
    from mono_comun import correr
    from reglas_paneles import esperar_panel, tocar
    from swui.fork import sheet_panels
    limpiar()
    doc = FreeCAD.newDocument("Captura")
    caso = BridaArista()
    correr(caso.preparar(doc))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(caso.body.Tip, caso.aristas()[0])
    correr_cinta("SWUI_SMEdgeFlange")
    correr(esperar_panel())
    bombear(800)
    assert tocar(), "no encontré Aceptar de la Brida de arista"
    bombear(2500)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", caso.body)
    flat = sheet_panels.toggle_flat()
    bombear(1500)
    assert flat is not None and flat.Visibility, "no se desplegó la chapa"
    _vista_iso()
    _origen_cerrado(caso.body)
    _foto(est, "chapa_desarrollo")
    sheet_panels.toggle_flat()
    bombear(800)


def _evaluar(est):
    """Propiedades físicas y Medir sobre la pieza de los casos (prisma con agujero)."""
    import FreeCADGui
    from casos_pieza import armar_pieza, caras_planas
    from swui.fork import mass_props, measure_sw
    limpiar()
    doc = FreeCAD.newDocument("Captura")
    body, _hueco = armar_pieza(doc)
    # con material, como se usa (sin material la masa da 0): siempre el mismo acero, el primero por nombre
    from swui.fork import material
    acero = sorted((m for m in material.all_materials() if "Steel" in m["name"] or "Acero" in m["name"]),
                   key=lambda m: (m["name"] != "Steel-Generic", m["name"]))
    if acero:
        material.assign([body], acero[0])
        traza("  material: %s" % acero[0]["name"])
        doc.recompute()
    _vista_iso()
    dlg = mass_props.show_dialog(doc)
    assert dlg is not None, "no se abrió Propiedades físicas"
    bombear(1500)
    try:
        _foto_de(est, "propiedades_fisicas", dlg)
    finally:
        dlg.close()
        bombear(400)
    tip = body.Tip
    ventana = measure_sw.toggle()
    assert ventana is not None, "no se abrió Medir"
    try:
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(tip, caras_planas(tip, 1)[0])
        FreeCADGui.Selection.addSelection(tip, caras_planas(tip, -1)[0])
        bombear(1500)
        _foto_de(est, "medir", ventana)
    finally:
        FreeCADGui.Selection.clearSelection()
        if measure_sw._window is not None:
            measure_sw.toggle()
        bombear(400)


def _ecuaciones(est):
    from swui.fork import equations
    limpiar()
    doc = FreeCAD.newDocument("Captura")
    dlg = equations.show_dialog(doc)
    assert dlg is not None, "no se abrió Ecuaciones"
    bombear(800)
    try:
        _foto_de(est, "dialogo_ecuaciones", dlg)
    finally:
        dlg.reject()


def _menus(est):
    """El clic derecho como SW (15/11): operación en el árbol y cara en la vista."""
    import FreeCADGui
    from menu_comun import abrir_menu, derecho_arbol, derecho_vista, pieza
    limpiar()
    doc, body, _sk, pad = pieza()
    _vista_iso()
    bombear(200)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, body.Name, pad.Name + ".")
    for nombre, abrir in (("menu_operacion_arbol", derecho_arbol(pad.Label)), ("menu_cara_vista", None)):
        if abrir is None:
            FreeCADGui.Selection.clearSelection()
            abrir = derecho_vista(FreeCAD.Vector(30, 20, 20))
        visto = abrir_menu(abrir, foto=True)
        if visto.get("foto") is None:
            est.fallo(nombre, "no se abrió el menú")
        else:
            _registrar(est, nombre, visto["foto"])


def _operaciones_al_frente():
    """La pestaña Operaciones de la cinta al frente (como se trabaja). Sin esto, una pantalla heredaba la pestaña
    que dejó la anterior (Ensamblaje después de la Relación de posición) y la foto cambiaba según el orden."""
    barra, textos = _pestanas()
    if barra is not None:
        i = [i for i, t in enumerate(textos) if "Operaciones" in t]
        if i:
            barra.setCurrentIndex(i[0])
            bombear(200)


def _intentar(est, claves, fn, *args):
    """Corre una pantalla (o varias): si algo falla, lo anota en las que no se sacaron y sigue con las demás."""
    import traceback
    desde = len(est.vistas)
    try:
        _operaciones_al_frente()  # cada pantalla arranca igual: no hereda la pestaña de la anterior
        fn(est, *args)
    except Exception as exc:
        traza(traceback.format_exc(limit=6))
        for c in claves:
            if c not in est.vistas[desde:] and c not in est.album:
                est.fallo(c, "no se pudo sacar (%s: %s)" % (type(exc).__name__, exc))
    finally:
        try:
            limpiar()
        except Exception:
            pass


def prueba():
    from swui.fork import album
    est = _Estado()
    if SALIDA:
        os.makedirs(SALIDA, exist_ok=True)
    _tamano_fijo()
    _intentar(est, [c for c in album.CLAVES if c.startswith("cinta_")], _cinta)
    # primero las de antes del álbum, en su orden de siempre (el ancho del panel izquierdo depende de lo que se
    # abrió antes: así sus aprobadas siguen valiendo); después las nuevas del álbum (6/12)
    try:
        paneles = _paneles()
    except Exception as exc:  # p. ej. un caso que no se puede importar en otra versión: siguen las demás
        paneles = []
        for c in album.CLAVES:
            if c.startswith("panel_"):
                est.fallo(c, "no se pudo preparar (%s: %s)" % (type(exc).__name__, exc))
    for nombre, cls in paneles[:5]:
        _intentar(est, [nombre], _con_panel, nombre, cls)
    _intentar(est, ["dialogo_ecuaciones"], _ecuaciones)
    _intentar(est, ["menu_operacion_arbol", "menu_cara_vista"], _menus)
    _intentar(est, ["arbol_operaciones"], _arbol)
    _intentar(est, ["croquis_colores", "croquis_relaciones"], _croquis)
    for nombre, cls in paneles[5:]:
        _intentar(est, [nombre], _con_panel, nombre, cls)
    _intentar(est, ["chapa_desarrollo"], _desarrollo)
    _intentar(est, ["propiedades_fisicas", "medir"], _evaluar)
    # una foto por pantalla del álbum, ni más ni menos (una pestaña nueva de la cinta va también al álbum)
    sobran = [c for c in est.vistas if c not in album.CLAVES]
    faltan = [c for c in album.CLAVES if c not in est.vistas and c not in est.album]
    for c in faltan:
        est.fallo(c, "no se sacó")
    if sobran:
        est.problemas.append("fotos que no están en el álbum (agregarlas a album.PANTALLAS): %s" % ", ".join(sobran))
    traza("  %d fotos; %d problemas; %d sin aprobar" % (len(est.vistas), len(est.problemas), len(est.pendientes)))
    if SALIDA:
        assert est.vistas, "no se pudo sacar ninguna foto: %s" % "; ".join(est.problemas[:5])
        return
    # primero lo que es un problema de verdad (FALLA); después, lo pendiente de aprobar (CONOCIDO)
    assert not est.problemas, "\n".join(est.problemas)
    if est.pendientes:
        traza("  sin aprobada todavía (quedan en capturas/nuevas): %s" % ", ".join(est.pendientes))
    assert not est.pendientes, "falta que el usuario apruebe %d capturas (en capturas/nuevas)" % len(est.pendientes)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
