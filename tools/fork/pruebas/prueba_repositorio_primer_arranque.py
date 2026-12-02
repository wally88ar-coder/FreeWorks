# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
QUE = """Instalador con un clic (01/12): FreeWorks agrega solo su repositorio (rama release) a los Repositorios
personalizados del Administrador de complementos, para que avise las versiones nuevas:
- con FreeWorks en Mod/FreeWorks y la lista vacía, queda "url release";
- lo que ya había en la lista queda igual y en su orden; el de FreeWorks va al final;
- si ya estaba (con otra rama, con "/" o ".git" al final, con otras mayúsculas) no se toca;
- una sola vez por configuración: si el usuario lo saca después, no vuelve;
- una copia de desarrollo (otra carpeta, como LikeSolidWorks-UI) no lo agrega ni se marca hecho;
- el formato es el que lee el Administrador de FreeCAD 1.1.4 (url, espacio, rama; un renglón cada uno).
Con grupos de parámetros propios: nunca la configuración del usuario."""

import os  # noqa: E402


class Grupo:
    """Grupo de parámetros falso (lo mínimo de ParamGet que usa first_run)."""

    def __init__(self, **valores):
        self.v = dict(valores)

    def GetBool(self, k, d=False):
        return self.v.get(k, d)

    def SetBool(self, k, x):
        self.v[k] = bool(x)

    def GetString(self, k, d=""):
        return self.v.get(k, d)

    def SetString(self, k, x):
        self.v[k] = x


def leer_como_el_administrador(texto):
    """Copia de addonmanager_workers_startup._get_custom_addons (FreeCAD 1.1.4): url y rama de cada renglón."""
    res = []
    for addon in texto.split("\n"):
        if " " in addon:
            a = addon.split(" ")
            res.append((a[0], a[1]))
        elif addon:
            res.append((addon, "master"))
    return res


def prueba():
    from swui.fork import first_run as fr

    mod = os.path.join("C:\\", "Usuarios", "x", "FreeCAD", "v1-1", "Mod")
    bien = os.path.join(mod, "FreeWorks")
    desarrollo = os.path.join(mod, "LikeSolidWorks-UI")
    assert fr.installed_as_addon(bien, mod)
    assert fr.installed_as_addon(bien.upper() + os.sep, mod), "mayúsculas o barra final"
    assert not fr.installed_as_addon(desarrollo, mod)
    assert not fr.installed_as_addon(os.path.join("D:\\", "otro", "FreeWorks"), mod)

    # lista vacía
    own, add = Grupo(), Grupo()
    assert fr.apply_repository(bien, mod, own, add) is True
    assert leer_como_el_administrador(add.v[fr.CUSTOM_REPOS]) == [(fr.REPO_URL, "release")], add.v
    # una sola vez: el usuario lo saca y no vuelve
    add.v[fr.CUSTOM_REPOS] = ""
    assert fr.apply_repository(bien, mod, own, add) is False and add.v[fr.CUSTOM_REPOS] == ""

    # lo que había queda igual; el de FreeWorks al final
    otros = "https://github.com/alguien/Otro main\nhttps://github.com/alguien/Sin_rama"
    own, add = Grupo(), Grupo(**{fr.CUSTOM_REPOS: otros})
    assert fr.apply_repository(bien, mod, own, add) is True
    assert leer_como_el_administrador(add.v[fr.CUSTOM_REPOS]) == [
        ("https://github.com/alguien/Otro", "main"), ("https://github.com/alguien/Sin_rama", "master"),
        (fr.REPO_URL, "release")], add.v

    # ya estaba, escrito de otra forma: no se toca
    for ya in ("https://github.com/wally88ar-coder/FreeWorks master",
               "https://github.com/wally88ar-coder/FreeWorks/",
               "https://github.com/Wally88ar-coder/freeworks.git release"):
        own, add = Grupo(), Grupo(**{fr.CUSTOM_REPOS: ya})
        assert fr.apply_repository(bien, mod, own, add) is False, ya
        assert add.v[fr.CUSTOM_REPOS] == ya, ya

    # copia de desarrollo: nada, y no queda marcado (si después se instala bien, se agrega)
    own, add = Grupo(), Grupo()
    assert fr.apply_repository(desarrollo, mod, own, add) is False
    assert fr.CUSTOM_REPOS not in add.v and fr.REPO_DONE not in own.v
    assert fr.apply_repository(bien, mod, own, add) is True

    # revisión del 01/12: casos raros, juzgados como los LEE el Administrador (no como "deberían" leerse)
    nuestro = "%s release" % fr.REPO_URL
    casos = {
        # ya presente entre otros, con el "\n" final que deja el Administrador al guardar (save_model)
        "https://github.com/a/B main\n%s\nhttps://github.com/c/D dev\n" % nuestro: None,
        # con saltos de Windows
        "https://github.com/a/B main\r\n%s\r\n" % nuestro: None,
        # renglones vacíos en el medio: se conservan; el nuestro al final
        "https://github.com/a/B main\n\nhttps://github.com/c/D\n":
            "https://github.com/a/B main\n\nhttps://github.com/c/D\n" + nuestro,
        # ".GIT" en mayúsculas: el Administrador no lo corta y lo lee como otro complemento -> se agrega el bueno
        fr.REPO_URL + ".GIT": fr.REPO_URL + ".GIT\n" + nuestro,
        # tabulador: el Administrador lee una URL rota -> se agrega el bueno
        fr.REPO_URL + "\trelease": fr.REPO_URL + "\trelease\n" + nuestro,
        # espacio adelante: el Administrador lee una URL vacía y lo ignora -> se agrega el bueno
        " " + nuestro: " " + nuestro + "\n" + nuestro,
        # sin nada, o solo renglones vacíos
        "": nuestro,
        "\n\n": nuestro,
    }
    for antes, despues in casos.items():
        r = fr.merge_repository(antes)
        assert r == despues, (antes, r)
        if r is not None:
            urls = [u for u, _ in leer_como_el_administrador(r)]
            assert urls.count(fr.REPO_URL) == 1, (antes, urls)

    # el camino real (sin argumentos): la carpeta del paquete sale de __file__; acá corre la copia de desarrollo
    import swui
    paquete = os.path.dirname(os.path.dirname(os.path.abspath(swui.__file__)))
    assert os.path.isfile(os.path.join(paquete, "package.xml")), paquete
    assert fr.installed_as_addon() == (os.path.basename(paquete) == fr.INSTALLED_NAME), paquete

    # un error en el repositorio no frena el resto del primer arranque
    from swui.fork import always_swui
    viejos = fr.apply_repository, always_swui.enabled
    try:
        def rompe(*a, **k):
            raise RuntimeError("roto a propósito")
        fr.apply_repository = rompe
        always_swui.enabled = lambda: False  # así apply no toca ninguna preferencia de verdad
        assert fr.apply() == []
    finally:
        fr.apply_repository, always_swui.enabled = viejos


from _base import ejecutar  # noqa: E402
ejecutar(globals())
