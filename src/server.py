"""HTTP server for "Would You Ship It?"  Run: python src/server.py   then open http://localhost:8111

Environment variables (all optional):
  WYSI_ENV    production (default, real players) or development (simulated/testing)
  WYSI_MODE   live (default) or aa  (A/A smoke run: every arm is shown the same banner_only view)
  PORT        8111 (reserved for this project)
  HOST        127.0.0.1 (default, local only); 0.0.0.0 to listen on all interfaces (the Dockerfile sets it)
  FLAGSMITH_ENV_KEY  override the environment key stored in .state.json
Query modes in the browser:  ?internal=1  (no exposure, no events)   ?preview=<view>  (shows one view, no events)
  Both use a separate visitor id (pv-...) and only lower N; WYSI_ALLOW_INTERNAL=0 switches them off on a public server.
"""
import json
import mimetypes
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import game  # noqa: E402
import results  # noqa: E402

WEB = os.path.join(HERE, "web")
G = None


def make_game():
    env_name = os.environ.get("WYSI_ENV", "production")
    mode = os.environ.get("WYSI_MODE", "live")
    key = os.environ.get("FLAGSMITH_ENV_KEY")
    if not key:
        try:
            key = results.env_config(env_name)[0]["env_key"]
        except Exception as e:
            print("warning: no Flagsmith environment key (%s). Running in fallback: control view, no tracking." % e)
    return game.Game(key, mode=mode, env_name=env_name)


class Handler(BaseHTTPRequestHandler):
    server_version = "wysi/1.0"

    def log_message(self, fmt, *args):  # quiet, and never log visitor ids
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _server_error(self):
        """Details go to the server log only; the caller gets a generic message."""
        traceback.print_exc(file=sys.stderr)
        return self._json(500, {"error": "internal error"})

    def _body(self):
        """Parsed JSON object. Anything else is a 400 with a fixed message (no parser text is echoed back)."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("bad request")
        if n < 0 or n > 10_000:
            raise ValueError("body too large")
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, UnicodeDecodeError):
            raise ValueError("body must be a JSON object")
        if not isinstance(body, dict):
            raise ValueError("body must be a JSON object")
        return body

    def _static(self, rel):
        rel = {"/": "index.html", "/results": "results.html"}.get(rel, rel.lstrip("/"))
        path = os.path.normpath(os.path.join(WEB, rel))
        if not path.startswith(WEB + os.sep) or not os.path.isfile(path):
            return self._json(404, {"error": "not found"})
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(path)[0] or "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/api/health":
                return self._json(200, G.health())
            if u.path == "/api/round":
                r = G.next_round(q.get("visitor_id", [""])[0])
                return self._json(200, {"done": r is None, "card": r})
            if u.path == "/api/results":
                return self._json(200, results.read(G.env_name, G.stats()))
            return self._static(u.path)
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        except Exception:
            return self._server_error()

    def do_POST(self):
        u = urlparse(self.path)
        try:
            b = self._body()
            if u.path == "/api/assign":
                return self._json(200, G.assign(b.get("visitor_id", ""), internal=bool(b.get("internal")),
                                                preview=b.get("preview")))
            if u.path == "/api/decide":
                # decision time is measured here from when the card was served; a client-sent value is ignored
                return self._json(200, G.decide(b.get("visitor_id", ""), b.get("choice")))
            return self._json(404, {"error": "not found"})
        except (ValueError, LookupError) as e:
            return self._json(400, {"error": str(e)})
        except Exception:
            return self._server_error()


def main():
    global G
    G = make_game()
    port = int(os.environ.get("PORT", "8111"))
    print("Would You Ship It on http://localhost:%d  env=%s mode=%s flagsmith=%s"
          % (port, G.env_name, G.mode, "on" if G.sdk else "OFF (fallback)"))
    # Local by default; the container image sets HOST=0.0.0.0, a public deployment must opt in the same way.
    ThreadingHTTPServer((os.environ.get("HOST", "127.0.0.1"), port), Handler).serve_forever()


if __name__ == "__main__":
    main()
