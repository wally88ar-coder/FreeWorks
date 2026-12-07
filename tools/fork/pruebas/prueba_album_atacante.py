# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Álbum de referencia (fase 6, paso 5), prueba del atacante: escrita SIN ver el código de album.py, solo con
su especificación pública. Todo en la misma corrida:
- leer_datos: carpeta inexistente, album.json roto, vacío, lista, null, con BOM, enorme (20 000 entradas), entradas
  raras (lista, texto, número), fracción bool / texto / NaN / Infinity, error enorme o que no es texto: nunca se cae,
  devuelve {} o entradas {"fraccion": float o None, "error": str} con el error recortado; un bool no es fracción.
- cambio: solo True si se sacó sin error y fracción > UMBRAL (UMBRAL exacto no cuenta; NaN, negativa, None no).
- resumen: None sin datos; "cambiadas" en el orden del álbum, solo claves del álbum; "sin_sacar" = no sacadas o con
  error; nada a la vez cambiado y sin sacar.
- armar_pagina con carpetas con espacios, acentos, '#', '%' y comillas simples: los enlaces file:/// llevan a los
  archivos de verdad; textos de album.json y la versión ("<b>", "<script>") escapados; marcas "cambió el",
  "igual", "no se pudo sacar: ...", "no se sacó"; sin carpeta de SolidWorks (o si es un archivo) avisa; destino en
  carpeta que no existe se escribe igual; nunca muestra "cambió el nan/inf %".
- carpeta_version con "../..", "<b>", barras: siempre una carpeta hija de la del álbum, con nombre válido.
- modo_prueba.summarize(album=...): data["album"] None si no es dict; "Capturas del álbum" solo si hay álbum."""

import html.parser  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402

from _base import traza  # noqa: E402

# Numeral partido: un "#" pegado a un número parece una ficha y confunde a
# prueba_azar_conocidos (acá son solo nombres de carpeta raros).
NUM = "#"

FALLAS = []


def _mal(texto):
    FALLAS.append(texto)
    traza("  FALLA: " + texto)


def _seguro(nombre, fn, *a, **k):
    """Llama fn; si se cae, anota la falla y devuelve el marcador _CAYO."""
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa: BLE001
        _mal("%s se cayó: %s: %s" % (nombre, type(e).__name__, str(e)[:300]))
        return _CAYO


_CAYO = object()


def _escribir(carpeta, contenido, binario=False):
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, "album.json")
    with open(ruta, "wb" if binario else "w", **({} if binario else {"encoding": "utf-8"})) as fh:
        fh.write(contenido)
    return ruta


def _png(carpeta, clave):
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, clave + ".png")
    with open(ruta, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + b"\0" * 32)
    return ruta


class _Enlaces(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        for nombre, valor in attrs:
            if nombre in ("src", "href") and valor and valor.lower().startswith("file:"):
                self.urls.append(valor)


def _ruta_de_url(url):
    partes = urllib.parse.urlsplit(url)
    if partes.fragment or partes.query:
        return None  # un '#' o '?' sin codificar cortó la ruta
    camino = partes.path
    if partes.netloc:
        camino = "//" + partes.netloc + camino
    return os.path.normcase(os.path.normpath(urllib.request.url2pathname(camino)))


def _comprobar_entrada(nombre, clave, dato):
    if not isinstance(clave, str):
        _mal("%s: clave que no es texto %r" % (nombre, clave))
    if not isinstance(dato, dict):
        _mal("%s[%r]: no es dict: %r" % (nombre, clave, dato))
        return
    f = dato.get("fraccion", "FALTA")
    if f is not None and (isinstance(f, bool) or not isinstance(f, float)):
        _mal("%s[%r]: fraccion no es float ni None: %r" % (nombre, clave, f))
    e = dato.get("error", None)
    if not isinstance(e, str):
        _mal("%s[%r]: error no es texto: %r" % (nombre, clave, e))


def prueba():
    from swui.fork import album as al
    from swui.fork import compat_check as cc
    from swui.fork import modo_prueba as mp

    del FALLAS[:]
    claves = list(al.CLAVES)
    assert len(claves) >= 4, "el álbum tiene menos de 4 pantallas: la prueba necesita al menos 4 (%r)" % claves
    assert [p[0] for p in al.PANTALLAS] == claves
    assert al.DATOS == "album.json" and abs(al.UMBRAL - 0.0002) < 1e-12  # el mismo de la batería (revisión del 7/12)

    raiz = tempfile.mkdtemp(prefix="fw_atacante_album_")
    base_creada = []
    pagina_omision = None
    try:
        # carpetas con espacios, acentos, '#', '%' y comillas simples (las dobles no valen en Windows)
        raro = os.path.join(raiz, "Mis capturas " + NUM + "1 al 100% ñandú 'ojo' & más")
        ver = os.path.join(raro, "versión 26.3 " + NUM + "2")
        sw = os.path.join(raro, "SolidWorks 2018 % 'x'")
        apro = os.path.join(raro, "aprobadas #ñ")

        # ---------- leer_datos ----------
        r = _seguro("leer_datos(inexistente)", al.leer_datos, os.path.join(raiz, "no existe"))
        if r is not _CAYO and r != {}:
            _mal("leer_datos de carpeta inexistente da %r, se esperaba {}" % (r,))
        for nombre, contenido in [("roto", "{ esto no es json"), ("vacío", ""), ("lista", "[1, 2, 3]"),
                                  ("null", "null"), ("número", "3.5"), ("texto", '"hola"'),
                                  ("binario", b"\xff\xfe\x00garbage\x80")]:
            d = os.path.join(raiz, "leer_" + nombre)
            _escribir(d, contenido, binario=isinstance(contenido, bytes))
            r = _seguro("leer_datos(%s)" % nombre, al.leer_datos, d)
            if r is not _CAYO and r != {}:
                _mal("leer_datos con album.json %s da %r, se esperaba {}" % (nombre, r))
        # album.json que es una carpeta
        d = os.path.join(raiz, "leer_carpeta")
        os.makedirs(os.path.join(d, "album.json"))
        r = _seguro("leer_datos(album.json es carpeta)", al.leer_datos, d)
        if r is not _CAYO and r != {}:
            _mal("leer_datos con album.json que es una carpeta da %r" % (r,))
        # la carpeta misma es un archivo
        archivo = os.path.join(raiz, "soy_un_archivo.txt")
        with open(archivo, "w") as fh:
            fh.write("x")
        r = _seguro("leer_datos(carpeta es archivo)", al.leer_datos, archivo)
        if r is not _CAYO and r != {}:
            _mal("leer_datos con la carpeta que es un archivo da %r" % (r,))
        traza("  leer_datos: inexistente y rotos")

        # entradas raras + caso base
        c0, c1, c2, c3 = claves[:4]
        enorme = "<script>alert('x')</script>&amp;" + "ñ" * 100000
        raros = {
            c0: {"fraccion": 0.05, "error": ""},
            c1: {"fraccion": True, "error": ""},
            c2: {"fraccion": float("nan"), "error": ""},
            c3: {"fraccion": float("inf"), "error": enorme},
            "lista": [1, 2],
            "texto": "hola",
            "numero": 7,
            "nulo": None,
            "": {"fraccion": 0.5, "error": ""},
            "123": {"fraccion": 0.5, "error": ""},
            "fr_texto": {"fraccion": "0.5", "error": ""},
            "fr_lista": {"fraccion": [0.5], "error": ""},
            "err_lista": {"fraccion": 0.5, "error": ["a", "b"]},
            "err_num": {"fraccion": 0.5, "error": 12},
            "neg_inf": {"fraccion": float("-inf"), "error": ""},
            "<img src=x onerror=alert(1)>": {"fraccion": 0.9, "error": "<b>negrita</b>"},
        }
        d = os.path.join(raiz, "leer_raros")
        _escribir(d, json.dumps(raros))  # json.dumps escribe NaN / Infinity, como Python
        datos = _seguro("leer_datos(raros)", al.leer_datos, d)
        if datos is not _CAYO:
            if not isinstance(datos, dict):
                _mal("leer_datos(raros) no da dict: %r" % type(datos))
            else:
                for k, v in datos.items():
                    _comprobar_entrada("leer_datos(raros)", k, v)
                if c0 not in datos or datos[c0].get("fraccion") != 0.05 or datos[c0].get("error") != "":
                    _mal("leer_datos no devuelve bien una entrada normal: %r (formato supuesto de album.json: "
                         "{clave: {fraccion, error}})" % (datos.get(c0),))
                if c1 in datos and datos[c1].get("fraccion") is True:
                    _mal("leer_datos toma True como fracción en %s" % c1)
                for k in ("lista", "texto", "numero", "nulo"):
                    if k in datos:
                        _mal("leer_datos no ignora la entrada rara %r: %r" % (k, datos[k]))
                if c3 in datos:
                    e = datos[c3].get("error", "")
                    if isinstance(e, str) and len(e) > 5000:
                        _mal("leer_datos no recorta el error: %d caracteres" % len(e))
                if c1 in datos and al.cambio(datos[c1]):
                    _mal("cambio() da True para una fracción bool (%r)" % (datos[c1],))
                if c2 in datos and _seguro("cambio(NaN)", al.cambio, datos[c2]) is True:
                    _mal("cambio() da True con fracción NaN")
        traza("  leer_datos: entradas raras")

        # con BOM (lo que deja el Bloc de notas de Windows): se acepta o da {}, pero no se cae
        d = os.path.join(raiz, "leer_bom")
        _escribir(d, b"\xef\xbb\xbf" + json.dumps({c0: {"fraccion": 0.2, "error": ""}}).encode(), binario=True)
        r = _seguro("leer_datos(BOM)", al.leer_datos, d)
        if r is not _CAYO and r not in ({}, {c0: {"fraccion": 0.2, "error": ""}}):
            _mal("leer_datos con BOM da %r" % (r,))

        # enorme
        d = os.path.join(raiz, "leer_enorme")
        grande = {("clave_%05d" % i): {"fraccion": i / 20000.0, "error": "e" * (i % 50)} for i in range(20000)}
        grande[c0] = {"fraccion": 0.5, "error": ""}
        _escribir(d, json.dumps(grande))
        t0 = time.time()
        r = _seguro("leer_datos(enorme)", al.leer_datos, d)
        if time.time() - t0 > 10:
            _mal("leer_datos con 20 000 entradas tarda %.1f s" % (time.time() - t0))
        if r is not _CAYO and (not isinstance(r, dict) or r.get(c0, {}).get("fraccion") != 0.5):
            _mal("leer_datos con 20 000 entradas pierde la entrada del álbum: %r" % (r.get(c0) if isinstance(r, dict) else r,))
        rs = _seguro("resumen(enorme)", al.resumen, d)
        if rs is not _CAYO and rs is not None:
            if any(k not in claves for k in rs.get("cambiadas", [])):
                _mal("resumen: 'cambiadas' trae claves que no son del álbum")
            if any(k not in claves for k in rs.get("sin_sacar", [])):
                _mal("resumen: 'sin_sacar' trae claves que no son del álbum")
        traza("  leer_datos: enorme")

        # ---------- cambio ----------
        for dato, esperado in [({"fraccion": 0.5, "error": ""}, True),
                               ({"fraccion": al.UMBRAL, "error": ""}, False),
                               ({"fraccion": al.UMBRAL * 1.01, "error": ""}, True),
                               ({"fraccion": 0.5, "error": "no se pudo"}, False),
                               ({"fraccion": None, "error": ""}, False),
                               ({"fraccion": -0.5, "error": ""}, False),
                               ({"fraccion": float("nan"), "error": ""}, False),
                               ({"fraccion": 0.0, "error": ""}, False),
                               ({}, False),
                               (None, False)]:  # None: lo que da datos.get(clave) si no está (razonable: False)
            r = _seguro("cambio(%r)" % (dato,), al.cambio, dato)
            if r is not _CAYO and bool(r) != esperado:
                _mal("cambio(%r) da %r, se esperaba %r" % (dato, r, esperado))
        traza("  cambio")

        # ---------- resumen ----------
        r = _seguro("resumen(inexistente)", al.resumen, os.path.join(raiz, "no existe"))
        if r is not _CAYO and r is not None:
            _mal("resumen sin datos da %r" % (r,))
        d = os.path.join(raiz, "res_vacio")
        _escribir(d, "{}")
        r = _seguro("resumen({})", al.resumen, d)
        if r is not _CAYO and r is not None:
            _mal("resumen con album.json vacío da %r (se esperaba None: no hay datos)" % (r,))

        # datos de la versión: escritos en orden INVERSO al del álbum; c3 sin sacar (falta)
        version_datos = {
            "intruso <i>raro</i>": {"fraccion": 0.9, "error": ""},
            c2: {"fraccion": 0.0, "error": ""},
            c1: {"fraccion": None, "error": "<script>alert('roto')</script> & \"comillas\" " + "x" * 50000},
            c0: {"fraccion": 0.05, "error": ""},
        }
        if len(claves) > 4:
            version_datos[claves[4]] = {"fraccion": 0.25, "error": ""}
        _escribir(ver, json.dumps(version_datos))
        rs = _seguro("resumen(version)", al.resumen, ver)
        if rs is not _CAYO:
            if not isinstance(rs, dict):
                _mal("resumen con datos da %r" % (rs,))
            else:
                if os.path.normcase(os.path.abspath(str(rs.get("carpeta")))) != os.path.normcase(os.path.abspath(ver)):
                    _mal("resumen: carpeta %r, se esperaba %r" % (rs.get("carpeta"), ver))
                if not isinstance(rs.get("sacadas"), int) or isinstance(rs.get("sacadas"), bool):
                    _mal("resumen: sacadas no es int: %r" % (rs.get("sacadas"),))
                camb = rs.get("cambiadas")
                esperadas = [k for k in claves if k in (c0, claves[4] if len(claves) > 4 else c0)]
                if camb != esperadas:
                    _mal("resumen: cambiadas %r, se esperaba %r (orden del álbum)" % (camb, esperadas))
                sin = rs.get("sin_sacar") or []
                for k in (c1, c3):
                    if k not in sin:
                        _mal("resumen: %s (con error o falta) no está en sin_sacar %r" % (k, sin))
                for k in (c0, c2):
                    if k in sin:
                        _mal("resumen: %s se sacó bien y está en sin_sacar" % k)
                if sin != [k for k in claves if k in sin]:
                    _mal("resumen: sin_sacar no sigue el orden del álbum: %r" % (sin,))
                if set(sin) & set(camb or []):
                    _mal("resumen: claves a la vez cambiadas y sin sacar: %r" % (set(sin) & set(camb or []),))
                if isinstance(rs.get("sacadas"), int) and rs["sacadas"] > len(version_datos):
                    _mal("resumen: sacadas %r > entradas" % rs["sacadas"])
        traza("  resumen")

        # ---------- armar_pagina ----------
        # imágenes: la versión tiene c0 y c2 (c1 falla, c3 falta); aprobadas c0, c1; SW solo c0
        imagenes = [_png(ver, c0), _png(ver, c2), _png(apro, c0), _png(apro, c1), _png(sw, c0)]
        reales = {os.path.normcase(os.path.normpath(p)) for p in imagenes}
        version_rara = "26.3 <b>negrita</b> & <script>x</script> ../.."
        # destino en una carpeta que no existe (razonable: la crea y escribe; la especificación no lo dice)
        sin_carpeta = os.path.join(raiz, "no existe todavía", "sub " + NUM + "1 %", "álbum 'final'.html")
        r = _seguro("armar_pagina(destino en carpeta que no existe)", al.armar_pagina, destino=sin_carpeta,
                    version_dir=ver, sw_dir=sw, aprobadas_dir=apro, version="26.3")
        if r is not _CAYO and (not r or not os.path.isfile(r)):
            _mal("armar_pagina con destino en carpeta que no existe no escribió: %r" % (r,))
        # el resto, con el destino en una carpeta rara que sí existe
        destino = os.path.join(raro, "álbum 'final' " + NUM + "1 %.html")
        t0 = time.time()
        ruta = _seguro("armar_pagina(raro)", al.armar_pagina, destino=destino, version_dir=ver, sw_dir=sw,
                       aprobadas_dir=apro, version=version_rara)
        if time.time() - t0 > 10:
            _mal("armar_pagina tarda %.1f s" % (time.time() - t0))
        if ruta is not _CAYO:
            if not ruta or not os.path.isfile(ruta):
                _mal("armar_pagina no escribió el archivo: %r" % (ruta,))
            else:
                if os.path.normcase(os.path.abspath(ruta)) != os.path.normcase(os.path.abspath(destino)):
                    _mal("armar_pagina escribió en %r y no en el destino %r" % (ruta, destino))
                with open(ruta, "rb") as fh:
                    crudo = fh.read()
                try:
                    pag = crudo.decode("utf-8")
                except UnicodeDecodeError:
                    _mal("la página no es UTF-8")
                    pag = crudo.decode("latin-1")
                for peligroso in ("<script>alert", "<b>negrita</b>", "<script>x</script>", "<img src=x",
                                  "<i>raro</i>"):
                    if peligroso in pag:
                        _mal("la página tiene sin escapar: %r" % peligroso)
                for titulo in ("SolidWorks 2018", "FreeWorks aprobada (FreeCAD 1.1.4)", "FreeWorks con FreeCAD"):
                    if titulo not in pag:
                        _mal("falta la columna %r" % titulo)
                if "26.3 &lt;b&gt;negrita" not in pag and "26.3 &lt;b&gt;" not in pag:
                    _mal("la versión no aparece escapada en el título de la columna")
                if "cambió el 5.00 %" not in pag and "cambió el 5,00 %" not in pag:
                    _mal("falta la marca 'cambió el 5.00 %' de %s (fracción 0.05)" % c0)
                if "igual" not in pag:
                    _mal("falta la marca 'igual' de %s (fracción 0)" % c2)
                if "no se pudo sacar: &lt;script&gt;" not in pag and "no se pudo sacar: &lt;script" not in pag:
                    _mal("falta 'no se pudo sacar: <error escapado>' de %s" % c1)
                if "no se sacó" not in pag:
                    _mal("falta la marca 'no se sacó' de %s (no está en album.json)" % c3)
                if "no están las capturas de SolidWorks" in pag:
                    _mal("avisa que no están las capturas de SolidWorks, y la carpeta está")
                if len(pag) > 2000000:
                    _mal("la página pesa %d caracteres (¿no recortó el error de 50 000?)" % len(pag))
                low = pag.lower()
                for malo in ("cambió el nan", "cambió el inf", "cambió el -inf"):
                    if malo in low:
                        _mal("la página dice %r" % malo)
                # enlaces file:/// que llevan a los archivos de verdad
                lector = _Enlaces()
                lector.feed(pag)
                destinos = set()
                cortados = []
                for url in lector.urls:
                    if not url.lower().startswith("file:///"):
                        _mal("enlace que no empieza con file:///: %r" % url[:200])
                    p = _ruta_de_url(url)
                    if p is None:
                        cortados.append(url)
                        continue
                    destinos.add(p)
                if cortados:
                    _mal("%d enlaces con '#' o '?' sin codificar (el navegador corta ahí la ruta), p. ej. %r"
                         % (len(cortados), cortados[0][-90:]))
                faltan = reales - destinos
                if faltan:
                    _mal("%d de %d imágenes que existen no tienen un enlace file:/// que lleve a ellas, p. ej. %r"
                         % (len(faltan), len(reales), sorted(faltan)[0][-60:]))
        traza("  armar_pagina: carpetas raras")

        # sin carpeta de SolidWorks, inexistente, o que es un archivo
        for nombre, swd in [("None", None), ("inexistente", os.path.join(raiz, "no hay SW #")),
                            ("archivo", archivo)]:
            dest = os.path.join(raiz, "sin_sw_%s.html" % nombre)
            ruta = _seguro("armar_pagina(sw %s)" % nombre, al.armar_pagina, destino=dest, version_dir=ver,
                           sw_dir=swd, aprobadas_dir=apro, version="26.3")
            if ruta is _CAYO:
                continue
            if not ruta or not os.path.isfile(ruta):
                _mal("armar_pagina(sw %s) no escribió la página" % nombre)
                continue
            with open(ruta, encoding="utf-8", errors="replace") as fh:
                pag = fh.read()
            if "no están las capturas de SolidWorks" not in pag:
                if swd is None:
                    # ambiguo: con None puede usar una carpeta de SolidWorks por omisión; solo es falla si
                    # además no enlaza ninguna captura fuera de nuestras carpetas
                    lector = _Enlaces()
                    lector.feed(pag)
                    ajenas = [u for u in lector.urls if (_ruta_de_url(u) or "") and
                              os.path.normcase(raiz) not in (_ruta_de_url(u) or "")]
                    traza("  (sw_dir=None sin aviso; enlaces fuera de la prueba: %d)" % len(ajenas))
                    # None = la carpeta por omisión (album.carpeta_sw()): si existe, no hay nada que avisar
                    if ajenas or os.path.isdir(al.carpeta_sw()):
                        continue
                _mal("con carpeta de SolidWorks %s no avisa 'no están las capturas de SolidWorks'" % nombre)
        traza("  armar_pagina: sin SolidWorks")

        # sin versión: sin la tercera columna; aprobadas inexistente; versión con NaN/Infinity
        d_nan = os.path.join(raiz, "ver nan #")
        _escribir(d_nan, json.dumps({c0: {"fraccion": float("nan"), "error": ""},
                                     c1: {"fraccion": float("inf"), "error": ""},
                                     c2: {"fraccion": True, "error": ""}}))
        ruta = _seguro("armar_pagina(sin versión)", al.armar_pagina, destino=os.path.join(raiz, "solo.html"),
                       sw_dir=sw, aprobadas_dir=os.path.join(raiz, "no hay aprobadas"))
        if ruta is not _CAYO and ruta and os.path.isfile(ruta):
            with open(ruta, encoding="utf-8", errors="replace") as fh:
                if "FreeWorks con FreeCAD" in fh.read():
                    _mal("sin version_dir igual pone la columna 'FreeWorks con FreeCAD'")
        ruta = _seguro("armar_pagina(NaN)", al.armar_pagina, destino=os.path.join(raiz, "nan.html"),
                       version_dir=d_nan, sw_dir=sw, aprobadas_dir=apro, version="x")
        if ruta is not _CAYO and ruta and os.path.isfile(ruta):
            with open(ruta, encoding="utf-8", errors="replace") as fh:
                low = fh.read().lower()
            for malo in ("cambió el nan", "cambió el inf", "cambió el -inf", "cambió el 100.00 %",
                         "cambió el 100,00 %"):
                if malo in low:
                    _mal("con fracción NaN/Infinity/True la página dice %r" % malo)
        # version_dir que es un archivo / inexistente
        for nombre, vd in [("archivo", archivo), ("inexistente", os.path.join(raiz, "no hay versión"))]:
            _seguro("armar_pagina(version_dir %s)" % nombre, al.armar_pagina,
                    destino=os.path.join(raiz, "vd_%s.html" % nombre), version_dir=vd, sw_dir=sw,
                    aprobadas_dir=apro, version="26.3")
        traza("  armar_pagina: sin versión, NaN, carpetas que no son")

        # destino=None: escribe en algún lado y devuelve la ruta (se borra si no estaba antes)
        try:
            ruta = al.armar_pagina(destino=None, version_dir=ver, sw_dir=sw, aprobadas_dir=apro, version="26.3")
            if not ruta or not os.path.isfile(ruta):
                _mal("armar_pagina(destino=None) no escribió nada: %r" % (ruta,))
            elif not os.path.normcase(ruta).startswith(os.path.normcase(raiz)):
                pagina_omision = ruta
        except Exception as e:  # noqa: BLE001
            _mal("armar_pagina(destino=None) se cayó: %s: %s" % (type(e).__name__, e))

        # ---------- carpeta_version ----------
        base = _seguro("carpeta_version('1.1.4')", al.carpeta_version, "1.1.4")
        if base is not _CAYO:
            padre = os.path.normcase(os.path.normpath(os.path.dirname(os.path.normpath(base))))
            existian = {}
            if os.path.isdir(padre):
                for n in os.listdir(padre):
                    existian[os.path.normcase(os.path.join(padre, n))] = True
            if not padre.replace("\\", "/").lower().endswith("freeworks/album"):
                _mal("carpeta_version('1.1.4') = %r no está en FreeWorks/album" % base)
            for v in ("../..", "..", ".", "<b>", "a/b", "a\\b", "C:\\Windows", "26.3 rc1?*|:\"", "", "   ",
                      "../../../../Windows/System32", "\u00f1and\u00fa 26.3", "x" * 500):
                c = _seguro("carpeta_version(%r)" % v, al.carpeta_version, v)
                if c is _CAYO:
                    continue
                cn = os.path.normcase(os.path.normpath(c))
                if os.path.dirname(cn) != padre:
                    _mal("carpeta_version(%r) = %r: no es hija directa de la carpeta del álbum" % (v, c))
                hoja = os.path.basename(cn)
                if hoja in ("", ".", "..") or any(ch in hoja for ch in '<>:"/\\|?*'):
                    _mal("carpeta_version(%r) da un nombre de carpeta inválido: %r" % (v, hoja))
                if len(hoja) > 200:
                    _mal("carpeta_version(%r) da un nombre de %d caracteres" % (v[:20], len(hoja)))
                if not existian.get(cn) and os.path.isdir(c) and not os.listdir(c):
                    base_creada.append(c)  # la creó carpeta_version: se borra al final (vacía)
        traza("  carpeta_version")

        # ---------- modo_prueba.summarize(album=...) ----------
        cc._register_base()
        mp.install()
        resu = {"prueba_safe_ops": {"ok": True}}
        for nombre, alb in [("lista", [1, 2]), ("texto", "álbum"), ("número", 3), ("None", None)]:
            data = _seguro("summarize(album=%s)" % nombre, mp.summarize, resu, album=alb)
            if data is _CAYO:
                continue
            if data.get("album", "FALTA") is not None:
                _mal("summarize(album=%s) guarda %r, se esperaba None" % (nombre, data.get("album")))
            txt = _seguro("summary_text(album=%s)" % nombre, mp.summary_text, data)
            if txt is not _CAYO and "Capturas del álbum" in txt:
                _mal("summary_text sin álbum (album=%s) dice 'Capturas del álbum'" % nombre)
        alb = al.resumen(ver)
        data = _seguro("summarize(album=resumen)", mp.summarize, resu, album=alb)
        if data is not _CAYO:
            if data.get("album") != alb:
                _mal("summarize no guarda el álbum: %r" % (data.get("album"),))
            txt = _seguro("summary_text(album=resumen)", mp.summary_text, data)
            if txt is not _CAYO:
                if "Capturas del álbum" not in txt:
                    _mal("summary_text con álbum no dice 'Capturas del álbum'")
                try:
                    json.dumps(data)
                except Exception as e:  # noqa: BLE001
                    _mal("lo que da summarize con álbum no se puede guardar como JSON: %s" % e)
        # un álbum guardado y vuelto a leer mal (lo que puede quedar en disco): summary_text no se cae
        for nombre, alb in [("tipos raros", {"carpeta": 5, "sacadas": "x", "cambiadas": None, "sin_sacar": 7}),
                            ("vacío", {}),
                            ("claves raras", {"cambiadas": ["<b>", None, 3], "sin_sacar": [None],
                                              "sacadas": float("nan"), "carpeta": None})]:
            data = _seguro("summarize(album=%s)" % nombre, mp.summarize, resu, album=alb)
            if data is not _CAYO:
                _seguro("summary_text(album=%s)" % nombre, mp.summary_text, data)
        traza("  modo_prueba.summarize")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
        for c in base_creada:
            try:
                os.rmdir(c)
            except OSError:
                pass
        if pagina_omision and os.path.isfile(pagina_omision):
            traza("  (página por omisión quedó en %s; no se borra: puede ser la del usuario)" % pagina_omision)

    if FALLAS:
        raise AssertionError("%d fallas:\n- " % len(FALLAS) + "\n- ".join(FALLAS))
    traza("  todo bien")


from _base import ejecutar  # noqa: E402

ejecutar(globals())
