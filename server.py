#!/usr/bin/env python3
"""Servidor local que expone lo que está sonando en Spotify (app de escritorio macOS).

Uso:  python3 server.py   ->  abrir http://localhost:8765
"""
import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8765
HERE = Path(__file__).parent
SEP = "|||"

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


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/now"):
            body = json.dumps(now_playing()).encode()
            ctype = "application/json"
        elif self.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            ctype = "text/html; charset=utf-8"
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
