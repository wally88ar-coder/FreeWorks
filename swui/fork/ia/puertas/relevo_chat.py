# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileCopyrightText: 2026 wally88ar-coder
"""
Relevo del puente IA para el chat de la app de Claude (Proyectos y conversaciones comunes).

El chat de la app solo arranca servidores MCP "locales": un programa que habla por la entrada y
la salida estándar (stdio). El puente de FreeWorks, en cambio, es un servidor HTTP que vive adentro
de FreeCAD (http://127.0.0.1:47115/mcp, con clave). Este archivo es el pasamanos entre los dos: la
app lo arranca con el Python que trae FreeCAD (no con FreeCAD) y él pasa cada mensaje al puente y
devuelve la respuesta tal cual.

Corre FUERA de FreeCAD: no importa FreeCAD ni el paquete swui (su __init__ importa FreeCAD); solo la
biblioteca estándar y, por ruta de archivo, `terceros/mcp_protocol.py` (también solo biblioteca
estándar) para copiar a los encabezados HTTP lo que el protocolo MCP 2026-07-28 pide.

Qué tiene que pasar:
- Con FreeCAD abierto y el Puente IA tildado, el chat ve y usa las mismas herramientas que Claude Code.
- Con FreeCAD cerrado o el puente apagado, el chat no se rompe: el saludo y la lista de herramientas
  salen de la última vez que se conectó (archivo `relevo_cache.json` al lado de la clave) y cada
  herramienta contesta en castellano qué hacer. Cerrar y reabrir FreeCAD no obliga a reiniciar la app.
- La clave no va en la configuración de la app: se lee de `clave.txt` en cada pedido (si se cambia
  desde FreeWorks > IA > Conectar la IA, sigue funcionando sin tocar nada).

Uso (lo arma FreeWorks > IA > Conectar la IA):
    <FreeCAD>/bin/python.exe -I relevo_chat.py --url http://127.0.0.1:47115/mcp --clave <ruta de clave.txt>
"""

import argparse
import http.client
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HTTP_TIMEOUT = 300  # s: la herramienta más larga del puente tiene 180 s de tope
# s: con el puente caído y una lista vacía entregada, cada cuánto mirar si volvió (la prueba lo acorta)
POLL_S = float(os.environ.get("FREEWORKS_RELEVO_SONDEO", "10"))
CACHED_METHODS = ("initialize", "tools/list", "server/discover")
EXIT_WAIT_S = 30  # s: al cerrarse la entrada, cuánto esperar los pedidos en curso

APAGADO = ("FreeWorks no responde: FreeCAD está cerrado o el Puente IA está apagado. Pídale al usuario "
           "que abra FreeCAD y tilde FreeWorks > IA > Puente IA, y después vuelva a intentar.")
CLAVE_MAL = ("FreeWorks rechazó la clave. Pídale al usuario que abra FreeWorks > IA > Conectar la IA y "
             "copie de nuevo la configuración para el chat (la clave está en %s).")

# Códigos de error de JSON-RPC (los mismos que terceros/mcp_protocol.py)
INTERNAL_ERROR = -32603
PARSE_ERROR = -32700


def _load_protocol():
    """`terceros/mcp_protocol.py` por ruta de archivo (importarlo como paquete traería FreeCAD)."""
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(os.path.dirname(here), "terceros", "mcp_protocol.py")
    spec = importlib.util.spec_from_file_location("freeworks_mcp_protocol", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


protocol = _load_protocol()


RELAY_INFO = {"name": "FreeWorks", "version": "relevo"}


class Unreachable(Exception):
    """El puente no contesta (FreeCAD cerrado, puente apagado, otro programa en el puerto)."""


class BadKey(Exception):
    """El puente contestó 401: la clave no coincide."""


class Relay:
    def __init__(self, url, key_path, out=None):
        self.url = url
        self.key_path = key_path
        self.cache_path = os.path.join(os.path.dirname(os.path.abspath(key_path)), "relevo_cache.json")
        self.out = out if out is not None else sys.stdout.buffer
        self._write_lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self._waiting = threading.Event()  # se entregó una lista de respaldo: avisar cuando vuelva
        # Sin proxy: el puente está en esta PC. urllib usaría el proxy de Windows o HTTP_PROXY también
        # para 127.0.0.1 (la excepción "<local>" no cubre una dirección con números) y nunca llegaría.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # --- salida ------------------------------------------------------------------------------

    def write(self, msg):
        # ensure_ascii: un carácter suelto que no se puede escribir en UTF-8 no deja un pedido sin respuesta
        data = json.dumps(msg, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n"
        with self._write_lock:
            self.out.write(data)
            self.out.flush()

    # --- puente ------------------------------------------------------------------------------

    def _key(self):
        try:
            with open(self.key_path, encoding="utf-8-sig") as fh:  # por si se guardó con el Bloc de notas
                return fh.read().strip()
        except (OSError, UnicodeDecodeError):
            return ""

    def _headers(self, msg):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "Authorization": "Bearer %s" % self._key()}
        if protocol.is_modern_request(msg):  # 2026-07-28: el cuerpo se repite en los encabezados
            version = protocol.request_protocol_version(msg)
            if version is not None:
                headers[protocol.HEADER_PROTOCOL_VERSION] = str(version)
            headers[protocol.HEADER_METHOD] = str(msg.get("method", ""))
            if msg.get("method") == "tools/call":
                name = protocol.encode_header_value((msg.get("params") or {}).get("name"))
                if name is not None:
                    headers[protocol.HEADER_NAME] = name
        return headers

    def post(self, msg, timeout=HTTP_TIMEOUT):
        """Manda un mensaje al puente. Devuelve el JSON de la respuesta, o None (notificación)."""
        body = json.dumps(msg, ensure_ascii=True).encode("ascii")
        req = urllib.request.Request(self.url, data=body, headers=self._headers(msg), method="POST")
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                kind = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:  # 4xx / 5xx: el puente contestó
            if exc.code == 401:
                raise BadKey() from None
            raw = exc.read()
            kind = exc.headers.get("Content-Type", "") if exc.headers else ""
            if not raw:
                raise Unreachable("HTTP %d sin respuesta" % exc.code) from None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            raise Unreachable(str(exc)) from None  # conexión rechazada, tiempo agotado, algo que no es HTTP
        if not raw.strip():
            return None
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise Unreachable("respuesta que no es UTF-8 en %s" % self.url) from None
        if "text/event-stream" in kind:  # por si algún día contesta como flujo: el último "data:"
            datas = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
            text = datas[-1] if datas else ""
        try:
            return json.loads(text)
        except ValueError:
            raise Unreachable("respuesta que no es JSON en %s" % self.url) from None

    # --- copia de la última respuesta buena -------------------------------------------------

    @staticmethod
    def _cache_key(msg):
        era = "moderna" if protocol.is_modern_request(msg) else "anterior"
        key = "%s|%s" % (msg.get("method"), era)
        if msg.get("method") == "initialize":
            key += "|%s" % (msg.get("params") or {}).get("protocolVersion")
        return key

    def _read_cache(self):
        try:
            with open(self.cache_path, encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _remember(self, msg, response):
        if msg.get("method") not in CACHED_METHODS or not isinstance(response, dict) or "result" not in response:
            return
        if (msg.get("params") or {}).get("cursor"):  # solo la primera página de herramientas
            return
        with self._cache_lock:
            data = self._read_cache()
            data[self._cache_key(msg)] = response["result"]
            tmp = None
            try:  # archivo temporal propio: dos relevos a la vez no se pisan
                fd, tmp = tempfile.mkstemp(prefix="relevo_cache_", suffix=".tmp",
                                           dir=os.path.dirname(self.cache_path))
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, ensure_ascii=True)
                os.replace(tmp, self.cache_path)
                tmp = None
            except (OSError, ValueError):
                pass  # sin copia el relevo igual funciona; solo pierde el respaldo
            finally:
                if tmp is not None:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass

    def _fallback(self, msg, reason):
        """Respuesta con el puente caído (o con la clave rechazada): la copia guardada, un saludo
        mínimo o el aviso. El saludo y la lista nunca dan error: si no, la app marca el servidor como
        roto y el aviso no le llega a la IA."""
        msg_id, method = msg.get("id"), msg.get("method")
        modern = protocol.is_modern_request(msg)
        text = CLAVE_MAL % self.key_path if reason == "clave" else APAGADO
        if method in CACHED_METHODS:
            with self._cache_lock:
                cached = self._read_cache().get(self._cache_key(msg))
            if cached is not None:
                if method == "tools/list":
                    self._waiting.set()  # puede ser vieja: avisar cuando el puente vuelva
                return protocol.make_response(msg_id, cached)
        if method == "initialize":  # saludo mínimo: la app no marca el servidor como roto
            asked = (msg.get("params") or {}).get("protocolVersion")
            version = asked if asked in protocol.LEGACY_VERSIONS else protocol.LATEST_LEGACY_VERSION
            return protocol.make_response(msg_id, {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": True}},
                "serverInfo": RELAY_INFO,
                "instructions": "Al conectar: " + text})
        if method == "tools/list":
            self._waiting.set()
            if modern:
                return protocol.make_response(msg_id, protocol.modern_result({"tools": []}, RELAY_INFO))
            return protocol.make_response(msg_id, {"tools": []})
        if method == "ping" and not modern:
            return protocol.make_response(msg_id, {})
        return protocol.make_error(msg_id, INTERNAL_ERROR, text)

    # --- un mensaje --------------------------------------------------------------------------

    def handle(self, msg):
        """Atiende un mensaje del chat. Devuelve la respuesta (o None si era una notificación)."""
        is_request = "id" in msg and msg.get("method") is not None
        try:
            response = self.post(msg)
        except BadKey:
            return self._fallback(msg, "clave") if is_request else None
        except Unreachable:
            return self._fallback(msg, "apagado") if is_request else None
        if not is_request:
            return None
        if response is None:
            return protocol.make_error(msg.get("id"), INTERNAL_ERROR, "El puente no devolvió respuesta")
        if msg.get("method") == "initialize":  # el relevo sí avisa cuando cambia la lista (ver _watch)
            tools = ((response.get("result") or {}).get("capabilities") or {}).get("tools")
            if isinstance(tools, dict):
                tools["listChanged"] = True
        self._remember(msg, response)
        return response

    def _answer(self, msg):
        try:
            response = self.handle(msg)
        except Exception as exc:  # nunca dejar al chat sin respuesta
            response = protocol.make_error(msg.get("id"), INTERNAL_ERROR, "Relevo de FreeWorks: %s" % exc)
            if "id" not in msg:
                response = None
        if response is not None:
            try:
                self.write(response)
            except (OSError, ValueError):
                pass  # la app cerró la salida: no hay a quién contestar

    # --- volver a avisar cuando el puente aparece -------------------------------------------

    def _watch(self, stop):
        """Si se entregó una lista vacía, mirar cada POLL_S si el puente volvió y avisar al chat."""
        while not stop.wait(POLL_S):
            if not self._waiting.is_set():
                continue
            probe = {"jsonrpc": "2.0", "id": "relevo-ping", "method": "ping"}
            try:
                self.post(probe, timeout=5)
                self._waiting.clear()
                self.write({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"})
            except Exception:  # sigue mirando pase lo que pase (puente caído, clave, salida cerrada)
                continue

    # --- bucle principal ---------------------------------------------------------------------

    def run(self, stdin=None):
        stdin = stdin if stdin is not None else sys.stdin.buffer
        stop = threading.Event()
        threading.Thread(target=self._watch, args=(stop,), daemon=True).start()
        workers = []
        try:
            for raw in stdin:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    self.write(protocol.make_error(None, PARSE_ERROR, "Parse error"))
                    continue
                if not isinstance(msg, dict):
                    self.write(protocol.make_error(None, -32600, "Se esperaba un solo mensaje JSON-RPC"))
                    continue
                # uno por hilo: un pedido largo no frena un ping ni otro pedido
                worker = threading.Thread(target=self._answer, args=(msg,), daemon=True)
                worker.start()
                workers = [w for w in workers if w.is_alive()] + [worker]
        finally:
            stop.set()
            end = time.time() + EXIT_WAIT_S  # entrada cerrada: contestar lo que quedó en curso
            for worker in workers:
                worker.join(max(0.0, end - time.time()))


def default_key_path():
    """<datos de usuario de FreeCAD>/FreeWorks-IA/clave.txt, contando desde este archivo
    (<datos>/Mod/<addon>/swui/fork/ia/puertas/relevo_chat.py)."""
    here = os.path.dirname(os.path.abspath(__file__))
    data = here
    for _ in range(6):
        data = os.path.dirname(data)
    return os.path.join(data, "FreeWorks-IA", "clave.txt")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Relevo stdio -> puente IA de FreeWorks")
    parser.add_argument("--url", default="http://127.0.0.1:47115/mcp")
    parser.add_argument("--clave", default=None, help="ruta de clave.txt")
    args = parser.parse_args(argv)
    Relay(args.url, args.clave or default_key_path()).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
