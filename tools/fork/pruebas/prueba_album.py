# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Álbum de referencia (fase 6, paso 5): la lista de pantallas, la página y lo que pasa al modo de prueba.
- Cada pantalla tiene clave única, sección, título y cómo se saca la de SolidWorks.
- La página muestra, por pantalla, SolidWorks / FreeWorks aprobada / esta versión; marca las que cambiaron más que
  el umbral (o no se pudieron sacar) y dice "igual" en las demás; arriba, la lista de las que cambiaron. Sin la
  carpeta de SolidWorks avisa y sigue. Los textos que vienen de la prueba (errores) no se toman como HTML.
- album.json roto, vacío o con datos raros no rompe nada (sin datos = la prueba no dejó capturas).
- El modo de prueba corre las capturas al final y aparte de las funciones: no apagan nada; el resultado lleva un
  resumen del álbum (o None) y el informe de texto lo dice."""

import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

from _base import traza  # noqa: E402


def _png(path):
    """Un PNG chico de verdad (1 x 1) sin Qt: alcanza para que la página lo enlace."""
    import struct
    import zlib

    def trozo(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos) & 0xffffffff)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                 + trozo(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + trozo(b"IEND", b""))


def prueba():
    from swui.fork import album
    from swui.fork import modo_prueba as mp

    # 1) la lista
    claves = album.CLAVES
    assert len(claves) == len(set(claves)) == len(album.PANTALLAS), "claves repetidas en el álbum"
    secciones = {"Interfaz", "Croquis", "Pieza", "Chapa", "Ensamblaje", "Evaluar", "Piezas soldadas"}
    for clave, sec, titulo, como in album.PANTALLAS:
        assert sec in secciones, "%s: sección desconocida %r" % (clave, sec)
        assert titulo.strip() and como.strip(), "%s: sin título o sin cómo sacar la de SolidWorks" % clave
        assert clave.replace("_", "").isalnum(), "%s: la clave va en el nombre del archivo" % clave
    traza("  %d pantallas en el álbum" % len(claves))

    base = tempfile.mkdtemp(prefix="fw_album_")
    try:
        sw, aprob, ver = (os.path.join(base, n) for n in ("sw", "aprobadas", "version"))
        for d in (sw, aprob, ver):
            os.makedirs(d)
        for c in claves:
            _png(os.path.join(aprob, c + ".png"))
        _png(os.path.join(sw, claves[0] + ".png"))
        for c in claves[:4]:
            _png(os.path.join(ver, c + ".png"))

        # 2) datos rotos: nada se rompe
        assert album.leer_datos(ver) == {} and album.resumen(ver) is None, "sin album.json tiene que dar vacío"
        for roto in ("{", "[]", "5", '{"x": 3, "5": [1]}', json.dumps({claves[0]: {"fraccion": "mucho"}})):
            with open(os.path.join(ver, album.DATOS), "w", encoding="utf-8") as fh:
                fh.write(roto)
            datos = album.leer_datos(ver)
            assert isinstance(datos, dict), "album.json %r: %r" % (roto, datos)
            album.armar_pagina(os.path.join(base, "roto.html"), ver, sw, aprob, "9.9")
        assert album.leer_datos(ver)[claves[0]]["fraccion"] is None, "una fracción que no es número tiene que ser None"

        # 3) datos buenos: igual, cambió, no se pudo sacar, falta
        datos = {claves[0]: {"fraccion": 0.0, "error": ""},
                 claves[1]: {"fraccion": 0.05, "error": ""},
                 claves[2]: {"fraccion": None, "error": "<script>alert(1)</script> se cayó"},
                 claves[3]: {"fraccion": album.UMBRAL / 2, "error": ""}}
        with open(os.path.join(ver, album.DATOS), "w", encoding="utf-8") as fh:
            json.dump(datos, fh)
        # números reales de 26.3 (7/12): la raya de 1 px en la cinta (0,034-0,06 %) no cuenta; un panel más angosto
        # (0,9-8,7 %) y un texto cambiado (0,11 %) sí (umbral 0,1 %, elegido por el usuario)
        for f, marca in ((0.000339, False), (0.000596, False), (0.0011, True), (0.008652, True), (1.0, True)):
            assert album.cambio({"fraccion": f, "error": ""}) is marca, "fracción %r: cambió tendría que ser %r" % (f, marca)
        res = album.resumen(ver)
        assert res["sacadas"] == 3, res
        assert res["cambiadas"] == [claves[1]], "cambiadas: %r" % res["cambiadas"]
        assert claves[2] in res["sin_sacar"] and claves[5] in res["sin_sacar"] and claves[0] not in res["sin_sacar"], res
        pagina = album.armar_pagina(os.path.join(base, "album.html"), ver, sw, aprob, "9.9")
        with open(pagina, encoding="utf-8") as fh:
            h = fh.read()
        assert "FreeWorks con FreeCAD 9.9" in h and "SolidWorks 2018" in h, "faltan las tres columnas"
        assert "cambió el 5,00 %" in h, "no marca la que cambió"
        assert h.count('class="igual"') == 2, "las que no cambiaron tienen que decir igual (%d)" % h.count('class="igual"')
        assert "<script>" not in h and "&lt;script&gt;" in h, "el error de la prueba entró como HTML"
        assert "Cambiaron 1 de %d" % len(claves) in h and 'href="#%s"' % claves[1] in h, "falta la lista de arriba"
        assert h.count("<img ") == 1 + len(claves) + 4, "imágenes: %d" % h.count("<img ")
        assert "sin captura de SolidWorks" in h, "una pantalla sin la de SolidWorks tiene que decirlo"
        # sin carpeta de SolidWorks (otra PC): avisa y sigue con dos columnas
        pagina = album.armar_pagina(os.path.join(base, "sin_sw.html"), None, os.path.join(base, "no_hay"), aprob)
        with open(pagina, encoding="utf-8") as fh:
            h = fh.read()
        assert "no están las capturas de SolidWorks" in h and "FreeWorks con FreeCAD" not in h, "sin SW / sin versión"
        assert 'class="marca"' not in h, "sin versión no hay nada que marcar"

        # 3b) revisión del 7/12: la frase del resultado no dice "ninguna cambió" si hubo pantallas sin comparar;
        # enlaces con # y %; ".." como versión no sale de la carpeta del álbum
        assert album.frase({"cambiadas": [], "sin_sacar": [], "sin_aprobada": [], "otras": []}).endswith(
            "ninguna cambió respecto de las aprobadas."), "todo comparado e igual"
        for k in ("sin_sacar", "sin_aprobada", "otras"):
            f = album.frase({"cambiadas": [], k: ["x"]})
            assert "ninguna cambió" not in f and "1 " in f, "%s: %r" % (k, f)
        assert album.frase(None) == "" and "2 se ven distintas" in album.frase({"cambiadas": ["a", "b"]})
        assert res["sin_aprobada"] == [] and res["otras"] == [], res
        rara = os.path.join(base, "C# 100% á")
        os.makedirs(rara)
        _png(os.path.join(rara, claves[0] + ".png"))
        pagina = album.armar_pagina(os.path.join(base, "nueva carpeta", "rara.html"), None, rara, aprob)
        with open(pagina, encoding="utf-8") as fh:
            h = fh.read()
        assert "%23" in h and "%25" in h and "C# 100%" not in h.split("<h2>")[1], "el # o el % de la ruta no se codificó"
        for v in ("..", ".", "../..", ""):
            d = album.carpeta_version(v)
            assert os.path.dirname(d).endswith(os.path.join("FreeWorks", "album")) and \
                os.path.basename(d) not in ("", ".", ".."), "versión %r: %s" % (v, d)

        # 4) el modo de prueba: las capturas al final, fuera de las funciones (no apagan nada)
        lista = mp.test_list()
        assert lista[-1] == mp.ALBUM_TEST and lista.count(mp.ALBUM_TEST) == 1, "las capturas tienen que ir al final"
        assert not any(mp.ALBUM_TEST in tests for _k, _l, _f, tests in mp.families()), \
            "las capturas no pueden ser de una función (la apagarían)"
        data = mp.summarize({mp.ALBUM_TEST: {"ok": True}}, album=res)
        assert data["album"] == res and not data["fallas"], data
        assert "Capturas del álbum: 3 sacadas" in mp.summary_text(data), "el informe no dice las capturas"
        assert mp.summarize({}, album="basura")["album"] is None, "un resumen raro tiene que quedar en None"
        assert "Capturas del álbum" not in mp.summary_text(mp.summarize({})), "sin capturas no tiene que decir nada"
        run = mp.Run(tests=[mp.ALBUM_TEST])
        assert run.album_dir and run.album_dir.endswith(os.path.basename(album.carpeta_version())), run.album_dir
        assert mp.Run(tests=["prueba_safe_ops"]).album_dir is None, "sin las capturas no hay carpeta del álbum"
    finally:
        shutil.rmtree(base, ignore_errors=True)


from _base import ejecutar  # noqa: E402
ejecutar(globals())
