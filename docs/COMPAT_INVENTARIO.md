# Fase 6: inventario de enganches de FreeWorks al interior de FreeCAD (5/12/2026, primera versión)

Paso 1 del plan de la fase 6 (ver `docs/ESTADO.md` > Decisiones). Un **enganche** es todo lo que FreeWorks usa de
FreeCAD fuera de lo público y estable: buscar ventanas internas por su clase o nombre, reemplazar funciones de
FreeCAD, leer módulos internos de otros bancos, contar con un comportamiento que FreeCAD no promete. Lo estable
(tipos de objeto como "PartDesign::Pad", propiedades, comandos públicos, `Gui.Control`) no es enganche.

## Cómo se armó
- Escáner de código (`D:/FreeCAD-26.3-mesa/sondas/escanear_enganches.py`, borrador de la futura prueba vigía;
  resultado en `.../sondas/out/enganches.json`): de 141 módulos (sin la IA), unos 100 tienen alguna señal. Muchas
  son ruido (atributos propios con "_", dibujos propios en la escena 3D): por eso el inventario se arma por
  **familias**, revisadas a mano, y no por señales sueltas.
- **Comandos nativos por nombre** (cinta, menús, clic derecho, atajos): FreeWorks nombra 250. Comparados con los
  registrados en 1.1.4 (940) y en 26.3 (963), sonda `p_comandos`: **ninguno desapareció en 26.3**. Los 8 que no
  existen en 1.1.4 están a propósito (Std_MassProperties para ceder, nombres de íconos, alternativas, prefijos).
- **Límite del escáner**: no ve los enganches de **comportamiento** (deshacer, el resultado de una función de
  croquis, el motor del ensamblaje). Esos se detectan solo haciendo la acción: van al diagnóstico completo.
- Validado contra 26.3: cada uno de los 12 errores reales cae en alguna familia (columna "26.3").

## Familias

| # | Familia | Qué usa de FreeCAD | Módulos principales | 26.3 | Chequeo | Si falla |
|---|---|---|---|---|---|---|
| 1 | Panel de Tareas por dentro | clases `Gui::TaskView::TaskView` / `TaskPanel`, su `QScrollArea` | sketch_relations, sketch_entities, confirm_corner, multibody, panel_sw, overlay_panels, layout, ia/paneles | **#152, #157** | primer uso (al abrir croquis/panel: ¿se encuentra el panel?) | panel dentro de Tareas por la vía pública o lo nativo; nunca suelto |
| 2 | Paneles nativos por clase y nombre de campos (textos SW) | `PartDesignGui::Task...`, `TechDrawGui::Task...`, nombres de widgets | feature_terms, native_terms, dress_up_panel, es_texts | **#154** | primer uso (¿están los campos que se renombran?) | texto nativo (en castellano de FreeCAD) |
| 3 | Árbol | `Gui::TreeWidget`, `Gui::TreePanel`, filas, dibujo encima | tree_overlay, tree_strip, tree_drag, flyout_tree, mates_tree, feature_tree, context_menus, config_tab, esc_deselect, instant_dims, sketch3d_panel | **#151** (menú), **#158** (Espacio) | arranque (¿hay TreeWidget y sus filas?) + primer clic derecho | árbol nativo |
| 4 | Menús contextuales nativos | anclas (`Std_Placement`), `aboutToShow`, insertar acciones | context_menus, menus_sw, mates_tree, tree_strip, config_*, sketch_entities, view_bar | **#151** | primer uso (¿apareció el ancla?) | menú nativo |
| 5 | Teclado y mouse en la vista y el árbol | filtros de eventos, atajos de comandos nativos, estilo de navegación `Gui::SolidWorksNavigationStyle` | rebuild_keys, view_keys, orbit_speed, esc_deselect, click_toggle, spin_select, fixed_drag_tip, instant_dims, plane_handles, page_drag | **#158** | diagnóstico (tecla simulada) + arranque (¿existe el estilo?) | atajos nativos |
| 6 | Escena 3D (pivy/coin) | nodos propios y, en algunos, la estructura de la escena de FreeCAD | plane_look, dress_up_panel, sketch3d_panel, section_view, measure_sw, mass_props, sketch_entities, sketch_model_edges, free_rotate, orbit_speed, plane_handles, instant_dims | — | diagnóstico (captura) | dibujo nativo |
| 7 | Ventana principal, cinta, docks | `MainWindow/DockWindows`, marco sin borde, `TechDrawGui::MDIViewPage`, `Gui::MDIView` | frameless, layout, ribbon, ribbon_fixed, menus_sw, overlay_panels, view_bar, brand, quick_access, undo_route | aspecto (renglones 11, 17) | arranque (¿quedó la cinta y el árbol a la izquierda?) + capturas | ventana nativa |
| 8 | Ensamblaje por dentro | `UtilsAssembly`, `JointObject` (**reemplaza `Joint.execute`**), `CommandCreateJoint`, `CommandInsertLink`, `AssemblyGui::ViewProviderAssembly`, `Assembly_ToggleGrounded` | mate_refs, mates_sw, assembly_drop, assembly_mates, free_rotate, asm_reference, component_patterns, naming, es_texts, fixed_drag_tip, instant_dims | **#156**, "Fijo" de más | arranque (¿existen las funciones usadas?) + diagnóstico (relaciones reales) | relaciones nativas |
| 9 | Deshacer, transacciones y edición en el lugar | orden de las transacciones, paneles por documento, `ShapeAppearance` | safe_ops, panel_guard, undo_route, edit_part, edit_context (+41 módulos que abren transacciones) | **#148 (grave)**, **#153** | diagnóstico (Cancelar y Ctrl+Z reales) | avisar y no ofrecer la edición en el lugar |
| 10 | Croquis: funciones y comportamiento | `addCopy`, aristas externas, relaciones automáticas, `FreeCADGui.activateWorkbench` y `Show.TempoVis.activateWorkbench` reemplazados (del original, mira de dónde viene la llamada con `sys._getframe`) | sketch_transform, sketch_entities, sketch_offset, sketch_model_edges, sketch_edit, context_sketch, driven_dims | **#149, #150** | diagnóstico (croquis de prueba) | herramienta nativa del croquis |
| 11 | Preferencias de FreeCAD que FreeWorks cambia | `Preferences/View`, `General`, `NaviCube`, `Sketcher`, `MainWindow/Toolbars`, `Addons`... | first_run, always_swui, look_sw, confirm_corner, orbit_speed, view_keys, view_background, i18n, sheet_properties | — | arranque (¿la clave sigue existiendo y la lee FreeCAD?) | no tocar la preferencia |
| 12 | Planos (TechDraw) por dentro | módulos `TechDraw`/`TechDrawGui`, `MDIViewPage`, paneles de TechDraw | drawing_export, proj_views, sheet_sketch, new_drawing, insert_image, surface_finish, text_note, weld_symbol, line_format, view_scale, zoom_lines | — (renglón 41) | diagnóstico (hoja de prueba, PDF/DXF) | herramienta nativa de TechDraw |
| 13 | Otros bancos y addons | SheetMetal (`SheetMetalCmd`), `Materials`, `Import`/`ImportGui`, `PartDesign.WizardShaft`, `Measure` | sheet_metal, sheet_panels, material, step_copy, menus_sw, mass_props, measure_sw | — | arranque (¿carga y tiene lo usado? versión de SheetMetal) | apagar la pestaña o el botón, con aviso |
| 14 | Decisiones por versión | `FreeCAD.Version()` | compat, folder_check, sketch_model_edges, tree_overlay, mass_props (`has_native`) | **#150, #161** (ceder sin comparar) | registro "ceder desde la versión X" | — |

## Prioridad para el paso 3 (un chequeo por enganche)
1. Las que ya se rompieron en 26.3 (familias 1, 2, 3, 4, 5, 8, 9, 10): hay examen real.
2. Las que reemplazan código de FreeCAD (`Joint.execute` en mate_refs, `activateWorkbench` en sketch_edit, que viene del original):
   las más frágiles aunque hoy anden.
3. El resto, empezando por lo que usa el usuario todos los días (chapa, croquis, árbol).

## Paso 2 (5/12): módulo único, marco del chequeo y prueba vigía
- **Módulo único** `swui/fork/fc_internals.py`: panel de Tareas (`task_view`, `task_panel`), botones del panel
  (`panel_button_roles`, `edit_control_roles`), árbol (`tree_widgets`), árbol/vista de un widget (`widget_kind`) y
  ancla del clic derecho (`CONTEXT_ANCHOR`, `context_anchor`). Ya lo usan sketch_relations (desde afuera),
  sketch_entities, confirm_corner, context_menus, feature_tree, mates_sw y config_asm. Lo que falta de las familias
  1, 3, 4 y 5 (multibody, panel_sw, overlay_panels, tree_overlay, tree_strip, esc_deselect...) sigue en la deuda.
- **Marco** `swui/fork/compat_check.py` (`register`, `use`, `enabled`, informe en FreeWorks > Compatibilidad con
  FreeCAD...). Chequeos registrados: `arbol` y `panel_tareas_vista` (arranque), `panel_tareas` (#157),
  `esquina_croquis` (#152) y `ancla_menu` (#151) (primer uso).
- **Prueba vigía** `prueba_vigia_enganches` (+ `vigia_comun.py`, lista en `tools/fork/pruebas/datos/
  vigia_enganches.json`): cuenta clases de la INTERFAZ de FreeCAD (`Gui::`, `...Gui::`, `QSint::`; los tipos de
  objeto no), módulos internos de otros bancos, reemplazos de funciones de FreeCAD o de módulos internos y
  preferencias de FreeCAD. Al 5/12: 58 módulos con señales; deuda de 58 módulos / 130 señales (tras la revisión, la vigía ve también `__import__`, `setattr`, alias y nombres sueltos) (el paso 3 la baja).
- **Comandos nativos** `prueba_comandos_nativos` (lista de 1.1.4 en `datos/comandos_1.1.4.txt`) y, con ventana,
  contra el FreeCAD que corre (`prueba_ventana_compat_1_1_4`).
- Límite que sigue: el escáner no ve nombres armados con variables ni búsquedas por `objectName` de docks de
  FreeCAD ("Report view", "Tree view"); tampoco el `cls.activateWorkbench` de sketch_edit (lo marca por importar
  `Show`).
