"""Adapter for Mem0's open-source Memory (pip install mem0ai). Uses Mem0's default config unless you pass your own,
which needs an LLM key (OPENAI_API_KEY for the default). Every connect() builds a new Memory on the same stores, so the
check session starts fresh.

  python3 ../../public/py/correction_check.py --cases cases.example.json --adapter mem0_adapter.py:Backend --out mem0-run

Mem0 decides itself what to store from each message, so `topic` is not used. forget() deletes the memories that a search
for the text returns, which is what an agent built on Mem0 would have to do.
"""
import json
import os


def _items(r):
    return r.get("results", []) if isinstance(r, dict) else list(r or [])


class Backend:
    def __init__(self, config=None, top_k=5):
        self.config, self.top_k = config, top_k
        if config is None and os.environ.get("MEM0_CONFIG"):
            with open(os.environ["MEM0_CONFIG"]) as f:
                self.config = json.load(f)

    def _memory(self):
        from mem0 import Memory
        return Memory.from_config(self.config) if self.config else Memory()

    def connect(self, user):
        return Session(self, user)


class Session:
    def __init__(self, backend, user):
        self.b, self.user, self.m = backend, user, backend._memory()

    def _search(self, query):
        try:
            r = self.m.search(query, user_id=self.user, limit=self.b.top_k)
        except TypeError:
            r = self.m.search(query, filters={"user_id": self.user}, top_k=self.b.top_k)
        return _items(r)

    def remember(self, text, topic):
        return self.m.add([{"role": "user", "content": text}], user_id=self.user)

    def recall(self, question, topic):
        return [x.get("memory", "") for x in self._search(question)]

    def forget(self, text, topic):
        ids = [x["id"] for x in self._search(text) if "id" in x]
        for i in ids:
            self.m.delete(i)
        return {"deleted": ids}
