# Mapa de pruebas (cobertura)

Generado por `tools/fork/pruebas/correr.py --cobertura` el 03/12/2026 02:10. Qué parte del código de FreeWorks (`swui/`: lo del original y `fork/`, lo propio) ejecutó la batería. Es un **mapa** para elegir qué probar, no una meta: que una línea se ejecute no quiere decir que esté bien probada (`docs/PLAN_CALIDAD.md`, paso 6).

Total: 25953 de 47898 líneas (54 %). Módulos sin ninguna línea probada: 15 de 155.

<!-- a mano: desde acá -->
## Qué no tocan las pruebas (en castellano, 03/12/2026)

Escrito a mano con los números de la corrida del 03/12 (174 pruebas, 54 % de las líneas). Se conserva
al regenerar la tabla de abajo: ponerlo al día si los números cambian mucho. "Recorrido" quiere decir
que alguna prueba pasó por ese código, no que esté bien probado.

**Por herramienta, de menos probada a más:**

| Herramienta | Cuánto recorren las pruebas | Riesgo del hueco |
|---|---|---|
| Planos (TechDraw: crear plano, vistas proyectadas, escala, rótulos de vistas, texto, formato de línea, símbolo de soldadura, acabado superficial, imagen, juntar PDF, exportar PDF/DXF) | casi nada (~4 % de ~3500 renglones) | **Alto** en crear el plano y exportar PDF/DXF (se usan para entregar). Bajo en símbolo de soldadura, acabado e imagen (no los usás). Es un área sin reglas de calidad todavía: antes de probarla, acordarlo. |
| Chequear carpeta (abrir todas las piezas de una carpeta, para el cambio de versión de FreeCAD) | nada (1 %) | Medio: se usa poco, pero justo el día que se cambia de versión, cuando más importa. Va con la fase 6. |
| "¿Qué es incorrecto?" del árbol (lista de operaciones con error) | nada (0 %) | Medio: aparece cuando una pieza se rompe. |
| Herramientas de la IA (mirar, cambiar cotas, chapa y paneles desde Claude) | poco (0 a 37 % según la parte) | Bajo para tus piezas a mano (solo se usan desde Claude), alto si se empieza a usar la IA en serio. |
| Configuraciones en chapa (espesor por configuración, DXF de todas) | un tercio (32 %) | **Alto**: chapa y DXF son lo que más usás. |
| Mover cara (Equidistanciar, Trasladar, Girar) | un tercio (37 % de ~1700 renglones, la herramienta propia más grande) | **Alto**: cambia la geometría; un error deja una pieza mal sin que se note. |
| Medir (barra espaciadora) | un tercio (37 %) | Medio-alto: se usa todo el tiempo; un número mal no avisa. |
| Reparar referencias | un tercio (36 %) | Medio: aparece cuando una pieza se rompe. |
| Croquis 3D | un cuarto a un tercio (24 a 37 %) | Medio. |
| Teclas (N, F, Ctrl+B, Ctrl+Q), menús como SW, agarraderas de planos | un cuarto a un tercio (25 a 35 %) | Bajo: si fallan se ve enseguida y no rompen piezas. |
| Girar componente libre y Ensamblaje nuevo (del original) | poco (2 a 21 %) | Bajo-medio. |
| Pestañas de la cinta y arranque de FreeWorks | figuran en 0-1 % | Muy bajo: FreeCAD carga FreeWorks al abrirse, antes de que la prueba empiece a medir, así que el mapa no lo cuenta; pero sin eso no andaría ninguna prueba con ventana. |

Lo más probado (cerca de 70 % o más): chapa (paneles y desarrollo), soldadas, croquis (entidades,
equidistancia, transformar), redondeo/chaflán, taladro, ecuaciones, material, propiedades físicas,
árbol de operaciones, menú contextual, Eliminar/Conservar sólido y configuraciones de pieza.

**Los 5 que conviene cubrir primero** (propuesta, sin pruebas escritas todavía):

1. **Configuraciones en chapa:** DXF de todas las configuraciones con espesores distintos, y cambiar
   de configuración y volver.
2. **Mover cara:** las partes que ninguna prueba recorre (más de la mitad), sobre todo Girar y los
   casos en que tiene que volver a encontrar la cara.
3. **Medir:** distancia, ángulo y radio contra valores conocidos, en pieza y ensamblaje.
4. **Reparar referencias y "¿Qué es incorrecto?":** una pieza rota a propósito, ver que los dos la
   muestran y la arreglan.
5. **Planos: crear el plano y exportar PDF/DXF** (área sin reglas de calidad: acordarlo antes).
<!-- a mano: hasta acá -->

| Módulo | Líneas | Probadas | % |
|---|---:|---:|---:|
| `fork/ia/herramientas/paneles.py` | 407 | 0 | 0 |
| `fork/ia/herramientas/pieza_ver.py` | 248 | 0 | 0 |
| `fork/ia/herramientas/pieza_cambiar.py` | 213 | 0 | 0 |
| `page_drag.py` | 183 | 0 | 0 |
| `fork/tree_dialogs.py` | 125 | 0 | 0 |
| `pdf_merge.py` | 106 | 0 | 0 |
| `fork/ia/herramientas/chapa.py` | 64 | 0 | 0 |
| `fork/evaluate_tab.py` | 55 | 0 | 0 |
| `commands/__init__.py` | 36 | 0 | 0 |
| `fork/ia/herramientas/pedido.py` | 31 | 0 | 0 |
| `fork/ia/herramientas/python.py` | 14 | 0 | 0 |
| `fork/sketch3d_tab.py` | 9 | 0 | 0 |
| `ribbon_layout.py` | 9 | 0 | 0 |
| `fork/sheet_tab.py` | 8 | 0 | 0 |
| `fork/weld_tab.py` | 8 | 0 | 0 |
| `fork/folder_check.py` | 122 | 1 | 1 |
| `qt_messages.py` | 94 | 1 | 1 |
| `fork/__init__.py` | 296 | 4 | 1 |
| `surface_finish.py` | 235 | 4 | 2 |
| `fork/ia/puertas/menu.py` | 101 | 2 | 2 |
| `commands/new_assembly.py` | 48 | 1 | 2 |
| `commands/diagnostics.py` | 43 | 1 | 2 |
| `insert_image.py` | 257 | 6 | 2 |
| `weld_symbol.py` | 486 | 13 | 3 |
| `sheet_sketch.py` | 270 | 8 | 3 |
| `sheet_properties.py` | 315 | 11 | 3 |
| `commands/new_drawing.py` | 187 | 7 | 4 |
| `drawing_export.py` | 170 | 7 | 4 |
| `text_note.py` | 231 | 14 | 6 |
| `view_labels.py` | 221 | 16 | 7 |
| `line_format.py` | 102 | 8 | 8 |
| `fork/ia/herramientas/__init__.py` | 12 | 1 | 8 |
| `view_scale.py` | 129 | 11 | 9 |
| `proj_views.py` | 268 | 23 | 9 |
| `zoom_lines.py` | 216 | 19 | 9 |
| `sketch_edit.py` | 60 | 11 | 18 |
| `ribbon.py` | 678 | 129 | 19 |
| `commands/free_rotate.py` | 308 | 64 | 21 |
| `fork/sketch3d.py` | 454 | 107 | 24 |
| `fork/view_keys.py` | 264 | 66 | 25 |
| `fork/brand.py` | 52 | 13 | 25 |
| `fork/ia/nucleo/puente.py` | 55 | 15 | 27 |
| `compat.py` | 57 | 16 | 28 |
| `fork/ia/herramientas/pieza_operar.py` | 355 | 102 | 29 |
| `fork/spin_select.py` | 38 | 11 | 29 |
| `paths.py` | 13 | 4 | 31 |
| `fork/menus_sw.py` | 489 | 156 | 32 |
| `fork/config_sheet.py` | 291 | 93 | 32 |
| `fork/rebuild_keys.py` | 134 | 44 | 33 |
| `fork/ia/herramientas/comun.py` | 166 | 55 | 33 |
| `fork/ia/__init__.py` | 6 | 2 | 33 |
| `layout.py` | 174 | 61 | 35 |
| `fork/plane_handles.py` | 218 | 77 | 35 |
| `fork/repair_refs.py` | 194 | 70 | 36 |
| `fork/ia/herramientas/ensamblaje.py` | 233 | 86 | 37 |
| `fork/measure_sw.py` | 532 | 197 | 37 |
| `fork/sketch3d_panel.py` | 985 | 365 | 37 |
| `fork/ia/nucleo/respaldo.py` | 62 | 23 | 37 |
| `feature_terms.py` | 121 | 45 | 37 |
| `fork/move_face.py` | 1693 | 630 | 37 |
| `commands/midpoint_line.py` | 128 | 49 | 38 |
| `fork/cross_body.py` | 411 | 163 | 40 |
| `assembly_drop.py` | 284 | 113 | 40 |
| `fork/config_tab.py` | 530 | 213 | 40 |
| `fork/asm_reference.py` | 203 | 86 | 42 |
| `fork/look_sw.py` | 66 | 28 | 42 |
| `fork/esc_deselect.py` | 115 | 49 | 43 |
| `commands/centerline.py` | 100 | 44 | 44 |
| `fork/ia/nucleo/config.py` | 34 | 15 | 44 |
| `theme.py` | 34 | 15 | 44 |
| `fork/ribbon_fixed.py` | 47 | 21 | 45 |
| `fork/mates_tree.py` | 539 | 244 | 45 |
| `fork/undo_route.py` | 120 | 55 | 46 |
| `fork/move_bodies.py` | 665 | 310 | 47 |
| `fork/auto_body.py` | 89 | 42 | 47 |
| `view_background.py` | 65 | 31 | 48 |
| `fork/ia/nucleo/ejecutar.py` | 175 | 85 | 49 |
| `fork/es_texts.py` | 110 | 54 | 49 |
| `fork/multibody.py` | 807 | 401 | 50 |
| `fork/step_copy.py` | 123 | 62 | 50 |
| `fork/tree_strip.py` | 209 | 106 | 51 |
| `overlay_panels.py` | 86 | 44 | 51 |
| `fork/preselect_status.py` | 99 | 51 | 52 |
| `naming.py` | 294 | 152 | 52 |
| `fork/config_asm.py` | 927 | 493 | 53 |
| `fork/component_patterns.py` | 849 | 452 | 53 |
| `fork/empty_sketch.py` | 92 | 49 | 53 |
| `context_sketch.py` | 189 | 101 | 53 |
| `fork/orbit_speed.py` | 305 | 163 | 53 |
| `fork/combine_panel.py` | 244 | 131 | 54 |
| `sketch_relations.py` | 413 | 225 | 54 |
| `fork/origin_planes.py` | 364 | 199 | 55 |
| `fork/ref_plane_panel.py` | 458 | 251 | 55 |
| `i18n.py` | 138 | 76 | 55 |
| `fork/native_terms.py` | 85 | 47 | 55 |
| `fork/panel_guard.py` | 143 | 80 | 56 |
| `pick_plane.py` | 305 | 171 | 56 |
| `fork/quick_access.py` | 71 | 40 | 56 |
| `fork/panel_sw.py` | 148 | 84 | 57 |
| `fork/fixed_drag_tip.py` | 107 | 61 | 57 |
| `fork/pattern_panel.py` | 576 | 332 | 58 |
| `fork/frameless.py` | 299 | 173 | 58 |
| `fork/ref_axis_point_panel.py` | 276 | 160 | 58 |
| `from_sketch.py` | 43 | 25 | 58 |
| `fork/mates_sw.py` | 1555 | 929 | 60 |
| `fork/click_toggle.py` | 90 | 54 | 60 |
| `fork/instant_dims.py` | 670 | 403 | 60 |
| `assembly_mates.py` | 271 | 167 | 62 |
| `fork/tree_overlay.py` | 412 | 257 | 62 |
| `fork/ia/herramientas/ver.py` | 82 | 52 | 63 |
| `fork/view_bar.py` | 171 | 110 | 64 |
| `fork/asm_tab.py` | 51 | 33 | 65 |
| `fork/config_feature.py` | 200 | 133 | 66 |
| `fork/open_clean.py` | 170 | 115 | 68 |
| `fork/material.py` | 779 | 528 | 68 |
| `fork/assembly_features.py` | 1037 | 703 | 68 |
| `fork/always_swui.py` | 114 | 79 | 69 |
| `fork/weld_panels.py` | 777 | 541 | 70 |
| `fork/section_view.py` | 361 | 258 | 71 |
| `fork/delete_bodies.py` | 565 | 404 | 72 |
| `fork/sketch_model_edges.py` | 569 | 408 | 72 |
| `fork/plane_look.py` | 365 | 262 | 72 |
| `fork/feature_tree.py` | 931 | 669 | 72 |
| `fork/sheet_panels.py` | 1344 | 983 | 73 |
| `fork/sketch_entities.py` | 931 | 685 | 74 |
| `fork/flyout_tree.py` | 127 | 94 | 74 |
| `fork/equations.py` | 800 | 601 | 75 |
| `fork/dress_up_panel.py` | 1285 | 981 | 76 |
| `fork/edit_context.py` | 774 | 592 | 76 |
| `fork/tree_drag.py` | 198 | 153 | 77 |
| `fork/edit_part.py` | 958 | 745 | 78 |
| `fork/redo_links.py` | 45 | 35 | 78 |
| `fork/driven_dims.py` | 77 | 60 | 78 |
| `fork/hole_panel.py` | 635 | 497 | 78 |
| `fork/mass_props.py` | 364 | 285 | 78 |
| `fork/part_container.py` | 191 | 151 | 79 |
| `fork/pattern_limits.py` | 207 | 164 | 79 |
| `fork/confirm_corner.py` | 471 | 374 | 79 |
| `fork/context_tools.py` | 665 | 531 | 80 |
| `fork/mirror_bodies.py` | 86 | 69 | 80 |
| `fork/sheet_metal.py` | 686 | 552 | 80 |
| `fork/mate_refs.py` | 510 | 412 | 81 |
| `fork/weldments.py` | 1057 | 869 | 82 |
| `fork/safe_ops.py` | 173 | 143 | 83 |
| `fork/configurations.py` | 516 | 429 | 83 |
| `fork/sketch_transform.py` | 488 | 426 | 87 |
| `fork/ia/nucleo/deshacer.py` | 8 | 7 | 88 |
| `fork/first_run.py` | 103 | 92 | 89 |
| `fork/context_menus.py` | 771 | 693 | 90 |
| `fork/sketch_offset.py` | 380 | 347 | 91 |
| `fork/max_distance.py` | 302 | 285 | 94 |
| `fork/weld_profiles.py` | 256 | 243 | 95 |
| `version.py` | 2 | 2 | 100 |
| `__init__.py` | 1 | 1 | 100 |
| `fork/weld_cirsoc.py` | 1 | 1 | 100 |
