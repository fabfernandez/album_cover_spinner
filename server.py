#!/usr/bin/env python3
"""Servidor local del Album Cover Spinner.

Expone lo que está sonando en Spotify (app de escritorio, macOS o Linux), sirve
la pantalla (/) y el control (/control), y guarda lo que el control decide
mostrar: el video de fondo y la placa.

Uso:  python3 server.py   ->  pantalla en http://localhost:8765, control en /control
"""
import json
import math
import os
import platform
import re
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

PORT = 8765
HERE = Path(__file__).parent
SEP = "|||"
PLAYER = "spotify"  # Linux: el nombre MPRIS del reproductor (org.mpris.MediaPlayer2.<PLAYER>)

PAGES = {"/": "index.html", "/index.html": "index.html", "/control": "control.html"}
# Los archivos fijos que las páginas pueden pedir.
STATIC = {
    "/cutback-wordmark.svg": "image/svg+xml",
    "/fonts/fonts.css": "text/css; charset=utf-8",
    "/fonts/inter-latin.woff2": "font/woff2",
    "/fonts/inter-latin-ext.woff2": "font/woff2",
    "/fonts/rubik-italic-latin.woff2": "font/woff2",
    "/fonts/rubik-italic-latin-ext.woff2": "font/woff2",
}
# Las carpetas de medios y las extensiones que se aceptan en cada una.
MEDIA = {
    "videos": {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"},
    "sounds": {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4"},
}
PLACAS_FILE = HERE / "placas.json"

# Lo que el control eligió mostrar. `boot` cambia en cada arranque, así la
# pantalla se da cuenta de que el servidor se reinició y vuelve a aplicar todo.
# El fondo es un archivo de videos/ (`video`) o un video de YouTube (`youtube`), nunca
# los dos. `bgStatus` es lo que la pantalla cuenta del video de YouTube: si arrancó o falló.
# `seek` es el salto que pidió el control: `n` sube con cada pedido, así la pantalla
# distingue uno nuevo de uno que ya aplicó.
STATE = {"boot": uuid.uuid4().hex[:8], "rev": 0, "video": None, "youtube": None,
         "bgStatus": None, "placa": None, "info": True, "seek": {"t": 0.0, "n": 0}}
STATE_LOCK = threading.Lock()
# Por dónde va el video de fondo, según la pantalla (lo manda una vez por segundo).
# Va aparte del estado: no es una decisión del control y no tiene que subir `rev`.
PROGRESS = {"key": "", "t": 0.0, "d": 0.0, "at": 0.0}

APPLESCRIPT = f'''
if application "Spotify" is running then
  tell application "Spotify"
    set pState to player state as string
    if pState is "stopped" then return "stopped"
    set t to current track
    return pState & "{SEP}" & (name of t) & "{SEP}" & (artist of t) & "{SEP}" & (album of t) & "{SEP}" & (artwork url of t) & "{SEP}" & (id of t)
  end tell
else
  return "closed"
end if
'''


def now_playing():
    if platform.system() == "Linux":
        return now_playing_linux()
    return now_playing_mac()


def now_playing_mac():
    try:
        out = subprocess.run(
            ["osascript", "-e", APPLESCRIPT],
            capture_output=True, text=True, timeout=3,
        ).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return {"state": "error", "error": str(e)}
    parts = out.split(SEP)
    if len(parts) < 6:
        return {"state": out or "error"}
    state, name, artist, album, art, tid = parts[:6]
    return {"state": state, "name": name, "artist": artist,
            "album": album, "artwork": art, "id": tid}


MPRIS_STATES = {"Playing": "playing", "Paused": "paused", "Stopped": "stopped"}


def now_playing_linux():
    """En Linux, Spotify publica lo que suena por MPRIS (D-Bus). Se lee con
    busctl, que viene con systemd: no hace falta instalar nada."""
    try:
        res = subprocess.run(
            ["busctl", "--user", "--json=short", "call",
             f"org.mpris.MediaPlayer2.{PLAYER}", "/org/mpris/MediaPlayer2",
             "org.freedesktop.DBus.Properties", "GetAll",
             "s", "org.mpris.MediaPlayer2.Player"],
            capture_output=True, text=True, timeout=3,
        )
    except Exception as e:  # noqa: BLE001
        return {"state": "error", "error": str(e)}
    if res.returncode != 0:
        # Con Spotify cerrado, su nombre no está en el bus.
        if "ServiceUnknown" in res.stderr or "not provided" in res.stderr:
            return {"state": "closed"}
        return {"state": "error", "error": res.stderr.strip()}
    try:
        props = json.loads(res.stdout)["data"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        return {"state": "error", "error": "respuesta de D-Bus inesperada"}
    return parse_mpris(props)


def parse_mpris(props):
    status = (props.get("PlaybackStatus") or {}).get("data")
    state = MPRIS_STATES.get(status, "error")
    if state == "stopped":
        return {"state": "stopped"}
    meta = {k: (v or {}).get("data")
            for k, v in ((props.get("Metadata") or {}).get("data") or {}).items()}
    tid = meta.get("mpris:trackid")
    if not tid:
        return {"state": state}
    artist = meta.get("xesam:artist") or ""
    if isinstance(artist, list):
        artist = ", ".join(artist)
    # Versiones viejas de Spotify para Linux mandan la tapa con un host que ya
    # no responde; la misma imagen está en i.scdn.co.
    art = (meta.get("mpris:artUrl") or "").replace(
        "https://open.spotify.com/image/", "https://i.scdn.co/image/")
    return {"state": state, "name": meta.get("xesam:title") or "", "artist": artist,
            "album": meta.get("xesam:album") or "", "artwork": art, "id": tid}


def list_media(kind):
    """Los archivos de videos/ o sounds/ que se pueden usar, por nombre."""
    folder = HERE / kind
    if not folder.is_dir():
        return []
    return sorted(
        (p.name for p in folder.iterdir()
         if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in MEDIA[kind]),
        key=str.lower)


def clean_name(kind, raw):
    """El nombre con el que se guarda un archivo subido, o None si no sirve.
    Se queda con el nombre solo (sin carpetas) y con una extensión aceptada."""
    name = re.sub(r"[^\w .()\-]", "_", Path(raw or "").name).strip(" .")
    if not name or Path(name).suffix.lower() not in MEDIA[kind]:
        return None
    return name[-120:]


def clean_placa(raw):
    if not isinstance(raw, dict):
        return None
    title = str(raw.get("title") or "").strip()[:120]
    sub = str(raw.get("sub") or "").strip()[:200]
    if not title and not sub:
        return None
    return {"title": title, "sub": sub}


YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def parse_youtube(raw):
    """De un link de YouTube (o el id solo) saca el id del video y el segundo
    desde el que arranca (el `t=` del link). None si no es un link de video."""
    raw = str(raw or "").strip()
    if YOUTUBE_ID.match(raw):
        return {"id": raw, "start": 0}
    url = urlparse(raw if "://" in raw else "https://" + raw)
    host = (url.hostname or "").lower()
    for prefix in ("www.", "m.", "music."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    query = parse_qs(url.query)
    parts = url.path.strip("/").split("/")
    vid = None
    if host == "youtu.be":
        vid = parts[0]
    elif host in ("youtube.com", "youtube-nocookie.com"):
        if parts[0] == "watch":
            vid = (query.get("v") or [""])[0]
        elif parts[0] in ("embed", "shorts", "live", "v") and len(parts) > 1:
            vid = parts[1]
    if not vid or not YOUTUBE_ID.match(vid):
        return None
    # t=90, t=90s o t=1m30s
    m = re.match(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$", (query.get("t") or query.get("start") or [""])[0])
    start = 0
    if m:
        start = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
    return {"id": vid, "start": start}


def load_placas():
    try:
        data = json.loads(PLACAS_FILE.read_text(encoding="utf-8"))
        return [p for p in (clean_placa(x) for x in data) if p]
    except (OSError, ValueError, TypeError):
        return []


def update_state(patch):
    """Aplica al estado lo que mandó el control. Devuelve el error, o None."""
    if not isinstance(patch, dict):
        return "se esperaba un objeto"
    with STATE_LOCK:
        if "video" in patch:
            video = patch["video"]
            if video is not None and video not in list_media("videos"):
                return "ese video no está en la carpeta videos/"
            STATE["video"] = video
            STATE["youtube"] = STATE["bgStatus"] = None
        if "youtube" in patch:
            youtube = None
            if patch["youtube"] is not None:
                youtube = parse_youtube(patch["youtube"])
                if not youtube:
                    return "ese link no es de un video de YouTube"
                STATE["video"] = None
            STATE["youtube"] = youtube
            STATE["bgStatus"] = None
        if "bgStatus" in patch:
            status = patch["bgStatus"]
            if not isinstance(status, dict) or status.get("status") not in ("playing", "error"):
                return "estado del fondo inválido"
            if not STATE["youtube"] or status.get("id") != STATE["youtube"]["id"]:
                return "ese video ya no está de fondo"
            STATE["bgStatus"] = {"status": status["status"], "code": int(status.get("code") or 0)}
        if "placa" in patch:
            STATE["placa"] = clean_placa(patch["placa"])
        if "info" in patch:
            STATE["info"] = bool(patch["info"])
        if "seek" in patch:
            t = as_seconds(patch["seek"])
            if t is None:
                return "posición inválida"
            STATE["seek"] = {"t": t, "n": STATE["seek"]["n"] + 1}
        STATE["rev"] += 1
    return None


def as_seconds(raw):
    """Un número de segundos válido (finito y no negativo), o None."""
    try:
        t = float(raw)
    except (TypeError, ValueError):
        return None
    return t if math.isfinite(t) and t >= 0 else None


def update_progress(data):
    if not isinstance(data, dict):
        return "se esperaba un objeto"
    t, d = as_seconds(data.get("t")), as_seconds(data.get("d"))
    if t is None or d is None:
        return "posición inválida"
    with STATE_LOCK:
        PROGRESS.update(key=str(data.get("key") or "")[:200], t=t, d=d, at=time.time())
    return None


def state_copy():
    """El estado, más por dónde va el video y hace cuánto lo contó la pantalla."""
    with STATE_LOCK:
        progress = {"key": PROGRESS["key"], "t": PROGRESS["t"], "d": PROGRESS["d"],
                    "age": round(time.time() - PROGRESS["at"], 1)}
        return dict(STATE, progress=progress)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/now":
            return self.send_json(now_playing())
        if path == "/state":
            return self.send_json(state_copy())
        if path == "/library":
            return self.send_json({kind: list_media(kind) for kind in MEDIA})
        if path == "/placas":
            return self.send_json(load_placas())
        if path in PAGES:
            return self.send_file(HERE / PAGES[path], "text/html; charset=utf-8", cache=False)
        if path in STATIC:
            return self.send_file(HERE / path.lstrip("/"), STATIC[path])
        # /videos/<archivo> y /sounds/<archivo>: sólo lo que está listado en la
        # carpeta, así un nombre con ../ no llega nunca al disco.
        parts = path.strip("/").split("/")
        if len(parts) == 2 and parts[0] in MEDIA and parts[1] in list_media(parts[0]):
            ctype = MEDIA[parts[0]][Path(parts[1]).suffix.lower()]
            return self.send_file(HERE / parts[0] / parts[1], ctype)
        self.send_error(404)

    def do_POST(self):
        if not self.same_origin():
            return self.send_error(403)
        url = urlparse(self.path)
        path = unquote(url.path)
        if path == "/state":
            err = update_state(self.read_json())
            if err:
                return self.send_json({"error": err}, 400)
            return self.send_json(state_copy())
        if path == "/progress":
            err = update_progress(self.read_json())
            if err:
                return self.send_json({"error": err}, 400)
            return self.send_json({})
        if path == "/placas":
            data = self.read_json()
            if not isinstance(data, list):
                return self.send_json({"error": "se esperaba una lista"}, 400)
            placas = [p for p in (clean_placa(x) for x in data[:40]) if p]
            PLACAS_FILE.write_text(
                json.dumps(placas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return self.send_json(placas)
        kind = path[len("/upload/"):] if path.startswith("/upload/") else None
        if kind in MEDIA:
            name = clean_name(kind, (parse_qs(url.query).get("name") or [""])[0])
            if not name:
                formats = ", ".join(sorted(MEDIA[kind]))
                return self.send_json({"error": f"formato no aceptado (va {formats})"}, 400)
            return self.receive_upload(kind, name)
        self.send_error(404)

    def same_origin(self):
        """Un POST sólo vale si sale de las páginas de este servidor: frena a
        cualquier otra web abierta en el navegador que le quiera pegar a localhost."""
        origin = self.headers.get("Origin")
        return not origin or urlparse(origin).netloc == self.headers.get("Host")

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 65536:
                return None
            return json.loads(self.rfile.read(length))
        except ValueError:
            return None

    def receive_upload(self, kind, name):
        """Guarda el cuerpo del POST en la carpeta. Va a un archivo temporal y
        se renombra al final: una subida cortada no deja un video a medias."""
        try:
            left = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            left = 0
        if left <= 0:
            return self.send_json({"error": "el archivo llegó vacío"}, 400)
        folder = HERE / kind
        folder.mkdir(exist_ok=True)
        tmp = folder / f".{name}.part"
        try:
            with open(tmp, "wb") as out:
                while left:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    out.write(chunk)
                    left -= len(chunk)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            return self.send_json({"error": f"no se pudo guardar: {e}"}, 500)
        if left:
            tmp.unlink(missing_ok=True)
            return self.send_json({"error": "la subida se cortó"}, 400)
        os.replace(tmp, folder / name)
        self.send_json({"name": name})

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, ctype, cache=True):
        """Manda un archivo, entero o el pedazo que pida el header Range. Sin
        Range el navegador no puede saltar dentro de un video ni repetirlo."""
        try:
            size = path.stat().st_size
            f = open(path, "rb")
        except OSError:
            return self.send_error(404)
        with f:
            start, end, status = 0, size - 1, 200
            m = re.match(r"bytes=(\d*)-(\d*)$", (self.headers.get("Range") or "").strip())
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                else:  # bytes=-N: los últimos N
                    start = max(size - int(m.group(2)), 0)
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                status = 206
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            if not cache:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(left, 1 << 16))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # el navegador cortó: con video pasa todo el tiempo

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Pantalla: http://localhost:{PORT}   (F para pantalla completa)")
    print(f"Control:  http://localhost:{PORT}/control")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
