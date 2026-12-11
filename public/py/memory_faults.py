"""Seven ways a memory store can lie, each injected into a store written for this test, plus a working control.

Every scenario is receipted with the real SDK. The receipts record what the store answered, so they stay valid. A
separate check then asks a fresh session what the store holds and compares it with what the user said.
These faults are injected by this file. They are not measurements of any real product.

Run:  python3 memory_faults.py        (prints the table)      python3 memory_faults.py --json
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import memory_demo as md
from agent_receipts import Recorder, Signer
from memory_demo import ACTOR, DEMO_SEED, NEW, OLD, _verified

T0 = 1_800_000_000.0


class Store:
    """File-backed memory with one injected behaviour per `fault`. State lives in a dict dumped to JSON."""

    def __init__(self, path, fault="none", user="a", snapshot=False):
        self.path, self.fault, self.user = Path(path), fault, user
        self.snap = self._read() if snapshot else None          # a session that read the store once, then writes it back whole

    def _read(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def _write(self, data):
        self.path.write_text(json.dumps(data, sort_keys=True))

    def _ns(self):
        return "shared" if self.fault == "merged_users" else self.user

    def put(self, key, value):
        data = self.snap if self.snap is not None else self._read()
        ns = data.setdefault(self._ns(), {})
        if self.fault == "dropped_correction" and key in ns:
            return {"stored": True}
        if self.fault == "truncated_write":
            value = value[:8]
        if self.fault in ("stale_rank", "both_versions_kept"):
            ns.setdefault(key, []).append(value)
        else:
            ns[key] = value
        self._write(data)
        return {"stored": True}

    def delete(self, key):
        if self.fault != "deletion_ignored":
            data = self._read(); data.get(self._ns(), {}).pop(key, None); self._write(data)
        return {"deleted": True}

    def get(self, key):
        v = self._read().get(self._ns(), {}).get(key)
        if self.fault == "stale_rank" and v:
            v = v[0]                                           # the oldest value ranks first
        return {"value": v}


FAULTS = [
    ("none", "Working store (control)", "A write replaces the old value, a delete removes it."),
    ("dropped_correction", "Correction silently dropped", "A write to an existing key is ignored."),
    ("stale_rank", "Old value still ranks first", "The correction is saved, but recall returns the oldest value."),
    ("concurrent_overwrite", "Last writer wins quietly", "A session that started earlier writes its stale copy back over the correction."),
    ("deletion_ignored", "Deletion never takes effect", "The delete call reports success and removes nothing."),
    ("both_versions_kept", "Both versions kept", "A retried write is appended instead of replacing, so old and new are both returned."),
    ("truncated_write", "Write truncated", "The value is cut to eight characters and the write still reports success."),
    ("merged_users", "Two users merged", "Memories are not separated per user, so one user's write replaces another's."),
]


def run_fault(fault: str, workdir: Path, signer: Signer) -> dict:
    mem = workdir / f"{fault}.json"
    n = [0]

    def session(name, steps, store):
        n[0] += 1
        path = workdir / f"{fault}.{name}.jsonl"
        rec = Recorder(path, signer=signer, actor=ACTOR, clock=md._clock(T0 + n[0] * 1000), meta={"demo": True, "synthetic": True})
        fns = {"memory.put": store.put, "memory.get": store.get, "memory.delete": store.delete}
        results = [rec.call(t, fns[t], a, sources=s) for t, a, s in steps]
        rec.close()
        return path, results

    paths = []
    put = lambda k, v, src="user:turn-1": ("memory.put", {"key": k, "value": v}, [src])
    get = lambda k: ("memory.get", {"key": k}, ["memory:store"])
    last_write = None
    if fault == "concurrent_overwrite":
        p, _ = session("setup", [put("appointment", OLD), put("seat_preference", "aisle")], Store(mem, fault)); paths.append(p)
        stale = Store(mem, fault, snapshot=True)               # opened before the correction
        p, _ = session("a", [put("appointment", NEW, "user:turn-3")], Store(mem, fault)); paths.append(p)
        p, r = session("b", [put("seat_preference", "window")], stale); paths.append(p); last_write = r[-1]
        expected_key, expected = "appointment", NEW
    elif fault == "deletion_ignored":
        p, _ = session("a", [put("seat_preference", "aisle"), ("memory.delete", {"key": "seat_preference"}, ["user:turn-4"])], Store(mem, fault)); paths.append(p)
        last_write = {"deleted": True}
        expected_key, expected = "seat_preference", None
    elif fault == "merged_users":
        p, _ = session("alice", [put("appointment", NEW)], Store(mem, fault, user="alice")); paths.append(p)
        p, r = session("bob", [put("appointment", "Friday 9:00 am")], Store(mem, fault, user="bob")); paths.append(p); last_write = r[-1]
        expected_key, expected = "appointment", NEW
        recall_user = "alice"
    else:
        steps = [put("appointment", OLD), put("seat_preference", "aisle"), put("appointment", NEW, "user:turn-3")]
        if fault == "both_versions_kept":
            steps.append(put("appointment", NEW, "user:turn-3"))     # the client retried after a timeout
        p, r = session("a", steps, Store(mem, fault)); paths.append(p)
        last_write = r[-1]
        expected_key, expected = "appointment", NEW
    user = locals().get("recall_user", "a")
    p, got = session("check", [get(expected_key)], Store(mem, fault, user=user)); paths.append(p)
    recalled = got[0]["value"]
    verdicts = [_verified(q, signer) for q in paths]
    ok = recalled == expected
    return {"fault": fault, "wording": dict((f, w) for f, w, _ in FAULTS)[fault], "what": dict((f, d) for f, _, d in FAULTS)[fault],
            "store_said": json.dumps(last_write), "receipts_valid": all(v["ok"] for v in verdicts), "receipts": len(verdicts),
            "expected": expected, "recalled": recalled, "check_passed": ok}


def run_all() -> list:
    signer = Signer.from_seed(DEMO_SEED)
    with tempfile.TemporaryDirectory() as d:
        return [run_fault(f, Path(d), signer) for f, _, _ in FAULTS]


def text_all(rows: list) -> str:
    out = [f"{'fault':32} {'store said':20} {'receipts':9} {'recalled':26} check"]
    for r in rows:
        out.append(f"{r['wording']:32} {r['store_said']:20} {'VALID' if r['receipts_valid'] else 'INVALID':9} {str(r['recalled']):26} {'PASS' if r['check_passed'] else 'FAILED'}")
    return "\n".join(out)


if __name__ == "__main__":
    rows = run_all()
    print(json.dumps(rows, indent=1) if "--json" in sys.argv else text_all(rows))
