#!/usr/bin/env python3
"""Servidor local que expone lo que está sonando en Spotify (app de escritorio, macOS o Linux).

Uso:  python3 server.py   ->  abrir http://localhost:8765
"""
import json
import platform
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8765
HERE = Path(__file__).parent
SEP = "|||"
PLAYER = "spotify"  # Linux: el nombre MPRIS del reproductor (org.mpris.MediaPlayer2.<PLAYER>)
# Los archivos que la página puede pedir, además de sí misma.
STATIC = {
    "/cutback-mark.svg": "image/svg+xml",
    "/fonts/inter-latin.woff2": "font/woff2",
    "/fonts/inter-latin-ext.woff2": "font/woff2",
    "/fonts/rubik-italic-latin.woff2": "font/woff2",
    "/fonts/rubik-italic-latin-ext.woff2": "font/woff2",
}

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


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/now"):
            body = json.dumps(now_playing()).encode()
            ctype = "application/json"
        elif self.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            ctype = "text/html; charset=utf-8"
        elif self.path in STATIC:
            body = (HERE / self.path.lstrip("/")).read_bytes()
            ctype = STATIC[self.path]
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Abrí http://localhost:{PORT} en el monitor extra (F11 / Ctrl+Cmd+F para pantalla completa)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
