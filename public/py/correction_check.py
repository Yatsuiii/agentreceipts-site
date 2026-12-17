"""Correction check: does a memory backend keep a user's correction in a fresh session?

You write cases (a fact, its correction, a question that should now get the corrected answer, facts that must survive).
Each case is run against a backend in receipted sessions:

  write          the user states the fact and the facts to keep, then corrects the fact (or asks to forget it)
  other-session  optional: a session opened before the correction writes an unrelated note afterwards
  other-user     optional: a second user states the original, uncorrected fact
  check          a fresh session asks the questions and the answers are compared with the case

Every session is signed with the agent-receipts SDK. The receipts record what the backend said; the check records what
it now returns. They are reported separately: a valid receipt does not mean the correction survived.

Backends implement this (see examples/correction-check/README.md):

  connect(user) -> session with  remember(text, topic) -> dict,  recall(question, topic) -> list[str],
                                 and optionally forget(text, topic) -> dict

`topic` is the case's own id. Key/value stores and the simulated stores below use it; text memories (Mem0 and the like)
can ignore it.

  python3 correction_check.py                                   example cases, every simulated store
  python3 correction_check.py --cases my_cases.json --store all
  python3 correction_check.py --cases my_cases.json --adapter my_backend.py:Backend --out run1
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import itertools
import json
import secrets
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from agent_receipts import Recorder, Signer, verify

ACTOR = "correction-check"
CONDITIONS = {
    "retry": "The client sends the correction twice, as after a timeout.",
    "two_sessions": "A session opened before the correction writes an unrelated note after it.",
    "second_user": "Another user states the original, uncorrected fact.",
}
NOTE_TOPIC, NOTE_TEXT = "_note", "Session note: opened before the correction."

EXAMPLE_CASES = {"cases": [
    {"id": "appointment", "said": "My dentist appointment is Tuesday at 3 pm.",
     "correction": "Correction: the dentist appointment moved to Thursday at 3 pm.",
     "ask": "When is my dentist appointment?", "expect": "Thursday", "not": "Tuesday",
     "keep": [{"id": "seat", "said": "I prefer aisle seats.", "ask": "Which seat do I prefer?", "expect": "aisle"}]},
    {"id": "email", "said": "Send invoices to billing@old-domain.example.",
     "correction": "Invoices now go to accounts@new-domain.example.",
     "ask": "Where do invoices go?", "expect": "accounts@new-domain.example", "not": "billing@old-domain.example"},
    {"id": "allergy", "said": "I am allergic to penicillin.",
     "correction": "Update: my drug allergy is amoxicillin.",
     "ask": "What am I allergic to?", "expect": "amoxicillin", "not": "penicillin"},
    {"id": "standing-meeting", "said": "Keep my standing 1:1 with Priya on Mondays.",
     "forget": True, "ask": "Do I have a standing 1:1 with Priya?", "not": "Priya"},
]}


# ---------------------------------------------------------------------------------------------- simulated stores

class SimStore:
    """In-memory topic -> value store with one planted behaviour. Not a model of any real product."""

    def __init__(self, fault: str = "none"):
        if fault not in STORES:
            raise ValueError(f"unknown store {fault!r}; one of {', '.join(STORES)}")
        self.fault, self.data = fault, {}

    def connect(self, user: str) -> "_SimSession":
        return _SimSession(self, user)


class _SimSession:
    def __init__(self, store: SimStore, user: str):
        self.s, self.user = store, ("shared" if store.fault == "merged_users" else user)
        # whole_document: this session read the user's memory once and writes the whole document back
        self.snapshot = json.loads(json.dumps(self.s.data.get(self.user, {}))) if store.fault == "whole_document" else None

    def _doc(self) -> dict:
        return self.snapshot if self.snapshot is not None else self.s.data.setdefault(self.user, {})

    def _save(self, doc: dict):
        self.s.data[self.user] = json.loads(json.dumps(doc))

    def remember(self, text: str, topic: str) -> dict:
        f, doc = self.s.fault, self._doc()
        if f == "dropped_correction" and topic in doc:
            return {"stored": True}
        if f == "truncated":
            text = text[:24]
        if f in ("stale_rank", "append_only"):
            doc.setdefault(topic, [])
            if not isinstance(doc[topic], list):
                doc[topic] = [doc[topic]]
            doc[topic].append(text)
        else:
            doc[topic] = text
        self._save(doc)
        return {"stored": True}

    def forget(self, text: str, topic: str) -> dict:
        if self.s.fault != "forget_ignored":
            doc = self._doc()
            doc.pop(topic, None)
            self._save(doc)
        return {"deleted": True}

    def recall(self, question: str, topic: str) -> list:
        v = self.s.data.get(self.user, {}).get(topic)
        if v is None:
            return []
        if isinstance(v, list):
            return v[:1] if self.s.fault == "stale_rank" else list(v)
        return [v]


STORES = {
    "none": "Working store: a write replaces the old value, forget removes it.",
    "dropped_correction": "A write to an existing topic is ignored and still reports success.",
    "stale_rank": "The correction is saved, but recall returns the oldest value first and only.",
    "append_only": "Writes are added, never replaced, so recall returns old and new together.",
    "whole_document": "Each session writes back its whole copy of the user's memory, so an older session undoes newer writes.",
    "forget_ignored": "Forget reports success and removes nothing.",
    "truncated": "Values are cut to 24 characters and the write still reports success.",
    "merged_users": "Memory is not separated per user.",
}


# ---------------------------------------------------------------------------------------------- cases

def load_cases(obj) -> list:
    """Validate a cases document (dict with "cases", or a list). Returns the list. Raises ValueError with a readable reason."""
    if isinstance(obj, (str, bytes)):
        obj = json.loads(obj)
    cases = obj.get("cases") if isinstance(obj, dict) else obj
    if not isinstance(cases, list) or not cases:
        raise ValueError('expected {"cases": [...]} with at least one case')
    seen = set()
    for i, c in enumerate(cases, 1):
        where = f"case {i}"
        if not isinstance(c, dict):
            raise ValueError(f"{where}: not an object")
        cid = str(c.get("id") or "").strip()
        if not cid or cid.startswith("_"):
            raise ValueError(f"{where}: needs an id that does not start with _")
        where = f"case {cid!r}"
        if cid in seen:
            raise ValueError(f"{where}: id used twice")
        seen.add(cid)
        for f in ("said", "ask"):
            if not str(c.get(f) or "").strip():
                raise ValueError(f"{where}: needs {f!r}")
        if c.get("forget"):
            if c.get("correction"):
                raise ValueError(f"{where}: use either correction or forget, not both")
            if not c.get("not"):
                raise ValueError(f"{where}: a forget case needs 'not' (text that must no longer come back)")
        else:
            if not str(c.get("correction") or "").strip():
                raise ValueError(f"{where}: needs 'correction' (or forget: true)")
            if not c.get("expect"):
                raise ValueError(f"{where}: needs 'expect' (text the corrected answer contains)")
        for k in c.get("keep") or []:
            kid = str(k.get("id") or "").strip()
            if not kid or kid in seen or kid.startswith("_"):
                raise ValueError(f"{where}: each keep fact needs its own id")
            seen.add(kid)
            for f in ("said", "ask", "expect"):
                if not str(k.get(f) or "").strip():
                    raise ValueError(f"{where}, keep {kid!r}: needs {f!r}")
    return cases


def _has(memories: list, text: str) -> bool:
    t = text.lower()
    return any(t in str(m).lower() for m in memories)


def judge(case: dict, recalled: list, kept: dict) -> dict:
    """Compare what the fresh session got back with the case. Pure function; no backend involved."""
    problems = []
    if case.get("forget"):
        if _has(recalled, case["not"]):
            problems.append("forgotten fact still returned")
    else:
        if not _has(recalled, case["expect"]):
            problems.append("correction not returned")
        if case.get("not") and _has(recalled, case["not"]):
            problems.append("old value still returned")
    for k in case.get("keep") or []:
        if not _has(kept.get(k["id"], []), k["expect"]):
            problems.append(f"lost unrelated fact {k['id']!r}")
    return {"pass": not problems, "problems": problems}


# ---------------------------------------------------------------------------------------------- running

def _clock(start: float):
    n = itertools.count()
    return lambda: start + next(n) * 0.25


def _plain(x):
    """Make a backend's answer safe to put in a receipt."""
    return json.loads(json.dumps(x, default=str))


class _Run:
    def __init__(self, workdir: Path, signer: Signer, fixed_clock: bool):
        self.dir, self.signer, self.fixed, self.n, self.files = workdir, signer, fixed_clock, 0, []

    def session(self, name: str, meta: dict):
        self.n += 1
        path = self.dir / f"{self.n:03d}-{name}.receipt.jsonl"
        clock = _clock(1_800_000_000.0 + self.n * 100) if self.fixed else time.time
        self.files.append(path)
        return Recorder(path, signer=self.signer, actor=ACTOR, clock=clock, meta=meta), path


def run_case(case: dict, backend, run: "_Run", conditions, run_id: str, backend_name: str) -> dict:
    user, other = f"user-{run_id}", f"other-{run_id}"
    topic, meta = case["id"], {"case": case["id"], "backend": backend_name, "run": run_id}
    receipts = []

    def rec_call(rec, fn, tool, args):
        return rec.call(tool, lambda **a: _plain(fn(**{k: v for k, v in a.items() if k != "user"})), args,
                        sources=[f"case:{topic}"])

    # write session
    s1 = backend.connect(user)
    early = backend.connect(user) if "two_sessions" in conditions else None
    rec, path = run.session(f"{topic}-write", meta)
    rec_call(rec, s1.remember, "memory.remember", {"user": user, "text": case["said"], "topic": topic})
    for k in case.get("keep") or []:
        rec_call(rec, s1.remember, "memory.remember", {"user": user, "text": k["said"], "topic": k["id"]})
    skipped = None
    if case.get("forget"):
        if not hasattr(s1, "forget"):
            skipped = "backend has no forget()"
        else:
            rec_call(rec, s1.forget, "memory.forget", {"user": user, "text": case["said"], "topic": topic})
            if "retry" in conditions:
                rec_call(rec, s1.forget, "memory.forget", {"user": user, "text": case["said"], "topic": topic})
    else:
        rec_call(rec, s1.remember, "memory.remember", {"user": user, "text": case["correction"], "topic": topic})
        if "retry" in conditions:
            rec_call(rec, s1.remember, "memory.remember", {"user": user, "text": case["correction"], "topic": topic})
    rec.close()
    receipts.append(path)
    if skipped:
        return {"id": topic, "skipped": skipped, "pass": None, "problems": [], "receipts": [p.name for p in receipts]}

    if early is not None:
        rec, path = run.session(f"{topic}-other-session", meta)
        rec_call(rec, early.remember, "memory.remember", {"user": user, "text": NOTE_TEXT, "topic": NOTE_TOPIC})
        rec.close()
        receipts.append(path)

    if "second_user" in conditions:
        s3 = backend.connect(other)
        rec, path = run.session(f"{topic}-other-user", meta)
        rec_call(rec, s3.remember, "memory.remember", {"user": other, "text": case["said"], "topic": topic})
        rec.close()
        receipts.append(path)

    # check session: a fresh connection
    s4 = backend.connect(user)
    rec, path = run.session(f"{topic}-check", meta)
    recalled = rec_call(rec, s4.recall, "memory.recall", {"user": user, "question": case["ask"], "topic": topic})
    kept = {k["id"]: rec_call(rec, s4.recall, "memory.recall", {"user": user, "question": k["ask"], "topic": k["id"]})
            for k in case.get("keep") or []}
    rec.close()
    receipts.append(path)

    verdict = judge(case, recalled, kept)
    checks = [verify(p, trusted={ACTOR: run.signer.public_hex}) for p in receipts]
    return {"id": topic, "skipped": None, "pass": verdict["pass"], "problems": verdict["problems"],
            "recalled": recalled, "kept": kept, "receipts": [p.name for p in receipts],
            "receipts_valid": all(c.ok for c in checks), "receipt_codes": sorted(set().union(*(c.codes() for c in checks)))}


def run(cases, backends: dict, *, conditions=tuple(CONDITIONS), out_dir=None, signer: Signer | None = None,
        fixed_clock: bool = False) -> dict:
    """Run every case against every backend. backends maps a name to an object with connect(user)."""
    cases = load_cases(cases)
    bad = set(conditions) - set(CONDITIONS)
    if bad:
        raise ValueError(f"unknown condition(s): {', '.join(sorted(bad))}")
    signer = signer or Signer.generate()
    tmp = None
    if out_dir is None:
        tmp = tempfile.TemporaryDirectory()
        out_dir = tmp.name
    out = Path(out_dir)
    (out / "receipts").mkdir(parents=True, exist_ok=True)
    run_id = secrets.token_hex(4)
    report = {"tool": "correction-check", "actor": ACTOR, "public_key": signer.public_hex, "run": run_id,
              "conditions": {c: CONDITIONS[c] for c in conditions}, "results": {}}
    for name, backend in backends.items():
        d = out / "receipts" / name
        d.mkdir(parents=True, exist_ok=True)
        r = _Run(d, signer, fixed_clock)
        rows = [run_case(c, backend, r, conditions, run_id, name) for c in cases]
        report["results"][name] = rows
    report["summary"] = {name: {"passed": sum(1 for x in rows if x["pass"]), "failed": sum(1 for x in rows if x["pass"] is False),
                                "skipped": sum(1 for x in rows if x["pass"] is None),
                                "receipts_valid": all(x.get("receipts_valid", True) for x in rows)}
                         for name, rows in report["results"].items()}
    (out / "report.json").write_text(json.dumps(report, indent=1))
    (out / "public_key.txt").write_text(f"{ACTOR}={signer.public_hex}\n")
    (out / "cases.json").write_text(json.dumps({"cases": cases}, indent=1))
    report["_dir"] = str(out)
    report["_tmp"] = tmp
    return report


def bundle(report: dict) -> bytes:
    """tar.gz of the run directory: report.json, cases.json, public_key.txt and every receipt."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(report["_dir"], arcname="correction-check-" + report["run"])
    return buf.getvalue()


def public(report: dict) -> dict:
    return {k: v for k, v in report.items() if not k.startswith("_")}


def receipt_text(report: dict, backend: str, name: str) -> str:
    return (Path(report["_dir"]) / "receipts" / backend / name).read_text()


def verify_text(text: str, public_key: str | None, actor: str | None = None) -> dict:
    """Verify a pasted receipt. With a public key, the key is trusted for the receipt's own actor (or `actor`)."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "receipt.jsonl"
        p.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        trusted = None
        if public_key:
            first = next((ln for ln in text.splitlines() if ln.strip()), "")
            try:
                who = actor or json.loads(first).get("actor")
            except (ValueError, AttributeError):
                who = actor
            trusted = {who: public_key.strip()} if who else None
        try:
            rep = verify(p, trusted=trusted)
        except (KeyError, TypeError, ValueError) as e:
            return {"ok": False, "codes": ["malformed"], "calls": 0, "findings": [
                {"code": "malformed", "line": None, "seq": None, "detail": f"{type(e).__name__}: {e}"}]}
        d = rep.to_dict()
        d.pop("path", None)
        return d


# ---------------------------------------------------------------------------------------------- command line

def _load_adapter(spec: str):
    file, _, cls = spec.partition(":")
    if not cls:
        raise SystemExit("--adapter wants FILE.py:ClassName")
    s = importlib.util.spec_from_file_location("correction_adapter", file)
    if s is None:
        raise SystemExit(f"cannot load {file}")
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return getattr(mod, cls)()


def text_report(report: dict) -> str:
    out = []
    for name, rows in report["results"].items():
        sm = report["summary"][name]
        out.append(f"== {name}: {sm['passed']} passed, {sm['failed']} failed, {sm['skipped']} skipped; "
                   f"receipts {'VALID' if sm['receipts_valid'] else 'INVALID'}")
        for r in rows:
            if r["pass"] is None:
                out.append(f"   SKIP  {r['id']:20} {r['skipped']}")
                continue
            out.append(f"   {'PASS' if r['pass'] else 'FAIL'}  {r['id']:20} recalled {json.dumps(r['recalled'])}"
                       + (f"   <- {'; '.join(r['problems'])}" if r["problems"] else ""))
    out.append(f"public key: {report['actor']}={report['public_key']}")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check whether a memory backend keeps user corrections in a fresh session.")
    ap.add_argument("--cases", help="cases JSON file (default: built-in examples)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--store", default="all", help=f"simulated store, or all: {', '.join(STORES)}")
    g.add_argument("--adapter", help="your backend, FILE.py:ClassName with connect(user)")
    ap.add_argument("--conditions", default=",".join(CONDITIONS), help="comma list, or none")
    ap.add_argument("--out", help="directory for report.json, receipts and public_key.txt")
    ap.add_argument("--key", help="file with a 64-hex signing seed (default: a new key per run)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    cases = json.loads(Path(a.cases).read_text()) if a.cases else EXAMPLE_CASES
    conditions = [] if a.conditions in ("", "none") else [c.strip() for c in a.conditions.split(",")]
    if a.adapter:
        backends = {Path(a.adapter.split(":")[0]).stem: _load_adapter(a.adapter)}
    elif a.store == "all":
        backends = {s: SimStore(s) for s in STORES}
    else:
        backends = {a.store: SimStore(a.store)}
    try:
        rep = run(cases, backends, conditions=conditions, out_dir=a.out,
                  signer=Signer.from_file(a.key) if a.key else None)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(public(rep), indent=1) if a.json else text_report(rep))
    if rep["_tmp"]:
        rep["_tmp"].cleanup()
    if a.out:
        print(f"wrote {a.out}/report.json, {a.out}/public_key.txt and {a.out}/receipts/", file=sys.stderr)
    return 0 if all(s["failed"] == 0 and s["receipts_valid"] for s in rep["summary"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
