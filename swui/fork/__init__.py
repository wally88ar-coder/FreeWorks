# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Agregados propios de este fork (no van al original de Dominik).

Todo lo del fork vive en este paquete y se engancha desde un solo lugar
(install(), llamado en InitGui.Initialize), así los cambios del original
se pueden incorporar sin conflictos.
"""

import traceback

import FreeCAD


MENU = "LikeSolidWorks UI"


def install(workbench=None):
    """Enganchar los agregados del fork. Cada uno protegido por separado."""
    try:
        # primero: el registro de chequeos de compatibilidad (fase 6) que usan los demás al instalarse
        from swui.fork import compat_check

        compat_check.install()
        from swui.fork import compat_original  # los chequeos de lo que engancha el original

        compat_original.install()
        from swui.fork import compat_planos  # los planos (casi todo del original)

        compat_planos.install()
        from swui.fork import modo_prueba  # las funciones que prueba el modo de prueba (paso 4)

        modo_prueba.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Compatibilidad con FreeCAD:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import album  # el álbum de referencia (fase 6, paso 5): su comando del menú

        album.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Álbum de referencia:\n%s\n" % traceback.format_exc())
    try:
        # sin el aviso "Referencia" de FreeCAD: antes que panel_guard (corre después de que
        # este cancela el panel abierto) y antes de que se arme la cinta
        from swui.fork import cross_body

        cross_body.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Cuerpo de lo elegido:\n%s\n" % traceback.format_exc())
    try:
        # antes de que se arme la cinta: otro comando con un panel abierto lo cancela, como SW
        from swui.fork import panel_guard

        panel_guard.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Paneles abiertos:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import spin_select

        spin_select.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Campos numéricos:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import brand

        brand.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Nombre FreeWorks:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import look_sw

        look_sw.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Aspecto SW 2018:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import quick_access

        quick_access.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Acceso rápido:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import frameless  # ventana sin barra de título de Windows, como SW

        frameless.install()
        from swui.fork import ribbon_fixed  # cinta de alto fijo, sin la línea para estirarla

        ribbon_fixed.install()
        from swui.fork import view_bar  # barrita sobre la vista: Vista de sección y Estilo

        view_bar.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Ventana sin marco:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import panel_sw

        panel_sw.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Panel de tareas a la izquierda:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import orbit_speed

        orbit_speed.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [orbit_speed.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Velocidad de giro:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import fixed_drag_tip  # globito al arrastrar una pieza fija, como SW

        fixed_drag_tip.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Aviso de pieza fija:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import view_keys

        view_keys.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Teclas N y F:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import feature_tree, folder_check, rebuild_keys, repair_refs, step_copy, tree_overlay

        feature_tree.install()
        try:
            from swui.fork import context_tools  # herramientas del clic derecho como SW (15/11)

            context_tools.install()
            from swui.fork import edit_part  # editar la pieza dentro del ensamblaje (etapa D, 15/11)

            edit_part.install()
            from swui.fork import part_container  # pieza de varios Cuerpos = un componente (16/11)

            part_container.install()
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Clic derecho:\n%s\n" % traceback.format_exc())
        try:
            from swui.fork import undo_route  # Ctrl+Z editando una pieza sin la pregunta de FreeCAD (#113)

            undo_route.install()
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Deshacer editando una pieza:\n%s\n" % traceback.format_exc())
        try:
            from swui.fork import confirm_corner  # esquina de confirmación como SW (21/11)

            confirm_corner.install()
            if workbench is not None:
                workbench.appendMenu(MENU, [confirm_corner.COMMAND])
        except Exception:
            FreeCAD.Console.PrintError("[SWUI fork] Esquina de confirmación:\n%s\n" % traceback.format_exc())
        rebuild_keys.install()
        tree_overlay.install()
        step_copy.install()
        repair_refs.install()
        folder_check.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [rebuild_keys.REBUILD, rebuild_keys.FORCE_REBUILD,
                                        rebuild_keys.WHATS_WRONG, repair_refs.COMMAND, step_copy.COMMAND,
                                        folder_check.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Árbol de operaciones:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import instant_dims

        instant_dims.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Cotas con doble clic:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import dress_up_panel, hole_panel, pattern_panel

        dress_up_panel.install()
        pattern_panel.install()
        hole_panel.install()
        from swui.fork import ref_plane_panel

        ref_plane_panel.install()
        from swui.fork import ref_axis_point_panel

        ref_axis_point_panel.install()
        from swui.fork import native_terms

        native_terms.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Paneles de operación SW:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import es_texts

        es_texts.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Textos en castellano:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import auto_body

        auto_body.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Cuerpo activo automático:\n%s\n" % traceback.format_exc())
    try:
        # planos principales como SW (ojo de cada plano, elegido visible, Ver > Ocultar/Mostrar)
        from swui.fork import origin_planes

        origin_planes.install()
        from swui.fork import plane_look  # dibujo de los planos como SW (etapa B)

        plane_look.install()
        from swui.fork import plane_handles  # agarraderas para cambiar el tamaño, como SW

        plane_handles.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Planos principales:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import esc_deselect  # Esc deselecciona, como SW

        esc_deselect.install()
        from swui.fork import click_toggle  # clic sobre lo elegido lo suelta (no sube a Origen/Cuerpo)

        click_toggle.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Esc deselecciona:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import preselect_status

        preselect_status.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Barra de estado al pasar el mouse:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import sketch_model_edges

        sketch_model_edges.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Aristas del modelo en el croquis:\n%s\n" % traceback.format_exc())
    try:
        # Simetría de entidades... siempre activas, con panel SW (antes de que se arme la cinta)
        from swui.fork import sketch_entities

        sketch_entities.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Entidades del croquis:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import equations, evaluate_tab, mass_props, material, measure_sw, tree_strip

        material.install()
        mass_props.install()
        equations.install()
        measure_sw.install()
        evaluate_tab.install()
        tree_strip.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [measure_sw.COMMAND, mass_props.COMMAND, equations.COMMAND,
                                        material.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Evaluar (material, propiedades físicas, ecuaciones, "
                                   "medir):\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import combine_panel, multibody

        multibody.install()
        combine_panel.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [combine_panel.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Multicuerpo (fusionar resultado, alcance):\n%s\n"
                                   % traceback.format_exc())
    try:
        from swui.fork import move_face

        move_face.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [move_face.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Mover cara:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import delete_bodies, move_bodies

        move_bodies.install()
        delete_bodies.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [move_bodies.COMMAND, delete_bodies.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Mover/Copiar y Eliminar/Conservar sólidos:\n%s\n"
                                   % traceback.format_exc())
    try:
        from swui.fork import mates_sw

        mates_sw.install()
        from swui.fork import mate_refs

        mate_refs.install()
        from swui.fork import open_clean

        open_clean.install()  # sin "modificado" falso en el ensamblaje (#79)
        from swui.fork import asm_tab

        asm_tab.install()
        from swui.fork import mates_tree

        mates_tree.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [mates_sw.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Relaciones de posición:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import component_patterns

        component_patterns.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [component_patterns.LINEAR, component_patterns.CIRCULAR,
                                        component_patterns.MIRROR])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Matriz y simetría de componentes:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import assembly_features

        assembly_features.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [assembly_features.HOLE_CMD, assembly_features.CUT_CMD])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Operaciones de ensamblaje:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import asm_reference

        asm_reference.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [asm_reference.PLANE_CMD, asm_reference.AXIS_CMD, asm_reference.POINT_CMD])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Geometría de referencia del ensamblaje:\n%s\n"
                                   % traceback.format_exc())
    try:
        from swui.fork import sheet_panels

        sheet_panels.install()
        if workbench is not None:
            workbench.appendMenu(MENU, list(sheet_panels.COMMANDS))
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Chapa:\n%s\n" % traceback.format_exc())
    try:
        # piezas soldadas (07/11): después de Chapa, que pone su pestaña antes
        from swui.fork import weld_panels

        weld_panels.install()
        if workbench is not None:
            workbench.appendMenu(MENU, list(weld_panels.COMMANDS))
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Piezas soldadas:\n%s\n" % traceback.format_exc())
    try:
        # croquis 3D (07/11): botón al lado de Croquis, en la pestaña Croquis
        from swui.fork import sketch3d_panel

        sketch3d_panel.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [sketch3d_panel.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Croquis 3D:\n%s\n" % traceback.format_exc())
    try:
        # después de panel_sw, instant_dims, feature_tree y equations: los envuelve
        from swui.fork import config_asm, config_feature, config_sheet, config_tab

        config_tab.install()
        config_sheet.install()
        config_asm.install()
        config_feature.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Configuraciones:\n%s\n" % traceback.format_exc())
    try:
        # rodeo a FreeCAD 1.1.4: fórmulas que dejan de seguir a lo que leen tras deshacer/rehacer
        from swui.fork import redo_links

        redo_links.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Fórmulas tras deshacer:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import always_swui

        always_swui.install()
        if workbench is not None:
            workbench.appendMenu(MENU, [always_swui.COMMAND])
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Usar siempre LikeSolidWorks UI:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import empty_sketch

        empty_sketch.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Croquis vacío:\n%s\n" % traceback.format_exc())
    try:
        from swui.fork import driven_dims  # cota que sobra -> conducida, como SW (#93)

        driven_dims.install()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Cota conducida:\n%s\n" % traceback.format_exc())
    try:
        # IA (único enganche: nada de FreeWorks importa swui.fork.ia; ver su __init__)
        from swui.fork import ia

        ia.install()
        if workbench is not None:
            workbench.appendMenu(MENU, list(ia.COMMANDS))
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] IA (puente):\n%s\n" % traceback.format_exc())
    try:
        # orden de pestañas como SW (Operaciones, Croquis, Evaluar...): después de Chapa y Soldadas
        from swui.fork import evaluate_tab

        evaluate_tab.install_order()
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Orden de las pestañas:\n%s\n" % traceback.format_exc())
    try:
        # al final: reparte en menús estilo SW lo que todos agregaron al menú del banco
        from swui.fork import menus_sw

        menus_sw.install(workbench)
    except Exception:
        FreeCAD.Console.PrintError("[SWUI fork] Menús estilo SW:\n%s\n" % traceback.format_exc())
