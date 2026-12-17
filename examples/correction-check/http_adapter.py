"""Adapter for a memory service reached over HTTP. Point it at your service, or at kv_server.py to try it.

  CORRECTION_CHECK_URL=http://127.0.0.1:8765  python3 ../../public/py/correction_check.py \
      --cases cases.example.json --adapter http_adapter.py:Backend --out run1

Requests (JSON bodies, JSON answers). Every request carries X-Session: one id per connect(), so the service can tell a
fresh session from an old one.

  POST {url}/users/{user}/open       {}                               -> optional; a 404 is ignored
  POST {url}/users/{user}/remember   {"text": ..., "topic": ...}      -> any JSON
  POST {url}/users/{user}/recall     {"question": ..., "topic": ...}  -> {"memories": [str, ...]}
  POST {url}/users/{user}/forget     {"text": ..., "topic": ...}      -> any JSON

CORRECTION_CHECK_TOKEN, if set, is sent as a bearer token. Change the paths in _post to match your own API.
"""
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request


class Backend:
    def __init__(self, url=None, token=None, timeout=30):
        self.url = (url or os.environ.get("CORRECTION_CHECK_URL") or "http://127.0.0.1:8765").rstrip("/")
        self.token = token if token is not None else os.environ.get("CORRECTION_CHECK_TOKEN")
        self.timeout = timeout

    def connect(self, user):
        return Session(self, user)


class Session:
    def __init__(self, backend, user):
        self.b, self.user, self.id = backend, user, secrets.token_hex(8)
        try:
            self._post("open", {})
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise

    def _post(self, action, body):
        url = f"{self.b.url}/users/{urllib.parse.quote(self.user, safe='')}/{action}"
        headers = {"Content-Type": "application/json", "X-Session": self.id}
        if self.b.token:
            headers["Authorization"] = f"Bearer {self.b.token}"
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.b.timeout) as r:
            return json.loads(r.read() or b"null")

    def remember(self, text, topic):
        return self._post("remember", {"text": text, "topic": topic})

    def recall(self, question, topic):
        got = self._post("recall", {"question": question, "topic": topic})
        return list(got.get("memories", [])) if isinstance(got, dict) else list(got or [])

    def forget(self, text, topic):
        return self._post("forget", {"text": text, "topic": topic})
