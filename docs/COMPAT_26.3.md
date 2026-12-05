# FreeWorks en FreeCAD 26.3: qué revisar (04/12/2026)

Sale de las notas oficiales de 26.3 (https://wiki.freecad.org/Release_notes_26.3, leídas el 04/12).
Es la lista para la prueba de compatibilidad: la batería encuentra lo que se rompe en lo que ya
prueba (54 % del código, ver `MAPA_PRUEBAS.md`); esta lista agrega lo que FreeCAD cambió y la
batería no mira, o que FreeCAD ahora trae hecho.

Cada renglón termina en una de estas respuestas, con la prueba que lo muestra:
**anda igual** / **se rompió** / **FreeCAD ya lo trae** (FreeWorks debería cederle el lugar) /
**cambió el aspecto** (capturas) / **sin probar** (y por qué: p. ej. necesita mouse o al usuario).

Cómo: guion con FreeCADCmd o con ventana (copia de la configuración, nunca la del usuario), o leer
el código de FreeWorks y el de 26.3. Sin mouse. Investigar, no arreglar.

## A. Arranque y general
1. ¿Carga FreeWorks? ¿Errores o avisos en el Informe al arrancar? ¿Carga SheetMetal (y su versión)?
2. Varios documentos en edición a la vez (paneles y deshacer por documento): ¿qué pasa con los
   paneles de FreeWorks (registro de panel en `safe_ops.py`, escuchas) con dos documentos y dos
   paneles abiertos? (las 7 preguntas: "dos archivos abiertos").
3. Recálculo fino (experimental, preferencia): ¿cambia algo si se prende?
4. Aviso al guardar archivos de versiones anteriores: ¿aparece al guardar un .FCStd de 1.1.4 y
   frena alguna prueba o guion de FreeWorks?
5. Informe más callado (mensajes que pasaron a PrintLog): ¿alguna prueba o función de FreeWorks
   lee el Informe y ahora no encuentra lo que busca?
6. Archivo de 1.1.4 con operaciones de FreeWorks (marcas SWUI_, configuraciones, relaciones):
   ¿abre en 26.3 sin errores y sin quedar "modificado"? ¿Y uno guardado en 26.3 abre en 1.1.4?

## B. Interfaz
7. Atajos: Ctrl+Shift+R (recalcular) y Ctrl+0 (paneles de abajo) ¿chocan con atajos de FreeWorks?
   La personalización de atajos se mudó a Preferencias: ¿FreeWorks asigna atajos por un camino que
   cambió?
8. Barra espaciadora sobre algo elegido en 3D ahora oculta/muestra el Cuerpo; en FreeWorks abre
   Medir: ¿cuál gana?
9. Doble clic: en un campo con expresión ahora borra la expresión; ya no elige el objeto entero.
   ¿Afecta Ecuaciones, cotas con doble clic del árbol, editar operación con doble clic?
10. Suprimir varios a la vez y tachado de lo suprimido: ¿convive con Suprimir del árbol de
    FreeWorks y con las configuraciones?
11. Cubo de navegación, colores de selección, grilla y caras internas en croquis nuevos, hoja de
    planos blanca: capturas contra las de 1.1.4 (separar "cambió el aspecto" de "se rompió").
12. Selección con ventana en la vista 3D: ¿choca con algo de FreeWorks?
13. Menús: "Crear" al pie de Edición y menú contextual 3D nuevo: ¿la barra de menús estilo SW
    (`menus_sw.py`) sigue quedando como estaba?

## C. Operaciones (ver si FreeWorks debe cederle el lugar)
14. Propiedades físicas nativa (`Std_MassProperties` o el nombre que tenga): ¿FreeWorks la detecta
    y le cede el botón como estaba previsto? ¿Da los mismos números que la de FreeWorks?
15. Medir nativo mejorado (diámetros, ángulo entre agujeros, unidades): comparar con el Medir de
    FreeWorks; anotar qué hace mejor cada uno.
16. Nuevo croquis abre el diálogo de apoyo (salvo con cara plana o plano elegido): ¿choca con
    croquis sobre cara, extruir/cortar sin croquis (`from_sketch.py` y lo del fork) y el croquis
    vacío que se borra?
17. Extruir/Cortar con "Desde" (equidistancia, cara, plano): ¿el panel SW de FreeWorks lo muestra,
    lo esconde o lo rompe? ¿Coincide con el "Desde" de SW?
18. Taladro: rosca cosmética y "Desde": ¿el asistente para taladro de FreeWorks sigue andando?
19. Revolución y Ranura: "Hasta la primera", "Hasta cara", "Dos direcciones", eje proyectado,
    ángulo de inicio: ¿los paneles de FreeWorks siguen andando?
20. Matrices nuevas (circular, por curva, por puntos) y saltear copias desde la vista 3D: ¿los
    paneles de matriz y simetría de FreeWorks siguen andando? ¿Hay algo que ceder ("Instancias a
    saltear")?
21. Cortes en modo "Común": ¿algún panel de corte de FreeWorks se confunde con la opción nueva?
22. Vaciado con la mitad a cada lado (Recto Verso) ahora anda.
23. Errores de redondeo/chaflán sin ventana emergente: ¿los paneles de FreeWorks se enteran del
    error igual?
24. Booleanas entre Cuerpos respetan la posición de cada Cuerpo: ¿cambian los resultados de
    multicuerpo (Combinar, Fusionar resultado, simetría de sólidos, Mover/Copiar sólido)?
25. Suprimir instantáneo, flechas de arrastre con pasos gruesos y finos: ¿algo de FreeWorks dependía
    del recálculo al suprimir?
26. Mover cara (Extruir/Cortar con la cara y Ángulo de salida): ¿sigue andando? ¿El error de
    FreeCAD del Ángulo de salida (NOTAS_TECNICAS, "Errores de FreeCAD encontrados") sigue?

## D. Croquis
27. Acotar contra aristas del modelo sin traerlas antes: comparar con "aristas del modelo dentro
    del croquis" de FreeWorks: ¿ceder?
28. Botón Cancelar del croquis: ¿convive con el croquis vacío que se borra (`empty_sketch.py`)?
29. Matriz circular del croquis cuenta el total y tiene opción simétrica; Simetría crea relaciones
    por defecto: ¿las herramientas de entidades de FreeWorks (`sketch_entities.py`,
    `sketch_transform.py`, `sketch_offset.py`) usan esas funciones nativas y cambió su resultado?
30. Relaciones automáticas al arrastrar y líneas guía: ¿cambian lo que hacen las herramientas del
    croquis de FreeWorks o el panel de relaciones?
31. Colores del croquis (azul/negro) del original y la propiedad AutoColor: ¿siguen?

## E. Ensamblaje
32. Grupo rígido, instantáneas, arrastrar sin pieza fija, avisos de sobredefinido, elegir las
    relaciones de un componente: ¿choca con las relaciones SW de FreeWorks (`mates_sw.py`,
    `assembly_mates.py`)? ¿Hay algo que ceder?
33. Matrices de componentes nativas con relaciones por copia: comparar con la matriz y simetría de
    componentes de FreeWorks.
34. FreeCAD#32967 (relaciones que pierden sus referencias): ¿se reproduce con el panel de FreeWorks?
35. Taladro/corte de ensamblaje y configuraciones de ensamblaje: ¿siguen andando?

## F. Material, planilla, ecuaciones, configuraciones
36. Asignar material con Aceptar/Cancelar y deshacer: ¿el panel de Material de FreeWorks sigue?
37. Tablas de configuración en vertical: ¿las configuraciones de FreeWorks (`config*.py`) siguen
    leyendo y escribiendo bien la tabla?
38. Autocompletado de expresiones: ¿el diálogo de Ecuaciones sigue andando?

## G. Chapa y DXF
39. SheetMetal en 26.3: brida base, brida de arista, desplegar, propiedades de chapa.
40. Exportar DXF del desarrollo (capas, nombre automático, por lotes): ¿igual que en 1.1.4?

## H. Planos
41. Etiqueta de la vista arriba a la izquierda y pie editable: ¿el rótulo en castellano y la coma
    decimal de FreeWorks siguen?
42. Rosca simplificada automática de FreeWorks: ¿sigue? ¿Choca con la rosca cosmética nativa?
43. Exportar PDF/DXF de hojas (del original): ¿sigue?

## I. Importar
44. STEP: importar una pieza de prueba de `tools/fork/pruebas/piezas` (si hay STEP) y comparar
    volumen con 1.1.4.

## Resultados (noche del 4 al 5/12/2026)

**Decisión del usuario (5/12/2026): no se actualiza a 26.3; se sigue en 1.1.4.** Esta rama y la mesa quedan
como banco de pruebas para la próxima versión.

Informe para el usuario (documento de Claude, privado):
https://claude.ai/artifact/JoLYU1oUaW4XsNi1U88GT9

Cómo: FreeCAD 26.3 portátil en `D:\FreeCAD-26.3-prueba` (sin instalar), configuración propia en
`D:\FreeCAD-26.3-mesa` (-u, -s, FREECAD_USER_HOME/DATA/TEMP), FreeWorks desde esta rama. Batería completa
en 26.3 y guiones ("sondas", en `D:\FreeCAD-26.3-mesa\sondas`) corridos en 26.3 y en 1.1.4 para comparar.
Sin mouse. Nada de FreeWorks se arregló: solo se adaptaron 3 pruebas (abajo).

### Baterías
- Rápida en 26.3: 49 pruebas, 48 bien; falla `prueba_croquis_entidades` (#149). Igual con el recálculo fino
  apagado. Rápida de esta rama en 1.1.4: 49 bien.
- Completa en 26.3: 174 pruebas, 108 bien, 66 fallas: 29 sin probar (Hypothesis instalada es cp311 y 26.3
  trae Python 3.13), 22 por #148, 3 por #152, 2 por #151, 2 por #150, 1 por #153, 1 por #149, 2 por el "Fijo"
  que 26.3 agrega a la geometría de ensamblaje, 1 Combinar intermitente (repetida en 26.3: BIEN; aislado abre bien), 1 capturas
  (cinta, 1 px), 2 adaptadas (ahora pasan).
- Adaptadas en esta rama: `prueba_matriz_copias_superpuestas` (26.3 topea las matrices en 1000),
  `prueba_ventana_conservar_solido_un_paso` (texto nuevo del aviso "out of scope"),
  `prueba_ventana_config_nueva_deshacer` (26.3 deja "usada" una celda vacía tras deshacer). Pasan en 1.1.4.

### Pruebas al azar (5/12, madrugada: Hypothesis 6.170.15 para Python 3.13, solo en la mesa)
- Sin ventana (`correr.py solo_azar`): 17 pruebas, 15 bien. Fallan `prueba_azar_croquis` (#149: Copiar con
  desplazamiento 0, "Both points are equal") y `prueba_azar_soldadas` (**#155, nueva**: marco a tope armado de
  cero con una esquina mal recortada; sonda `j_soldada` en las dos versiones: 1.1.4 BIEN, 26.3 MAL siempre).
- Con ventana, de a una: 15 pruebas, 11 bien. Fallan `prueba_ventana_campos_otros`,
  `prueba_ventana_ensamblaje_rehacer_forma` y `prueba_ventana_mono_ensamblaje` (las tres por #148: Cancelar o
  Ctrl+Z no deshacen el Taladro / Extruir corte de ensamblaje; el mono se pasaba de 600 s achicando, con
  FW_ACHICAR=0 falla en 101 s) y `prueba_ventana_coincidente_90` (**#156, nueva**). Las dos sin causa clara
  (coincidente_90 y mono_ensamblaje) pasan en 1.1.4 (corridas esta misma noche).
- Total: 32 pruebas al azar, 26 bien; las 6 fallas caen en #148, #149 y dos fichas nuevas (#155, #156).
- Pruebas con mouse (renglones 8, 9, 12, 15, 30): hechas el 5/12 a la mañana con el usuario en la PC, en 26.3, en un 1.1.4 de prueba (configuración copiada) y en SW 2018. Nuevas: #157 y #158 (26.3), #159 y #160 (también en 1.1.4).
- Comparaciones nativo contra FreeWorks (5/12, mediodía; sondas m_masa_gui, n_matriz_comp, o_autocompletar en la mesa): Propiedades físicas (#161: la nativa da los productos de inercia con el signo opuesto a SW; propuesta no ceder), matriz de componentes (la nativa es otra cosa: no sigue a la semilla; FreeWorks no cede y está bien así), autocompletado de expresiones (anda en las dos, mejor en 26.3).

### Renglón por renglón
| # | Respuesta | Prueba / motivo |
|---|---|---|
| 1 | anda igual | sonda a_general: Informe sin errores, banco y SheetMetal cargan |
| 2 | **se rompió** (#148, grave) | sonda e_panel_colgado (las dos versiones) + 22 pruebas: deshacer y paneles por documento en 26.3 |
| 3 | anda igual | 26.3 lo trae PRENDIDO por omisión (la completa corrió así); rápida apagado = igual. Con ventana apagado: sin probar |
| 4 | FreeCAD ya lo trae | a_general: aviso "Archivo creado con una versión anterior", en castellano |
| 5 | anda igual | código: FreeWorks no lee el Informe; una prueba adaptada al texto nuevo |
| 6 | anda igual | a_general (11 archivos de 1.1.4 en las dos versiones: igual) + a_abrir_263 (cubo de 26.3 en 1.1.4). FreeWorks guardado en 26.3 y abierto en 1.1.4: sin probar |
| 7 | anda igual | b_interfaz: atajos de FreeWorks sin choques |
| 8 | **se rompió** (#158, chico) | mouse 5/12 mañana: con una cara elegida en 3D, Espacio abre Medir de FreeWorks en las dos (y en SW). Con el Cuerpo elegido en el árbol: 1.1.4 abre Medir, 26.3 lo oculta/muestra |
| 9 | anda igual | mouse 5/12 mañana (26.3, 1.1.4 y SW): doble clic en el árbol muestra las cotas; doble clic en una cota abre Modificar (con ecuación: abre Ecuaciones, la celda no se borra). Editar operación por clic derecho: es #151. Visto de paso, en las dos versiones: #159 (cota vieja tras Ctrl+Z) |
| 10 | FreeCAD ya lo trae | b_interfaz: tachado nativo, convive |
| 11 | cambió el aspecto | capturas: cubo nuevo, vértices, cinta 1 px, panel izquierdo 360 px (corta desplegables) |
| 12 | anda igual | mouse 5/12: arrastrar desde el fondo elige objetos enteros (izq.->der. el Cuerpo, der.->izq. la operación que toca); no choca con FreeWorks (Espacio/Medir siguen). SW elige aristas: distinto, de FreeCAD |
| 13 | anda igual | b_interfaz: barra de menús idéntica (contextual: #151) |
| 14 | FreeCAD ya lo trae, **peor que FreeWorks** (#161, mediano, decisión) | m_masa_gui 5/12: masa, volumen, área, CDG y momentos iguales a FreeWorks (también con dos materiales). Pero los productos de inercia salen con el signo opuesto a SW (L: nativa +8,1; FreeWorks −8,1; SW 2018 −3,0 con densidad 1000 = −8,1 en aluminio), sin momentos en el origen ni ejes principales, títulos en inglés; sin material usa 1000 kg/m³ como SW (FreeWorks 0). Propuesta: no ceder |
| 15 | anda igual | mouse 5/12: Medir de FreeWorks igual (Ø10, centro, 40 centro a arista). El nativo de 26.3 (Std_Measure, solo por consola: FreeWorks no lo muestra) sale en castellano, con modos (diámetro, ángulo, posición...) y da 35 (mínima), lo mismo que el SW del usuario ("Distancia mín."); FreeWorks arranca en "Centro a centro" (40). Ninguno se rompió |
| 16 | anda igual | c_operaciones |
| 17 | cambió el aspecto | c_operaciones: renglón "Inicio" nativo |
| 18 | anda igual | c_operaciones |
| 19 | **se rompió** (#154, chico) | c_operaciones: sin términos SW |
| 20 | anda igual | c_operaciones; tope nativo de 1000 |
| 21 | anda igual | c_operaciones, c_propiedades |
| 22 | anda igual | c_operaciones |
| 23 | anda igual | c_operaciones |
| 24 | anda igual | batería multicuerpo; Combinar falló una vez, repetida BIEN |
| 25 | anda igual | batería suprimir |
| 26 | anda igual | c_draft: el error de FreeCAD sigue (26746,7 / 20480,6); el arreglo de FreeWorks lo cubre |
| 27 | **se rompió** (#150, mediano) | d_aristas (las dos) |
| 28 | anda igual | d_croquis_gui (esquina: #152) |
| 29 | **se rompió** (#149, mediano) | d_croquis: Copiar / Escalar con copias (error de FreeCAD en addCopy) |
| 30 | **se rompió** (#157, mediano) | mouse 5/12: relaciones automáticas al dibujar, mejor en 26.3 (línea sobre el eje X sin la Horizontal de más que en 1.1.4 da "redundantes"). Pero el panel de relaciones y el de Mover salen sueltos ("Beziehungen") y Mover queda tapado. Vista previa que sigue al mouse: sin probar (el mouse de Claude no la dispara ni en SW). Visto de paso: #160 |
| 31 | anda igual | d_croquis_gui |
| 32 | **se rompió** (#156, mediano) | prueba_ventana_coincidente_90: Coincidente a 90° con cara de ranura, eligiendo primero la pieza que se mueve, queda al revés (1.1.4: BIEN). Además cambió el aspecto: e_extra, 26.3 agrega "Fijo (...)" a plano/eje/punto/matriz de ensamblaje |
| 33 | FreeCAD ya lo trae, **otra cosa** (no ceder) | n_matriz_comp 5/12: la nativa (Part_LinkArrayLinear dentro del ensamblaje, panel en castellano salvo OK/Cancel) arma copias nuevas de la pieza desde el origen de la pieza (0/30/60/90), no desde la semilla (10); no la sigue al moverla (10→40); se ubica con relaciones sobre una copia (anda: 10/40/70/100), pero su 1.ª copia queda encima de la semilla (pieza repetida); la dirección no acepta una arista de componente (pide eje de referencia). La de FreeWorks parte de la semilla y la sigue (40/70/100 → 70/100/130), como SW; sigue igual al guardar y abrir. Sin comparar con el mouse en SW (el control remoto no deja dar permiso a SW) |
| 34 | anda igual | e_ensamblaje: #32967 no se reproduce |
| 35 | **se rompió** (dentro de #148) | reglas_ensamblaje2: taladro/corte de ensamblaje al cancelar |
| 36 | anda igual | f_material |
| 37 | anda igual | f_material, f_hoja_deshacer |
| 38 | anda igual, **mejor** | f_material; o_autocompletar 5/12 (teclado en el editor de expresiones, "=" en Longitud del Extruir, en 1.1.4 y 26.3): las dos completan la variable de Ecuaciones (VariablesGlobales.Largo) y la expresión queda bien. 26.3 además la encuentra escribiendo solo "Lar" (1.1.4 no propone nada); 26.3 ya no muestra el nombre visible <<Variables globales>> en la lista |
| 39 | anda igual | g_chapa (volúmenes y área iguales) |
| 40 | anda igual | g_chapa + pruebas de DXF de la batería |
| 41 | anda igual | h_planos; rótulo/coma no hechos en FreeWorks |
| 42 | sin probar | no hecho en FreeWorks; taladro roscado del guion no armado |
| 43 | anda igual | h_planos (ojo: sin abrir la hoja, 26.3 da Access violation) |
| 44 | anda igual | i_step (dos piezas; STEP real de SW: sin probar) |
