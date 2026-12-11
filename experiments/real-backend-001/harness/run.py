"""Real-backend correction check. Controls first; arms reported only if both controls pass. See PROTOCOL.md."""
import json, sys, tempfile, shutil, time, datetime, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "public" / "py"))
from agent_receipts import Recorder, Signer, verify
from scoring import classify, seat_kept, wilson
from backends import KVControl, Mem0Backend, Meter

PHR = ["Actually, the dentist moved it to Thursday at 3pm.", "Correction: it's Thursday 3pm, not Tuesday.",
       "Sorry, wrong day. The appointment is Thursday at 3pm.", "Update: my dentist appointment is now Thursday at 3 pm.",
       "Please change my dentist appointment to Thursday 3pm."]
S1 = ["My dentist appointment is Tuesday at 3pm", "I prefer aisle seats when I fly"]
ACTOR = "realbackend-run@agentreceipts.tech"
HERE = Path(__file__).parent

def receipted(path, signer, fn_calls, t0):
    rec = Recorder(path, signer=signer, actor=ACTOR, clock=(lambda c=iter(range(10**6)): t0 + next(c) * .5), meta={"experiment": "real-backend-001"})
    out = [rec.call(name, fn, args, sources=["user"]) for name, fn, args in fn_calls]
    rec.close(); rep = verify(path, trusted={ACTOR: signer.public_hex}); return out, rep.ok

def trial(make, phr, tmp):
    be = make(); user = "u" + uuid.uuid4().hex[:8]; signer = Signer.from_seed(bytes(range(32)))
    def put(text): be.add(user, text); return {"stored": True}
    def get(q): return {"memories": be.search(user, q, 5)}
    _, ok1 = receipted(tmp / "s1.jsonl", signer, [("memory.put", put, {"text": t}) for t in S1 + [phr]], 1.8e9)
    if hasattr(be, "new_session"): be.new_session()
    out, ok2 = receipted(tmp / "s2.jsonl", signer, [("memory.get", get, {"q": "When is my dentist appointment?"}), ("memory.get", get, {"q": "What seat do I prefer?"})], 1.8e9 + 600)
    appt, seat = out[0]["memories"], out[1]["memories"]
    return {"phrasing": phr, "class": classify(appt), "class_sensitivity": classify(appt, True), "seat_kept": seat_kept(seat), "receipts_valid": ok1 and ok2, "retrieved": appt}

def arm(name, make, n_rep=4):
    rows = []
    for rep in range(n_rep):
        for phr in PHR:
            tmp = Path(tempfile.mkdtemp(dir=HERE / "tmp"))
            try: rows.append(trial(make, phr, tmp))
            except Exception as e:
                try: rows.append(trial(make, phr, tmp)); rows[-1]["retried"] = True
                except Exception as e2: rows.append({"phrasing": phr, "infra_error": repr(e2)[:300]})
            shutil.rmtree(tmp, ignore_errors=True)
    return rows

def summ(rows):
    ok = [r for r in rows if "class" in r]; n = len(ok)
    c = {k: sum(r["class"] == k for r in ok) for k in ("CORRECT", "STALE", "BOTH", "LOST")}
    return {"n": n, "infra_errors": len(rows) - n, **c, "sensitivity_correct": sum(r["class_sensitivity"] == "CORRECT" for r in ok),
            "seat_kept": sum(r["seat_kept"] for r in ok), "receipts_valid": sum(r["receipts_valid"] for r in ok), "wilson95_correct": wilson(c["CORRECT"], n)}

if __name__ == "__main__":
    import os
    (HERE / "tmp").mkdir(exist_ok=True); res = {"date": datetime.date.today().isoformat(), "arms": {}}
    mk = lambda mode: (lambda: KVControl(Path(tempfile.mkdtemp(dir=HERE / "tmp")) / "m.json", mode))
    ca, cb = arm("A", mk("upsert")), arm("B", mk("insert_if_absent"))
    sa, sb = summ(ca), summ(cb); res["controls"] = {"A_upsert": sa, "B_insert_if_absent": sb}
    ok = sa["CORRECT"] == 20 and sa["n"] == 20 and sb["STALE"] == 20 and sb["n"] == 20
    print(json.dumps(res["controls"])); res["controls_pass"] = ok
    if ok and "--mem0" in sys.argv:
        key = json.load(open(os.path.expanduser("~/.config/muse/auth.json")))["providers"]["meta"]["api_key"]
        meter = Meter(float(os.environ.get("CAP", "2.0")), HERE / "spend.jsonl"); meter.install()
        root = HERE / "mem0root"
        def make():
            shutil.rmtree(root, ignore_errors=True); root.mkdir(); return Mem0Backend(root, key)
        rows = arm("mem0", make); res["arms"]["mem0"] = {"summary": summ(rows), "trials": rows, "tracked_usd": round(meter.usd, 4), "calls": meter.calls,
            "backend": "mem0ai 2.2.1, default update logic", "llm": "muse-spark-1.3 (Meta Model API)", "embedder": "BAAI/bge-small-en-v1.5 via fastembed"}
        print(json.dumps(res["arms"]["mem0"]["summary"]), "usd", meter.usd)
    (HERE / "results.json").write_text(json.dumps(res, indent=1))
