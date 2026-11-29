# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Entornos del fuzzing de secuencias ("el mono", `mono_comun.py`): la pieza de arranque, los paneles
que se pueden abrir y las acciones propias de cada parte de FreeWorks. Cada prueba
`prueba_ventana_mono*.py` corre uno; la corrida de noche, todos.
"""

import os

import FreeCAD

from azar_comun import bombear
from mono_comun import Entorno, correr, diferencias, solo_lo_de_antes

# un aviso de FreeCAD al recalcular una operación suprimida (Issue 44, descartada por el usuario el 12/11):
# no es falla de FreeWorks; se sigue aceptando, sin número de Issue abierta
ACEPTADO_44 = "aviso de FreeCAD aceptado (Issue 44 descartada 12/11)"


def _centro(shape):
    """Centro de masa de los sólidos (un Compound no tiene CenterOfMass en 1.1.4: Issue #67, era de
    la prueba); sin sólidos, el centro de la caja."""
    vol = sum(abs(s.Volume) for s in shape.Solids)
    if not shape.Solids or vol <= 0:
        return shape.BoundBox.Center
    c = FreeCAD.Vector()
    for s in shape.Solids:
        c = c + s.CenterOfMass * (abs(s.Volume) / vol)
    return c


class Pieza(Entorno):
    nombre = "pieza"
    vinculos = ("body", "hueco")
    acciones = ("medida_base",)
    # suprimir el Agujero con un Redondeo sobre su arista: el hijo suprimido igual se recalcula y
    # avisa que su arista ya no existe (Issue 44, descartada por el usuario el 12/11; como en
    # multicuerpo). Los redondeos que QUEDAN activos no tienen que avisar nada (#87)
    deuda = ((ACEPTADO_44, ("Failed to recompute suppressed feature", "Invalid edge link"), None),
             (ACEPTADO_44, "Failed to recompute suppressed feature", None))

    def medida_base(self):
        caja = self.doc.getObject("Caja")
        return (caja, "Length") if caja is not None else None

    def armar(self):
        from casos_pieza import armar_pieza
        self.body, self.hueco = armar_pieza(self.doc)

    def crear_casos(self):
        from casos_pieza import AnguloSalida, Chaflan, MatrizCircular, MatrizLineal, Redondeo, Simetria
        from casos_pieza2 import Eje, MoverCara, Plano, Punto
        return [c() for c in (Redondeo, Chaflan, AnguloSalida, MatrizLineal, MatrizCircular, Simetria,
                              Plano, Eje, Punto, MoverCara)]


def _diferido(fn):
    """Corre `fn` desde la ventana (si muestra un aviso en ventanita, la prueba no queda trabada)."""
    from PySide import QtCore
    hecho = {}
    QtCore.QTimer.singleShot(0, lambda: hecho.update(r=fn()))
    for _i in range(40):
        bombear(250)
        if "r" in hecho:
            break
    bombear(500)
    return hecho.get("r")


class Chapa(Entorno):
    nombre = "chapa"
    vinculos = ("body", "croquis")
    acciones = ("aplanar", "dxf")
    # "Invalid shape name ?Face" al desplegar era la Issue 43 (arreglada el 12/11): ya no se tolera
    deuda = ((ACEPTADO_44, "Failed to recompute suppressed feature", None),)

    def armar(self):
        from casos_grupo3 import BridaArista, BridaBase
        h = BridaArista()
        correr(h.preparar(self.doc))  # cuerpo, croquis y brida base por su panel
        self.body, self.croquis = h.body, h.croquis
        base = [o for o in self.body.Group if o.TypeId == "PartDesign::FeaturePython"]
        assert base, "no se armó la Brida base de arranque"
        bb = BridaBase()
        bb.croquis = self.croquis
        self.hechos.append((base[0].Name, bb))
        self._bb = bb

    def crear_casos(self):
        from casos_grupo3 import BridaArista, Dobladillo
        return [BridaArista(), Dobladillo(), BridaArista()]  # más bridas que dobladillos, como en el taller

    def atar(self):
        super().atar()
        self._bb.doc, self._bb.body, self._bb.croquis = self.doc, self.body, self.croquis

    def accion_aplanar(self, rng, que, f0):
        from swui.fork import sheet_metal as sm
        from swui.fork import sheet_panels
        flat = _diferido(sheet_panels.toggle_flat)
        assert flat is not None, "%s: no se pudo desplegar" % que
        assert flat.Visibility and not self.body.Visibility, "%s: desplegado, la chapa debería ocultarse" % que
        assert flat.Shape.isValid() and flat.Shape.Area > 0, "%s: el desarrollo no es válido" % que
        _diferido(sheet_panels.toggle_flat)
        assert self.body.Visibility and not sm.flat_of(self.body).Visibility, "%s: al plegar no volvió la chapa" % que
        d = diferencias(f0, solo_lo_de_antes(f0, self.foto()))
        assert not d, "%s: desplegar y plegar cambió la chapa: %s" % (que, d[:3])

    def accion_dxf(self, rng, que, f0):
        from _base import carpeta_temporal
        from swui.fork import sheet_metal as sm
        from swui.fork import sheet_panels
        if not self.doc.FileName:
            self.doc.saveAs(os.path.join(carpeta_temporal(), "mono_chapa.FCStd"))
            f0 = self.foto()
        nombre = sm.dxf_filename(sm.part_name(self.body), sm.thickness(self.body), sm.material_name(self.body))
        ruta = os.path.join(os.path.dirname(self.doc.FileName), nombre)
        if os.path.exists(ruta):
            os.remove(ruta)  # si no, pregunta si reemplazar (eso lo prueba otra cosa)
        from _base import con_avisos
        hecho = _diferido(lambda: con_avisos(sheet_panels.export_dxf)[0])  # cierra el "DXF guardado" (#133)
        assert hecho == ruta and os.path.exists(ruta), "%s: no salió el DXF %s (dio %r)" % (que, ruta, hecho)
        texto = open(ruta, encoding="utf-8", errors="replace").read()
        assert "ENTITIES" in texto and ("LINE" in texto or "LWPOLYLINE" in texto), \
            "%s: el DXF no tiene el contorno" % que
        d = diferencias(f0, solo_lo_de_antes(f0, self.foto()), visibilidad=False)
        assert not d, "%s: exportar el DXF cambió la chapa: %s" % (que, d[:3])


class Ensamblaje(Entorno):
    nombre = "ensamblaje"
    vinculos = ("asm", "comps")
    acciones = ("suprimir_componente", "cambiar_pieza")
    # el resolvedor de FreeCAD con Matriz + Taladro/Corte + Relaciones (también sin Ecuaciones)
    # #80 (la relación avisaba que perdió su cara antes de repararse) y #76 (el resolvedor con una
    # relación que contradice a otra) arreglados el 14/11
    deuda = ()
    deuda_pasos = ()

    def armar(self):
        from casos_ensamblaje import Relacion
        h = Relacion()
        correr(h.preparar(self.doc))  # piezas guardadas, conjunto guardado e insertadas
        self.asm, self.comps = h.asm, h.comps
        assert len(self.comps) == 2, "no se insertaron las dos piezas"

    def crear_casos(self):
        from casos_ensamblaje import MatrizComponentes, PlanoEnsamblaje, Relacion
        from casos_ensamblaje2 import CorteEnsamblaje, TaladroEnsamblaje
        return [Relacion(), Relacion(), MatrizComponentes(), PlanoEnsamblaje(), TaladroEnsamblaje(),
                CorteEnsamblaje()]

    def cuerpo(self):
        return None  # en el conjunto se suprimen componentes (acción propia)

    def otros_documentos(self):
        out = []
        for c in getattr(self, "comps", None) or []:
            try:
                d = c.LinkedObject.Document
            except Exception:
                continue
            if d is not self.doc and d not in out:
                out.append(d)
        return out

    def accion_suprimir_componente(self, rng, que, f0):
        import FreeCADGui
        from reglas_paneles import ctrl_z
        from swui.fork import config_asm
        bloque = self.comps[1]
        if config_asm.is_suppressed(bloque):
            return
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, bloque.Name)
        FreeCADGui.runCommand("SWUI_ComponentSuppress")
        bombear(800)
        FreeCADGui.Selection.clearSelection()
        assert config_asm.is_suppressed(bloque), "%s: el Bloque no quedó suprimido" % que
        ctrl_z(self.doc)
        self.doc.recompute()
        bombear(600)
        d = diferencias(f0, self.foto(), visibilidad=False)
        assert not d, "%s: Ctrl+Z después de suprimir el componente no volvió: %s" % (que, d[:3])
        assert not config_asm.is_suppressed(bloque), "%s: Ctrl+Z no volvió a mostrar el Bloque" % que

    def accion_cambiar_pieza(self, rng, que, f0):
        pieza = self.comps[1].LinkedObject.Document
        caja = pieza.getObject("Caja")
        antes = float(caja.Length.Value)
        caja.Length = round(rng.uniform(12.0, 35.0), 1)
        pieza.recompute()
        self.doc.recompute()
        bombear(800)
        malos = self.malos()
        assert not malos, "%s: con el Bloque de largo %s quedaron con error: %s" % (que, caja.Length, sorted(malos))
        caja.Length = antes
        pieza.recompute()
        self.doc.recompute()
        bombear(800)
        d = diferencias(f0, self.foto(), visibilidad=False)
        assert not d, "%s: al volver el largo del Bloque, el conjunto no quedó como estaba: %s" % (que, d[:3])


class Soldada(Entorno):
    nombre = "soldadas"
    vinculos = ("esqueleto", "cuerpos")
    acciones = ("esqueleto", "esqueleto")
    # #40 (el reabierto se cerraba solo: el STEP al cerrar) arreglado el 14/11
    deuda = ()
    deuda_pasos = ()

    def armar(self):
        from casos_soldadas import _anotar_paneles
        from comun import marco
        _anotar_paneles()
        self.esqueleto, self._cota, self.cuerpos = marco(self.doc, esquina="inglete")

    def crear_casos(self):
        from casos_soldadas import Cartela, Esquinas, Miembro, Tapa
        return [Miembro(), Esquinas(), Esquinas(), Cartela(), Tapa()]

    def cuerpo(self):
        return None  # cada caño es un Cuerpo: se prueba con el esqueleto y las esquinas

    def accion_esqueleto(self, rng, que, f0):
        """Cambiar el ancho y el alto del esqueleto (sus cotas, como el usuario): los caños lo siguen
        sin superponerse ni dejar huecos, la lista de cortes da el largo real y cada caño queda igual
        que en un marco armado de cero con las medidas nuevas; volver las cotas: como antes."""
        ancho, alto = round(rng.uniform(450.0, 800.0), 1), round(rng.uniform(300.0, 550.0), 1)
        que = "%s (esqueleto %s x %s)" % (que, ancho, alto)
        self._cotas(ancho, alto)
        try:
            self._chequear_marco(que, ancho, alto)
        finally:
            self._cotas(600.0, 400.0)  # siempre de vuelta, aunque falle (el paso siguiente arranca sano)
        d = diferencias(f0, self.foto(), visibilidad=False)
        assert not d, "%s: al volver las cotas del esqueleto, no quedó como estaba: %s" % (que, d[:3])

    def _chequear_marco(self, que, ancho, alto):
        from comun import marco
        from swui.fork import weldments as w
        cuerpos = [b for b in self.cuerpos if b is not None]
        malos = [b.Label for b in cuerpos if b.Shape.isNull() or not b.Shape.isValid()]
        assert not malos, "%s: caños con error al cambiar el esqueleto: %s" % (que, malos)
        # esquinas sin tratamiento ("Ninguno"): los caños se pisan, como en SW; no se exige nada ahí
        # y las esquinas donde se mete OTRO miembro (el mono agrega miembros sobre las mismas líneas
        # del esqueleto: el original se corta contra ese y el "hueco" entre originales lo llena él)
        import Part
        otros = [o for o in self.doc.Objects if w.is_member(o) and o not in cuerpos]

        def con_otro(c):
            # por la LÍNEA del esqueleto de cada miembro (su forma puede estar recortada en la esquina)
            punto = Part.Vertex(c["point"])
            for o in otros:
                try:
                    p0, p1, _u = w.axis(o)
                    if Part.LineSegment(p0, p1).toShape().distToShape(punto)[0] < 1.0:
                        return True
                except Exception:
                    return True  # sin eje legible: mejor no exigir nada en esa esquina
            return False
        esquinas = [c for c in w.find_corners(cuerpos) if not con_otro(c)]
        con_otros = {frozenset((c["a"].Name, c["b"].Name)) for c in w.find_corners(cuerpos) if con_otro(c)}
        estados = [w.corner_state(c) for c in esquinas]
        sueltas = {frozenset((c["a"].Name, c["b"].Name)) for c, e in zip(esquinas, estados) if e is None}
        for a in range(len(cuerpos)):
            for b in range(a + 1, len(cuerpos)):
                if frozenset((cuerpos[a].Name, cuerpos[b].Name)) in sueltas | con_otros:
                    continue
                comun = cuerpos[a].Shape.common(cuerpos[b].Shape).Volume
                assert comun < 0.01, "%s: los caños no siguen al esqueleto: %s y %s se superponen %.3f mm³" % (
                    que, cuerpos[a].Label, cuerpos[b].Label, comun)
        for c in esquinas:
            d = c["a"].Shape.distToShape(c["b"].Shape)[0]
            assert d < 1e-3, "%s: los caños no siguen al esqueleto: hueco de %.2f mm entre %s y %s (%s; %s, %d miembros más)" % (
                que, d, c["a"].Label, c["b"].Label, c["kind"], w.corner_state(c), len(otros))
        largos = {}
        for f in w.cut_list(self.doc):
            for etiqueta in f["members"]:
                largos[etiqueta] = f["length"]
        for b in cuerpos:
            _p0, _p1, u = w.axis(b)
            proy = [v.Point.dot(u) for v in b.Shape.Vertexes]
            real = max(proy) - min(proy)
            assert b.Label in largos and abs(largos[b.Label] - real) <= 0.1,                 "%s: la lista de cortes no da el largo de %s (%s, mide %.2f)" % (que, b.Label, largos.get(b.Label), real)
        # el control fuerte: igual que un marco armado de cero con el esqueleto nuevo
        activo = FreeCAD.ActiveDocument
        otro = FreeCAD.newDocument("MonoDeCero")
        try:
            # con los MISMOS tratamientos que tiene hoy cada esquina (el mono las cambia con el
            # panel de Esquinas: antes se comparaba siempre contra todo a inglete)
            _sk2, _c2, cuerpos2 = marco(otro, ancho=ancho, alto=alto, esquina="ninguno")
            nombres = {b.Name: i for i, b in enumerate(self.cuerpos[:4])}
            for c in esquinas:
                if c["a"].Name not in nombres or c["b"].Name not in nombres:
                    continue  # con un miembro agregado por el mono: no está en el marco de cero
                estado = w.corner_state(c)
                if estado is None:
                    continue
                trato, pasa = estado
                a2, b2 = cuerpos2[nombres[c["a"].Name]], cuerpos2[nombres[c["b"].Name]]
                c2 = [x for x in w.find_corners(cuerpos2) if {x["a"], x["b"]} == {a2, b2}]
                if c2:
                    pasa2 = None if pasa is None else cuerpos2[nombres[pasa.Name]]
                    w.apply_corner(c2[0], trato, pasa2)
            otro.recompute()
            tocados = {n for par in con_otros for n in par}
            for a, b in zip(self.cuerpos[:4], cuerpos2):
                if a.Name in tocados:
                    continue  # cortado contra un miembro agregado: no se compara con el marco de cero
                ca, cb = _centro(a.Shape), _centro(b.Shape)
                assert abs(a.Shape.Volume - b.Shape.Volume) < 0.5 and (ca - cb).Length < 0.01,                     "%s: los caños no siguen al esqueleto: %s no quedó como armado de cero (volumen %.1f vs %.1f)" % (
                        que, a.Label, a.Shape.Volume, b.Shape.Volume)
        finally:
            FreeCAD.closeDocument(otro.Name)
            if activo is not None:
                FreeCAD.setActiveDocument(activo.Name)

    def _cotas(self, ancho, alto):
        sk = self.esqueleto
        sk.setDatum(self._cota, FreeCAD.Units.Quantity("%s mm" % ancho))
        sk.setDatum(self._cota + 1, FreeCAD.Units.Quantity("%s mm" % alto))
        self.doc.recompute()
        bombear(600)


class Croquis(Entorno):
    nombre = "croquis"
    vinculos = ("body", "croquis")
    deuda = ()

    def armar(self):
        from casos_croquis import Simetria
        h = Simetria()
        h.preparar(self.doc)  # rectángulo de 30 x 20 y un eje constructivo
        self.body, self.croquis = self.doc.getObject("Cuerpo"), h.croquis

    def crear_casos(self):
        from casos_croquis import CASOS
        return [c() for c in CASOS]

    def cuerpo(self):
        return None  # el Cuerpo solo tiene el croquis


class Multicuerpo(Entorno):
    nombre = "multicuerpo"
    vinculos = ("body", "hueco", "otro_body")
    acciones = ("medida_base",)
    # suprimir Combinar con un Redondeo encima: el hijo suprimido igual se recalcula y avisa que su
    # arista ya no existe (Issue 44, descartada por el usuario el 12/11); "Invalid edge link" solo se
    # perdona si viene con ese aviso
    deuda = ((ACEPTADO_44, ("Failed to recompute suppressed feature", "Invalid edge link"), None),
             (ACEPTADO_44, "Failed to recompute suppressed feature", None))
    # editar Combinar le cambia el tipo (sumar / restar / común): el sólido es otro y la arista de
    # un Redondeo de encima puede dejar de existir; en SW también queda con error (no es falla, #65)
    deuda = deuda + (("esperado, como SW (no es falla)", "Invalid edge link", "Fillet", "editar Combinar"),)

    def medida_base(self):
        caja = self.doc.getObject("Caja")
        return (caja, "Length") if caja is not None else None

    def armar(self):
        from casos_pieza2 import Combinar
        h = Combinar()
        h.preparar(self.doc)  # la pieza con agujero y un segundo Cuerpo que la toca
        self.body, self.hueco, self.otro_body = h.body, h.hueco, h.otro_body

    def crear_casos(self):
        from casos_grupo3 import EliminarConservar, MoverCopiarSolidos
        from casos_pieza import Chaflan, Redondeo
        from casos_pieza2 import Combinar
        return [Combinar(), Combinar(), MoverCopiarSolidos(), EliminarConservar(), Redondeo(), Chaflan()]


class Configuraciones(Entorno):
    """Pieza con configuraciones: además de los paneles, agregar configuraciones con otro largo y
    pasar de una a otra en cualquier orden (cada una con SU largo)."""
    nombre = "configuraciones"
    vinculos = ("body", "hueco")
    acciones = ("config_nueva", "config_ir", "config_ir")
    # suprimir el Agujero con un Redondeo sobre su arista: el redondeo se suprime con él (como SW)
    # pero FreeCAD igual lo recalcula y avisa (Issue 44, descartada por el usuario el 12/11: no es falla)
    deuda = ((ACEPTADO_44, ("Failed to recompute suppressed feature", "Invalid edge link"), None, "suprimir"),
             (ACEPTADO_44, "Failed to recompute suppressed feature", None, "suprimir"),
             # lo mismo al pasar a una configuración donde un Chaflán y el Redondeo hecho sobre su arista están
             # suprimidos (operaciones nuevas: suprimidas en las otras, como SW): FreeCAD recalcula igual el
             # Redondeo suprimido y avisa; nada queda con error (malos lo sigue contando). Batería del 22/11.
             (ACEPTADO_44, ("Failed to recompute suppressed feature", "Invalid edge link"), None, "config_ir"))

    def armar(self):
        from casos_otros import anotar
        from casos_pieza import armar_pieza
        from swui.fork import config_tab
        from swui.fork import configurations as cf
        anotar(config_tab._AddPanel)
        self.body, self.hueco = armar_pieza(self.doc)
        cf.ensure(self.doc)
        self.largos = {cf.active(self.doc) or cf.names(self.doc)[0]: 40.0}
        # pasos "Modificar cota" de config_nueva: (configuración, largo antes, largo después). Ctrl+Z de ese
        # paso le devuelve a la configuración el largo de antes (como SW); la prueba lo esperaba igual con el
        # nuevo (falla de la prueba, batería del 22/11)
        self._cotas, self._cotas_rehacer = [], []

    def crear_casos(self):
        from casos_otros import AgregarConfiguracion
        from casos_pieza import Chaflan, Redondeo
        return [Redondeo(), Chaflan(), AgregarConfiguracion()]

    def _caja(self):
        return self.doc.getObject("Caja")

    def accion_config_nueva(self, rng, que, f0):
        from swui.fork import configurations as cf
        if len(self.largos) >= 4:
            return
        from swui.fork import safe_ops
        # como los botones (panel Agregar configuración y la cota configurada): cada paso con su Ctrl+Z.
        # Sin esto, un Ctrl+Z después deshacía el paso anterior y dejaba la cota atada a una columna que
        # ya no estaba (falla del 17/11: artefacto de la prueba, la interfaz siempre abre el paso)
        # un nombre libre: la semilla se repite (hypothesis) y "Ya hay una configuración MonoN" era error de la
        # prueba, no de FreeWorks (SW tampoco deja dos iguales; #128)
        usados = set(cf.names(self.doc))
        nombre = "Mono%d" % rng.randint(1, 9999)
        while nombre in usados:
            nombre += "b"
        try:
            with safe_ops.undo_step(self.doc, "Agregar configuración"):
                nombre = cf.add(self.doc, nombre)
        except ValueError as e:  # #75: con una operación en error
            raise AssertionError("%s: %s" % (que, e))
        # desde 40: más corta, la pared derecha (x = largo - 20) llega al Agujero (borde en x = 13) y
        # a los redondeos/chaflanes de hasta 4 que lo rodean; la pieza se rompe de verdad (también
        # sin configuraciones y en SW). Era la variante de #74 que quedaba (12/11, 300 casos sin
        # ventana: 0 rotos de 38 a 70; con el agujero lejos de la pared, 0 rotos de 25 a 70)
        largo = round(rng.uniform(40.0, 70.0), 1)
        antes = self._caja().Length.Value
        with safe_ops.undo_step(self.doc, "Modificar cota"):
            cf.configure(self.doc, ("prop", self._caja(), "Length"), largo, scope="this")
            self.doc.recompute()
        bombear(400)
        self.largos[nombre] = largo
        self._cotas.append((nombre, antes, largo))
        self._cotas_rehacer = []
        assert abs(self._caja().Length.Value - largo) < 1e-6, "%s: la configuración nueva no tomó su largo" % que

    def antes_de_deshacer(self):
        if self.doc.UndoNames[:1] == ["Modificar cota"] and self._cotas:
            nombre, antes, despues = self._cotas.pop()
            self.largos[nombre] = antes
            self._cotas_rehacer.append((nombre, antes, despues))

    def antes_de_rehacer(self):
        if self.doc.RedoNames[:1] == ["Modificar cota"] and self._cotas_rehacer:
            nombre, antes, despues = self._cotas_rehacer.pop()
            self.largos[nombre] = despues
            self._cotas.append((nombre, antes, despues))

    def accion_config_ir(self, rng, que, f0):
        from swui.fork import configurations as cf
        conocidas = [n for n in sorted(self.largos) if n in cf.names(self.doc)]
        if not conocidas:
            return
        nombre = rng.choice(conocidas)
        from swui.fork import safe_ops
        with safe_ops.undo_step(self.doc, "Mostrar configuración"):  # como la pestaña Configuraciones
            cf.activate(self.doc, nombre)
            self.doc.recompute()
        bombear(400)
        largo = self._caja().Length.Value
        assert abs(largo - self.largos[nombre]) < 1e-6, \
            "%s: en la configuración %s el largo es %s, debería ser %s" % (que, nombre, largo, self.largos[nombre])
        malos = self.malos()
        assert not malos, "%s: al pasar a %s quedaron con error: %s" % (que, nombre, sorted(malos))

    def reabierto(self):
        from swui.fork import configurations as cf
        self.largos = {n: v for n, v in self.largos.items() if n in cf.names(self.doc)}
        self._cotas, self._cotas_rehacer = [], []  # al abrir, sin pila de deshacer
