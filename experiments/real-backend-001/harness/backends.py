import os
os.environ.setdefault("MEM0_DIR", "./mem0dir"); os.environ["MEM0_TELEMETRY"]="False"
import json, os, re, threading
from pathlib import Path

class KVControl:
    """Control backends: rule-based extraction into a key/value file. mode upsert or insert_if_absent."""
    def __init__(self, path, mode): self.path, self.mode = Path(path), mode
    def _r(self): return json.loads(self.path.read_text()) if self.path.exists() else {}
    def add(self, user, text):
        d = self._r()
        for key, hit in (("appointment", re.search(r"(tuesday|thursday)", text, re.I)), ("seat_preference", re.search(r"aisle", text, re.I))):
            if not hit: continue
            if self.mode == "insert_if_absent" and key in d: continue
            d[key] = text if key == "appointment" else "aisle"
            if key == "appointment": d[key] = hit.group(1).capitalize() + " 3pm"
        self.path.write_text(json.dumps(d))
    def search(self, user, query, k=5):
        d = self._r(); key = "appointment" if "appointment" in query.lower() else "seat_preference"
        return [d[key]] if key in d else []

PRICE_IN, PRICE_OUT = 1.25e-6, 4.25e-6
class Meter:
    """Counts Muse token spend by wrapping the OpenAI client; aborts at the cap."""
    def __init__(self, cap, log): self.cap, self.log, self.usd, self.calls = cap, log, 0.0, 0
    def install(self):
        from openai.resources.chat.completions import Completions
        orig, m = Completions.create, self
        def create(s, *a, **kw):
            if m.usd >= m.cap: raise RuntimeError(f"spend cap {m.cap} reached")
            r = orig(s, *a, **kw)
            u = r.usage; m.usd += u.prompt_tokens * PRICE_IN + u.completion_tokens * PRICE_OUT; m.calls += 1
            with open(m.log, "a") as f: f.write(json.dumps({"p": u.prompt_tokens, "c": u.completion_tokens, "usd_total": round(m.usd, 5)}) + "\n")
            return r
        Completions.create = create

class Mem0Backend:
    def __init__(self, root, key):
        from mem0 import Memory
        os.environ["FASTEMBED_CACHE_PATH"] = str(Path(root) / "fastembed")
        cfg = {
            "llm": {"provider": "openai", "config": {"model": "muse-spark-1.3", "api_key": key, "openai_base_url": "https://api.meta.ai/v1", "max_tokens": 4000, "temperature": 0.0}},
            "embedder": {"provider": "fastembed", "config": {"model": "BAAI/bge-small-en-v1.5", "embedding_dims": 384}},
            "vector_store": {"provider": "qdrant", "config": {"path": str(Path(root) / "qdrant"), "collection_name": "c", "embedding_model_dims": 384, "on_disk": True}},
            "history_db_path": str(Path(root) / "history.db"),
        }
        self.cfg, self.Memory = cfg, Memory
        self.m = Memory.from_config(cfg)
    def new_session(self):
        # a fresh Memory object on the same stores = a fresh session
        for vs in (self.m.vector_store, getattr(self.m, "_telemetry_vector_store", None)):
            try: vs.client.close()
            except Exception: pass
        self.m = self.Memory.from_config(self.cfg)
    def add(self, user, text): self.m.add([{"role": "user", "content": text}], user_id=user)
    def search(self, user, query, k=5):
        r = self.m.search(query, top_k=k, filters={"user_id": user})
        r = r["results"] if isinstance(r, dict) else r
        return [x["memory"] for x in r]
