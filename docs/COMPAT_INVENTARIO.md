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
- Límite que sigue: el escáner no ve nombres armados con variables; tampoco el `cls.activateWorkbench` de
  sketch_edit (lo marca por importar `Show`). Los nombres sueltos de piezas internas ("TaskEditControl", "Report
  view", "ComboView"...) sí, desde la revisión (`nombre:`).

### Revisión del paso 2 (5/12, agente que no lo escribió; recibió el código, no las conclusiones)
Sobre 6809deb. Arreglos en b116d0e; cada uno con su prueba (`prueba_compat_marco`, `prueba_vigia_enganches`,
`prueba_ventana_compat_1_1_4`).

| # | Hallazgo | Qué se hizo |
|---|---|---|
| 1 | Los chequeos de arranque (`arbol`, `panel_tareas_vista`) no apagaban nada, y si el panel de Tareas no se encontraba el panel de relaciones podía salir suelto (flotando) | Esos dos solo avisan (`warn_only`, el texto dice "puede no andar bien", no "quedó apagado"); `panel_tareas` falla si falló `panel_tareas_vista`; `open_panel` nunca deja un panel suelto (caso 3d de la prueba con ventana) |
| 2 | Con la esquina apagada por el chequeo, Editar pieza quedaba sin salida | `corner_available()`: vuelve la barra "Editando pieza — Salir" |
| 3 | La esquina decidía con una sola mirada (un panel a medio armar podía apagarla) | Decide con dos miradas seguidas, entre 0,4 y 5 s; una línea al Informe por sesión cuando ya se avisó |
| 4 | La medida del arranque no incluía el aviso de versión, y armar el informe (entorno) era lento | La medida incluye el aviso; el informe se guarda después (QTimer 0) y sin el entorno |
| 5 | Con el ancla del menú en falla, el clic derecho quedaba a medias (se ordenaba igual) | Con `ancla_menu` en falla no se toca el menú (árbol, vista, componente plegado) |
| 6 | En una versión no probada salían dos ventanas al arrancar | Modo silencioso durante el arranque: UNA ventana, que nombra lo que falló |
| 7 | Algunas búsquedas podían lanzar excepción (botón ya borrado) | `try` en `_box_roles` y en las búsquedas de `fc_internals` |
| 8 | `task_panel` buscaba solo en el dock | Primero dentro del TaskView (incluido él mismo si es el área), después el dock |
| 9 | El panel de relaciones de posición del ensamblaje depende del mismo chequeo y el aviso no lo nombraba | El texto del chequeo `panel_tareas` lo nombra |
| 10 | El escáner no veía `__import__("X")`, `setattr` sobre atributos, alias armados después, `sys.modules[...]`, nombres sueltos | Agregado (trampa2 en la prueba vigía); encontró 20 señales más, anotadas en la deuda; las propiedades públicas (`doc.Label`) no son falsa alarma; una constante CHECK sin `register()` no cuenta |
| 11 | A las pruebas les faltaban casos | `doc.isTouched()` al final, caso 3d, la prueba del marco restaura `_state`, caso `warn_only` |
| 12 | Detalles de texto y comentarios | Corregidos |

Los tres chicos que habían quedado, arreglados después (5/12, commit siguiente a cece59d):
- **Señal repetida en un módulo ya anotado**: la vigía cuenta cuántas veces aparece cada señal
  (`senales_contadas`; la deuda guarda `{señal: veces}`, 130 señales / 137 usos); un uso más FALLA, uno menos pide
  bajar la cuenta (casos en `prueba_vigia_enganches`).
- **El ancla miraba solo el árbol**: ahora mira también el clic derecho de la vista 3D (en 1.1.4 siempre trae
  `Std_ViewFitAll`, medido con clic en vacío y sobre una cara); funciona cuando vio los dos lados con su ancla, falla
  con el primero que no la tenga (caso 3e de `prueba_ventana_compat_1_1_4`).
- **`View3DInventor` bajo `ancla_menu`**: `widget_kind` lo usa solo para saber si el clic derecho fue en la vista,
  que es justo lo que ahora cubre el chequeo del ancla de la vista: la clave es la correcta.

**ruff** (5/12): el enganche corre los errores seguros (E9, F63, F7, F82) sobre todo `swui` y `tools`: sin hallazgos.
Con las reglas de error de pyflakes (F, B023, RUF059) sobre los 16 archivos tocados en el paso 2 había 6 avisos:
uno nuevo (variable sin usar en `prueba_ventana_compat_1_1_4`, corregido) y 5 de antes del paso 2 (git blame: 27/10
a 17/11): un import sin usar en sketch_entities, variables sin usar en config_asm, edit_part y mates_sw, y una
función en un bucle en context_menus que se usa en la misma vuelta (no es error). Se dejan para cuando se toquen esos módulos (no se cambia código ya probado por
estilo).

## Paso 3 (6/12): un chequeo por enganche; deuda de la vigía de 130 usos a 0
Cada enganche de la deuda quedó con su chequeo registrado (vigía: `con_chequeo`) o, a propósito, sin chequeo con su
motivo escrito (vigía: `sin_chequeo`, sección nueva; la vigía falla si falta el motivo). Lo interno nuevo fue a
`fc_internals` (constantes y búsquedas por clase de: vista 3D, árbol, panel de Tareas, caja de medida, ventana de la
hoja, estilo de navegación; API usada de Ensamblaje, SheetMetal y TechDrawGui). Los archivos del original se
chequean desde `swui/fork/compat_original.py` y `compat_planos.py`.

| Chequeo | Cuándo | Qué mira | Si falla |
|---|---|---|---|
| `textos_paneles` (#154) | al editar Extruir, Revolución, Barrido, Hélice | el panel y TODOS los campos que se renombran (y la cantidad de opciones de las listas por posición) | textos de FreeCAD |
| `panel_tareas` (#157) | primer uso | ahora también lo usan multicuerpo (Fusionar resultado / Alcance) y la IA | paneles de FreeCAD |
| `vista3d` | con documento | clases de la ventana y del visor 3D | avisa: lo de la vista 3D puede no andar |
| `ensamblaje_interno` (#156) | arranque | UtilsAssembly, JointObject (tipos), Joint.execute con su forma, CommandCreateJoint, CommandInsertLink | se apagan Relación de posición SW, Fijar/Flotar, matrices, geometría de referencia: quedan las uniones de FreeCAD |
| `banco_al_editar` | arranque + primera edición | enganches del original a activateWorkbench; que el banco no cambie al editar | avisa |
| `chapa_sheetmetal` | arranque | clases y funciones del addon SheetMetal que se usan, SMUnfold.execute con su forma | la chapa de FreeWorks se apaga: quedan los comandos de SheetMetal |
| `caja_medida` | arranque | Gui::QuantitySpinBox | caja de texto simple |
| `hoja_plano` | con documento y al cambiar de ventana | clase de la ventana de la hoja + PDF de TechDrawGui | avisa (la cinta no pasa sola a Planos...) |
| `textos_planos` (#162) | **diagnóstico** (momento nuevo: solo en la prueba completa; arma un plano de prueba aparte) | 10 de los 12 paneles de TechDraw que traduce feature_terms | textos de FreeCAD |
| `comandos_nativos` | arranque | los comandos de FreeCAD de la cinta y de los menús (cubre los módulos que se cargan por nombre) | avisa cuáles faltan |
| `ventana_paneles` | arranque | árbol e informe por su nombre (layout del original) | quedan donde los pone FreeCAD |
| `navegacion_sw` | arranque | el estilo de navegación SolidWorks | se apaga el giro SW de FreeWorks |

**Sin chequeo a propósito** (motivo completo en `vigia_enganches.json`): las preferencias de FreeCAD que FreeWorks
lee o escribe (si una versión nueva las renombra, queda lo de fábrica, sin error); `ImportGui` en step_copy (ya
tiene repuesto: `Import.export`); `draftutils` en compat.py (solo informa); los paneles Nota (RichAnno) y Corte
complejo (no se abren desde un guion; misma familia que los 10 probados).

**Resultados.** En 1.1.4 todos dan "funciona" (`prueba_ventana_compat_recorrido`, `prueba_ventana_compat_planos`,
`prueba_ventana_compat_1_1_4`; con la pieza de FreeCAD cambiada a mano, cada uno da "no funciona", avisa una vez y deja
lo nativo). En 26.3 (sonda r_compat y la prueba de planos en la mesa): detectan #151, #152, #154, #157 y uno nuevo,
**#162** (paneles de cota, globo y decorar línea cambiados). `ensamblaje_interno` da "funciona" en 26.3: #156 es de
comportamiento, como #148, #149, #150, #153, #155 y #158: quedan para el modo de prueba (paso 4).

### Revisión del paso 3 (6/12, agente que no lo escribió; recibió el código, no las conclusiones)
Sobre `154894e..f8d0ebb`. Arreglos con su caso en `prueba_ventana_compat_recorrido` y `prueba_compat_marco`.

| # | Hallazgo | Qué se hizo |
|---|---|---|
| 1 | Con `ensamblaje_interno` en falla quedaban andando el doble clic en una relación (abría el panel SW), el panel de relaciones del original, reparar referencias (observador) y 3 herramientas de la IA | Todo eso mira `tools_on()` / `mate_refs._on()` al usarse; las 4 herramientas de la IA de ensamblaje devuelven "quedó apagado". Las acompañantes de la Tangente y el borrado de su eje siguen: usan solo objetos del documento, no lo interno |
| 2 | Con `chapa_sheetmetal` en falla seguían el DXF de configuraciones, el DXF por lotes y el de la IA | Los tres miran el chequeo y dicen `OFF_TEXT` |
| 3 | Un chequeo que falla al instalar una función (antes del arranque) abría su ventana y después el aviso de versión: dos ventanas | Antes de terminar el arranque, con el aviso de versión por salir, no abre ventana: lo nombra ese aviso |
| 4 | `use()` podía correr un chequeo de la prueba completa en la sesión del usuario | `use()` nunca corre los de `diagnostico`; `textos_planos` no corre con un panel abierto |
| 5 | Un error del chequeo de textos apagaba los términos SW de todos los paneles; la cuenta de miradas no volvía a cero entre ediciones | Bloque aparte con su `try`; la cuenta vuelve a cero sin panel abierto |
| 6 | `vista3d`: falsa alarma con un plano al frente y la vista 3D en otro documento, o con la vista suelta | Mira todas las ventanas (no solo las de adentro de la principal); documento sin vista 3D con la clase presente: espera |
| 7, 8 | `hoja_plano` podía lanzar y recorría todos los objetos en cada cambio de ventana | `try` por documento y `findObjects(Type=...)` |
| 9 | `banco_al_editar`: falsa alarma si el usuario cambia de banco a mano en el 1,2 s después de abrir la edición, o si otro addon envuelve `activateWorkbench` | Se deja (poco probable; si pasa, solo avisa y lo dice el informe) |
| 10 | Vigía: una señal en la deuda y en `sin_chequeo` a la vez | Se deja: la deuda quedó en 0 y la regeneración las excluye |

Enganche nuevo después de la revisión (#163): `sheet_metal.patch_top_face` envuelve
`SheetMetalNewUnfolder.SketchExtraction.extract_manually` (SheetMetal busca la cara de arriba del desarrollo con
tolerancia 1e-12 rad y a veces no la encuentra). Chequeo: `chapa_sheetmetal` (que exista, con 2 parámetros); vigía:
`reemplaza:tools.extract_manually`. Si falla, la chapa se apaga como el resto de `chapa_sheetmetal`.
