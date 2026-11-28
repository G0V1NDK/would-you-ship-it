"""HTTP layer: bad bodies give fixed 400 messages, never a 500 or parser text."""
import json
import os
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import game
import server
from test_game import FakeSDK


def _start():
    d = tempfile.mkdtemp()
    server.G = game.Game("k", db_path=os.path.join(d, "s.db"), sdk=FakeSDK(), env_name="development")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def _post(base, path, raw):
    req = urllib.request.Request(base + path, data=raw, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_non_object_and_broken_json_are_400_with_fixed_text():
    srv, base = _start()
    try:
        for raw in (b"[1,2]", b"null", b"3", b"{not json", b"\xff\xfe"):
            for path in ("/api/assign", "/api/decide"):
                code, body = _post(base, path, raw)
                assert code == 400 and body == {"error": "body must be a JSON object"}, (raw, path, code, body)
    finally:
        srv.shutdown()


def test_valid_assign_still_works_and_health_is_generic():
    srv, base = _start()
    try:
        code, body = _post(base, "/api/assign", json.dumps({"visitor_id": "visitor-9001"}).encode())
        assert code == 200 and body["arm"] in game.VIEWS
        with urllib.request.urlopen(base + "/api/health") as r:
            assert json.loads(r.read())["ok"] is True
    finally:
        srv.shutdown()
