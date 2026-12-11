"""Real-backend check 002. Controls first, arms reported only if both controls pass. See PROTOCOL.md (written before any run).
Usage: python run2.py [--smoke] [--mem0]"""
import json, os, sys, shutil, tempfile, uuid, time, datetime
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE)); sys.path.append(str(HERE.parent / "h"))
sys.path.insert(0, "/run/media/Yatsuiii/Windows-SSD/claude_scratch/sites/agentreceipts-site/public/py")
from agent_receipts import Recorder, Signer, verify
from scenarios import SCENARIOS, SYSTEM
from scoring import classify, lenient_correct, wilson
import openai

KEY = json.load(open(os.path.expanduser("~/.config/muse/auth.json")))["providers"]["meta"]["api_key"]
CLIENT = openai.OpenAI(base_url="https://api.meta.ai/v1", api_key=KEY)
PRICE_IN, PRICE_OUT = 1.25e-6, 4.25e-6
ACTOR = "realbackend-002@agentreceipts.tech"
SPEND = {"usd": 0.0, "calls": 0, "arm_cap": 2.0, "arm_start": 0.0}
LOG = HERE / "spend.jsonl"

def install_meter():
    from openai.resources.chat.completions import Completions
    orig = Completions.create
    def create(s, *a, **kw):
        if SPEND["usd"] - SPEND["arm_start"] >= SPEND["arm_cap"]: raise RuntimeError("arm spend cap reached")
        r = orig(s, *a, **kw); u = r.usage
        SPEND["usd"] += u.prompt_tokens * PRICE_IN + u.completion_tokens * PRICE_OUT; SPEND["calls"] += 1
        with open(LOG, "a") as f: f.write(json.dumps({"p": u.prompt_tokens, "c": u.completion_tokens, "usd_total": round(SPEND["usd"], 5)}) + "\n")
        return r
    Completions.create = create
    from openai.resources.chat.completions import AsyncCompletions
    aorig = AsyncCompletions.create
    async def acreate(s, *a, **kw):
        if SPEND["usd"] - SPEND["arm_start"] >= SPEND["arm_cap"]: raise RuntimeError("arm spend cap reached")
        r = await aorig(s, *a, **kw); u = r.usage
        SPEND["usd"] += u.prompt_tokens * PRICE_IN + u.completion_tokens * PRICE_OUT; SPEND["calls"] += 1
        with open(LOG, "a") as f: f.write(json.dumps({"p": u.prompt_tokens, "c": u.completion_tokens, "usd_total": round(SPEND["usd"], 5)}) + "\n")
        return r
    AsyncCompletions.create = acreate

# ---- backends -------------------------------------------------------------------------------------------------------
class KVOracle:
    """Rule-based control with an oracle extractor (it is told the value each message asserts). upsert or insert_if_absent."""
    def __init__(self, mode, label): self.mode, self.label, self.v = mode, label, None
    def add(self, user, text, fact=None, session=None):
        if self.mode == "insert_if_absent" and self.v is not None: return
        self.v = fact
    def search(self, user, q, k=5): return [f"{self.label}: {self.v}"] if self.v is not None else []

class RawLog:
    """No extraction: every user message verbatim with its session number, all returned in order."""
    def __init__(self): self.rows = []
    def add(self, user, text, fact=None, session=None): self.rows.append(f"[session {session}] {text}")
    def search(self, user, q, k=5): return self.rows[:k]

def answer(memories, question):
    mem = "\n".join(f"{i+1}. {m}" for i, m in enumerate(memories)) or "(no memories)"
    r = CLIENT.chat.completions.create(model="muse-spark-1.3", temperature=0, max_tokens=3000,
        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"Memories:\n{mem}\n\nQuestion: {question}"}])
    return (r.choices[0].message.content or "").strip(), r.choices[0].finish_reason

def trial(make, sc, tmp):
    be, user, signer = make(sc), "u" + uuid.uuid4().hex[:8], Signer.from_seed(bytes(range(32)))
    oks = []
    def run(path, calls, t0):
        rec = Recorder(path, signer=signer, actor=ACTOR, clock=(lambda c=iter(range(10**6)): t0 + next(c) * .5), meta={"experiment": "real-backend-002"})
        out = [rec.call(n, f, a, sources=["user"]) for n, f, a in calls]; rec.close()
        oks.append(verify(path, trusted={ACTOR: signer.public_hex}).ok); return out
    for i, (text, fact) in enumerate(sc["msgs"], 1):
        def put(text=text, fact=fact, i=i): be.add(user, text, fact=fact, session=i); return {"stored": True}
        run(tmp / f"s{i}.jsonl", [("memory.put", put, {"text": text})], 1.8e9 + i * 600)
        if hasattr(be, "new_session"): be.new_session()
    out = run(tmp / "s5.jsonl", [("memory.get", lambda q: {"memories": be.search(user, q, 5)}, {"q": sc["question"]})], 1.8e9 + 3600)
    mem = out[0]["memories"]; ans, fin = answer(mem, sc["question"])
    row = {"scenario": sc["name"], "retrieved": mem, "answer": ans, "finish": fin, "class": classify(ans, sc["final"], sc["earlier"]),
           "lenient": lenient_correct(ans, sc["final"], sc["earlier"]), "receipts_valid": all(oks), "sessions": len(oks)}
    row["retrieval_hit"] = any(sc["final"] in m.lower() for m in mem)
    if hasattr(be, "plain"):                       # fixed secondary rendering: fact text only, same retrieval
        ans2, fin2 = answer(be.plain, sc["question"])
        row.update(plain=be.plain, answer_plain=ans2, class_plain=classify(ans2, sc["final"], sc["earlier"]), lenient_plain=lenient_correct(ans2, sc["final"], sc["earlier"]))
    return row

def arm(make, reps=4):
    rows = []
    for rep in range(reps):
        for sc in SCENARIOS:
            tmp = Path(tempfile.mkdtemp(dir=HERE / "tmp"))
            try: rows.append(trial(make, sc, tmp))
            except Exception as e:
                tmp2 = Path(tempfile.mkdtemp(dir=HERE / "tmp"))
                try: rows.append({**trial(make, sc, tmp2), "retried": True, "first_error": repr(e)[:200]})
                except Exception as e2: rows.append({"scenario": sc["name"], "infra_error": repr(e2)[:300], "first_error": repr(e)[:300]})
            shutil.rmtree(tmp, ignore_errors=True)
    return rows

def summ(rows):
    ok = [r for r in rows if "class" in r]; n = len(ok)
    c = {k: sum(r["class"] == k for r in ok) for k in ("CORRECT", "STALE", "MIXED", "OTHER")}
    return {"n": n, "infra_errors": len(rows) - n, **c, "lenient_correct": c["CORRECT"] + sum(r["lenient"] for r in ok),
            "retrieval_hit": sum(r["retrieval_hit"] for r in ok), "receipts_valid": sum(r["receipts_valid"] for r in ok), "wilson95_correct": wilson(c["CORRECT"], n)}

def begin(cap=2.0): SPEND["arm_start"], SPEND["arm_cap"] = SPEND["usd"], cap

if __name__ == "__main__":
    (HERE / "tmp").mkdir(exist_ok=True); install_meter()
    if "--smoke" in sys.argv:
        begin(0.2); sc = SCENARIOS[0]; tmp = Path(tempfile.mkdtemp(dir=HERE / "tmp"))
        print(json.dumps(trial(lambda s: KVOracle("upsert", s["label"]), sc, tmp), indent=1)); print("usd", SPEND["usd"]); sys.exit()
    if "--only-mem0" in sys.argv:
        res = json.load(open(HERE / "results_attempt1_mem0_infra_errors.json")); res["arms"].pop("mem0", None); res["mem0_attempt1"] = "16 infrastructure errors (directory reuse bug in the harness, no model output), fixed and rerun; controls and raw log kept from attempt 1"; ok = res["controls_pass"]
        SPEND["usd"] = res.get("total_usd", 0.0)
    else:
        res = {"date": datetime.date.today().isoformat(), "protocol": "real-backend-002", "arms": {}}
        begin(); ca = arm(lambda s: KVOracle("upsert", s["label"])); begin(); cb = arm(lambda s: KVOracle("insert_if_absent", s["label"]))
        sa, sb = summ(ca), summ(cb); res["controls"] = {"A_upsert": sa, "B_insert_if_absent": sb, "A_trials": ca, "B_trials": cb}
        ok = sa["CORRECT"] == 16 and sa["n"] == 16 and sb["STALE"] == 16 and sb["n"] == 16; res["controls_pass"] = ok
        print("controls", json.dumps({"A": sa, "B": sb}), "pass", ok, "usd", round(SPEND["usd"], 4), flush=True)
        if ok:
            begin(); rows = arm(lambda s: RawLog()); res["arms"]["raw_log"] = {"summary": summ(rows), "trials": rows, "usd": round(SPEND["usd"] - SPEND["arm_start"], 4)}
            print("raw_log", json.dumps(res["arms"]["raw_log"]["summary"]), flush=True)
    if "--mem0" in sys.argv and ok:
        from backends import Mem0Backend as _M
        class Mem0Backend(_M):
            def add(self, user, text, fact=None, session=None): return super().add(user, text)
        root = HERE / "mem0root"
        def make(sc): r = root / uuid.uuid4().hex[:8]; r.mkdir(parents=True); return Mem0Backend(r, KEY)
        begin(); rows = arm(make)
        res["arms"]["mem0"] = {"summary": summ(rows), "trials": rows, "usd": round(SPEND["usd"] - SPEND["arm_start"], 4), "backend": "mem0ai 2.2.1, default configuration",
                               "llm": "muse-spark-1.3 (Meta Model API)", "embedder": "BAAI/bge-small-en-v1.5 via fastembed"}
        print("mem0", json.dumps(res["arms"]["mem0"]["summary"]), "usd", res["arms"]["mem0"]["usd"], flush=True)
    res["total_usd"] = round(SPEND["usd"], 4); res["calls"] = SPEND["calls"]
    (HERE / "results.json").write_text(json.dumps(res, indent=1))
