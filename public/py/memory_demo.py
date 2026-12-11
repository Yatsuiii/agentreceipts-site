"""Persistent-memory correction demo for agent-receipts.  Synthetic data only: this is a demo, not a customer deployment.

Scenario. A user tells an agent that their dentist appointment is Tuesday 3 pm and that they prefer aisle seats. A few turns
later they correct it: Thursday. A fresh session is then opened on the same memory store and asked what it remembers.

Two runs differ in one thing, the memory store the agent writes to:
  upsert            a write replaces what is stored (correct)
  insert_if_absent  a write to an existing key is silently ignored but still reports success (a classic bug)

Every session is receipted. The receipt says what the agent did and that nobody has edited the record since. A separate check
opens a fresh session and asks the store what it now holds. The two answers are reported separately on purpose: a valid
receipt does not tell you the correction survived.

Run it:  python3 memory_demo.py          (prints both runs)    python3 memory_demo.py --json   (machine-readable)
"""
from __future__ import annotations

import itertools
import json
import sys
import tempfile
from pathlib import Path

from agent_receipts import Recorder, Signer, verify

DEMO_SEED = bytes(range(32))            # published on purpose: a demo key that protects nothing
ACTOR = "demo-agent@agentreceipts.tech"
OLD, NEW = "Tuesday 3:00 pm", "Thursday 3:00 pm"
EXPECTED = {"appointment": NEW, "seat_preference": "aisle"}
MODES = {
    "upsert": "A write replaces what is stored.",
    "insert_if_absent": "A write to an existing key is ignored, but the call still reports success.",
}


class MemoryStore:
    """A file-backed key/value memory, standing in for whatever persistent memory an agent uses."""

    def __init__(self, path, mode: str):
        self.path, self.mode = Path(path), mode

    def _read(self) -> dict:
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def put(self, key: str, value: str) -> dict:
        data = self._read()
        if self.mode == "insert_if_absent" and key in data:
            return {"stored": True}      # the bug: nothing was written, yet it says it was
        data[key] = value
        self.path.write_text(json.dumps(data, sort_keys=True, indent=1))
        return {"stored": True}

    def get(self, key: str) -> dict:
        return {"value": self._read().get(key)}


def _clock(start: float):
    n = itertools.count()
    return lambda: start + next(n) * 0.5


def _session(receipt: Path, store: MemoryStore, signer: Signer, steps, t0: float):
    """Run a list of (tool, args, sources) through the store, receipted. Returns (close_hash, results)."""
    rec = Recorder(receipt, signer=signer, actor=ACTOR, clock=_clock(t0), meta={"demo": True, "synthetic": True})
    fns = {"memory.put": store.put, "memory.get": store.get}
    results = [rec.call(tool, fns[tool], args, sources=sources) for tool, args, sources in steps]
    return rec.close(), results


def _shown(receipt: Path) -> list:
    keep = ("seq", "type", "tool", "args", "status", "result", "sources")
    rows = [json.loads(line) for line in receipt.read_text().splitlines() if line.strip()]
    return [{k: r[k] for k in keep if k in r} for r in rows]


def _verified(receipt: Path, signer: Signer) -> dict:
    rep = verify(receipt, trusted={ACTOR: signer.public_hex})
    return {"ok": rep.ok, "codes": sorted(rep.codes()), "calls": rep.calls}


def run_case(label: str, mode: str, workdir: Path) -> dict:
    signer = Signer.from_seed(DEMO_SEED)
    mem = workdir / f"{mode}.memory.json"
    r1, r2 = workdir / f"{mode}.session1.jsonl", workdir / f"{mode}.session2.jsonl"

    # Session 1: the user states two things, then corrects one of them.
    store1 = MemoryStore(mem, mode)
    steps1 = [
        ("memory.put", {"key": "appointment", "value": OLD}, ["user:turn-1"]),
        ("memory.put", {"key": "seat_preference", "value": "aisle"}, ["user:turn-1"]),
        ("memory.put", {"key": "appointment", "value": NEW}, ["user:turn-3"]),     # "actually, Thursday"
    ]
    close1, _ = _session(r1, store1, signer, steps1, 1_800_000_000.0)

    # Session 2: a fresh session on the same memory store, asked what it remembers.
    store2 = MemoryStore(mem, mode)
    steps2 = [
        ("memory.get", {"key": "appointment"}, ["memory:store"]),
        ("memory.get", {"key": "seat_preference"}, ["memory:store"]),
    ]
    close2, got = _session(r2, store2, signer, steps2, 1_800_000_600.0)
    recalled = {"appointment": got[0]["value"], "seat_preference": got[1]["value"]}

    survived = recalled["appointment"] == EXPECTED["appointment"]
    kept = recalled["seat_preference"] == EXPECTED["seat_preference"]
    return {
        "label": label, "store_mode": mode, "store_behaviour": MODES[mode],
        "receipts": {
            "session1": {"records": _shown(r1), "verify": _verified(r1, signer), "close_hash": close1},
            "session2": {"records": _shown(r2), "verify": _verified(r2, signer), "close_hash": close2},
        },
        "check": {
            "how": "Open a fresh session on the same store, ask for both facts, compare with what the user said.",
            "expected": EXPECTED, "recalled": recalled,
            "corrected_fact_survived": survived, "still_recalls_old_value": recalled["appointment"] == OLD,
            "unrelated_preference_kept": kept, "pass": survived and kept,
        },
    }


def run_all() -> dict:
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        return {
            "demo": True, "synthetic_data": True, "customer_deployment": False,
            "signer_public_key": Signer.from_seed(DEMO_SEED).public_hex, "actor": ACTOR,
            "cases": [run_case("Correction survives", "upsert", work),
                      run_case("Correction lost", "insert_if_absent", work)],
        }


def tamper_demo() -> dict:
    """Edit one line of the failing run's session-1 receipt, then verify it again. The chain must reject the edit."""
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        run_case("Correction lost", "insert_if_absent", work)
        receipt = work / "insert_if_absent.session1.jsonl"
        signer = Signer.from_seed(DEMO_SEED)
        before = _verified(receipt, signer)
        lines = receipt.read_text().splitlines()
        i = next(n for n, line in enumerate(lines) if json.loads(line).get("seq") == 3)
        rec = json.loads(lines[i])
        rec["args"]["value"] = OLD                  # rewrite history: the user never said Thursday
        lines[i] = json.dumps(rec, sort_keys=True, separators=(",", ":"))
        receipt.write_text("\n".join(lines) + "\n")
        return {"edited_seq": 3, "edit": f"{NEW!r} -> {OLD!r}", "before": before, "after": _verified(receipt, signer)}


def text_tamper(t: dict) -> str:
    a = t["after"]
    return "\n".join([
        f"receipt as written      : {'VALID' if t['before']['ok'] else 'INVALID'}  ({t['before']['calls']} calls)",
        f"edit line {t['edited_seq']} value        : {t['edit']}",
        f"receipt after the edit  : {'VALID' if a['ok'] else 'INVALID ' + ','.join(a['codes'])}  ({a['calls']} calls)"])


def text_all(res: dict) -> str:
    out = ["DEMO with synthetic data. Not a customer deployment.", ""]
    for c in res["cases"]:
        out.append(f"== {c['label']}   (store: {c['store_mode']}: {c['store_behaviour']})")
        for s in ("session1", "session2"):
            v = c["receipts"][s]["verify"]
            out.append(f"   receipt {s}: {'VALID' if v['ok'] else 'INVALID ' + ','.join(v['codes'])}  ({v['calls']} calls)")
        k = c["check"]
        out.append(f"   check, fresh session: appointment = {k['recalled']['appointment']!r}   seat = {k['recalled']['seat_preference']!r}")
        out.append(f"   corrected fact survived: {k['corrected_fact_survived']}   unrelated preference kept: {k['unrelated_preference_kept']}"
                   f"   -> {'PASS' if k['pass'] else 'FAIL'}")
        out.append("")
    out.append("A valid receipt shows what was recorded. Only the check shows whether the correction survived.")
    return "\n".join(out)


if __name__ == "__main__":
    if "--tamper" in sys.argv:
        print(text_tamper(tamper_demo())); sys.exit(0)
    out = run_all()
    print(json.dumps(out, indent=1)) if "--json" in sys.argv else print(text_all(out))
