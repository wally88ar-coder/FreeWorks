# Instalador con un clic (Instalar-FreeWorks.exe)

Plan aprobado por el usuario el 01/12/2026 (documento "Plan: instalador de FreeWorks con un clic",
https://claude.ai/artifact/JvhjHeaidCMTgwh4RBdbGG).

Doble clic en `Instalar-FreeWorks.exe` en Windows 10/11 de 64 bits: si falta, baja e instala FreeCAD 1.1.4
(para el usuario, en una subcarpeta nueva `FreeCAD 1.1.4` de la carpeta que se elige en la página "Seleccione la
carpeta de destino", desde 0.13.1; por defecto `%LOCALAPPDATA%\Programs\FreeWorks`). La página sale solo la primera
vez y solo si hay que instalar FreeCAD; se rechaza, antes de bajar nada, una carpeta sin permiso de escritura o
dentro de `%APPDATA%\FreeCAD`. Las instalaciones de 0.13.0 siguen con `%LOCALAPPDATA%\FreeWorks` y su FreeCAD en
`%LOCALAPPDATA%\Programs\FreeCAD 1.1.4`. Pone SheetMetal (versión probada), networkx y la
última versión publicada de FreeWorks (rama `release`) donde los pone el Administrador de complementos; deja el
ícono **FreeWorks** en el escritorio y en el menú Inicio. El desinstalador (Agregar o quitar programas > FreeWorks)
saca todo lo que puso él: FreeCAD y SheetMetal solo si los instaló él. No toca la configuración de FreeCAD: el
repositorio para las actualizaciones lo agrega FreeWorks al arrancar (`swui/fork/first_run.py`).

| Archivo | Qué es |
| --- | --- |
| `FreeWorks.iss` | Guion de Inno Setup: páginas, bajadas con huella, FreeCAD en silencio, íconos, desinstalar |
| `instalar_freeworks.py` | Ayudante (Python de FreeCAD): instala y desinstala desde los archivos bajados; toda la lógica |
| `fuentes.json` | Qué se baja: versiones fijas con su huella SHA256 (FreeWorks: siempre la última de `release`) |
| `armar.py` | Hace el `.ico` desde el ícono del banco y compila con ISCC |
| `probar_instalador.py` | Prueba el `.exe` de verdad, en modo de prueba (carpeta aparte) |

## Armar

Inno Setup 6.7.4 en `%LOCALAPPDATA%\FreeWorks-dev\InnoSetup` (bajado de jrsoftware.org, huella revisada).

```
D:/Freecad/bin/python.exe -I tools/fork/instalador/armar.py            (el de verdad)
D:/Freecad/bin/python.exe -I tools/fork/instalador/armar.py --prueba   (modo de prueba)
```

Sale en `%LOCALAPPDATA%\FreeWorks-dev\instalador\` (fuera del repositorio). Al publicar una versión se adjunta
`Instalar-FreeWorks.exe` a su página en GitHub; el enlace fijo a la última es
https://github.com/wally88ar-coder/FreeWorks/releases/latest/download/Instalar-FreeWorks.exe

## Probar

- Rápida (batería, sin internet): `tools/fork/pruebas/prueba_instalador_ayudante.py`.
- El `.exe` (antes de cada versión, con internet; ~1 min, o ~3 con la ventana):
  `D:/Freecad/bin/python.exe -I tools/fork/instalador/probar_instalador.py --ventana`.
  Modo de prueba: otro AppId ("FreeWorks (prueba)") y todo en la carpeta de `/CARPETA=`; FreeCAD con
  `FREECAD_USER_DATA` apuntando a esa carpeta (como la PC de un amigo que nunca abrió FreeCAD). Nunca la
  configuración ni el FreeCAD del usuario. `--ventana` abre un FreeCAD de prueba: solo si no hay otro abierto.

## Límites

- Sin firma digital: Windows muestra "Windows protegió su PC" (Más información > Ejecutar de todas formas).
- No se puede probar en esta PC (ya tiene FreeCAD 1.1.4): bajar e instalar FreeCAD en silencio (`/S /CurrentUser
  /D=...`), los avisos de FreeCAD abierto y de otro FreeCAD 1.1.x, y el desinstalador de FreeCAD. Se prueba en la
  PC del amigo (decisión del usuario).
- Si hay otro FreeCAD 1.1.x que no es la 1.1.4, pide desinstalarlo (el instalador de FreeCAD en silencio no se
  probó en ese caso). Otro FreeCAD de otra serie (26.3) queda al lado.
- El instalador de FreeCAD en silencio hace todo lo que viene marcado: asocia los .FCStd a la 1.1.4 (se los saca a
  una 26.3 que hubiera) y deja también su ícono "FreeCAD 1.1". Su desinstalador saca esa asociación. No hay forma de
  desmarcarlo por línea de comandos (guion NSIS de 1.1.4, revisado el 01/12).
- Al crear `%APPDATA%\FreeCAD\v1-1\Mod` antes del primer arranque, FreeCAD usa esa carpeta y no ofrece traer la
  configuración de un FreeCAD 1.0 anterior (ApplicationDirectories.cpp de 1.1.4: la carpeta de versión más nueva gana).
  Para un amigo sin FreeCAD no importa.
- Carpeta elegida (0.13.1): el control de "dentro de la configuración de FreeCAD" compara el texto de la ruta
  (normaliza / y ..); una unión (junction) o un nombre corto 8.3 que apunte ahí no se detecta. Con /DIR= por línea
  de comandos al actualizar se usa esa carpeta nueva (la página no lo permite). Sin probar acá (FreeCAD ya está
  instalado en esta PC): FreeCAD instalado de verdad en la carpeta elegida, y el reintento después de una falla
  (vuelve a usar la carpeta que tiene `instalado.ini` al lado del FreeCAD que puso él).
- "Ejecutar como administrador" con otra cuenta instala todo en el perfil de esa otra cuenta.
- Al desinstalar se saca networkx si lo puso el instalador y no queda ningún SheetMetal; si otro complemento lo
  usaba, el Administrador de complementos no lo vuelve a poner solo (reinstalar ese complemento lo arregla).
- "FreeCAD está abierto" mira todos los FreeCAD de la PC, también uno de otra cuenta de Windows.
- Un FreeCAD 26.3 instalado después, sin configuración propia, toma la de `v1-1` (con FreeWorks adentro), como hace
  FreeCAD con cualquier configuración anterior.
- Sin el Python de FreeCAD, el desinstalador saca lo mismo desde `registro.ini` pero deja el renglón de SheetMetal en
  el `manifest.json` del Administrador (inofensivo).
- Revisado por un agente revisor y un agente atacante (01/12); sus hallazgos están arreglados y con prueba, salvo
  estos límites.
