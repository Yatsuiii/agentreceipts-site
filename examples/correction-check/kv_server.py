"""A small memory service that speaks http_adapter.py's API, with one of correction_check.py's planted behaviours.
For trying the HTTP path end to end. Not a model of any real product.

  python3 kv_server.py --store dropped_correction --port 8765
"""
import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "public" / "py"))
from correction_check import STORES, SimStore  # noqa: E402


def make_server(store_name="none", host="127.0.0.1", port=8765):
    store, sessions, lock = SimStore(store_name), {}, threading.Lock()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            parts = self.path.strip("/").split("/")
            if len(parts) != 3 or parts[0] != "users" or parts[2] not in ("open", "remember", "recall", "forget"):
                return self._send(404, {"error": "not found"})
            user, action = parts[1], parts[2]
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            sid = self.headers.get("X-Session") or "default"
            with lock:
                s = sessions.get((sid, user)) or sessions.setdefault((sid, user), store.connect(user))
                if action == "open":
                    out = {"session": sid}
                elif action == "remember":
                    out = s.remember(body["text"], body.get("topic"))
                elif action == "forget":
                    out = s.forget(body.get("text"), body.get("topic"))
                else:
                    out = {"memories": s.recall(body.get("question"), body.get("topic"))}
            self._send(200, out)

        def _send(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return ThreadingHTTPServer((host, port), H)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="none", choices=list(STORES))
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    srv = make_server(a.store, port=a.port)
    print(f"store {a.store}: {STORES[a.store]}\nlistening on http://127.0.0.1:{a.port}")
    srv.serve_forever()
