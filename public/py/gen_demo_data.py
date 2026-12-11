"""Regenerate ../data/demo.json from the real SDK: both memory stores, plus what verify says after each single-record edit."""
import json, tempfile
from pathlib import Path
import memory_demo as m
from agent_receipts import Signer, verify


def edited(receipt: Path, seq: int, value: str, signer: Signer) -> dict:
    lines = receipt.read_text().splitlines()
    i = next(n for n, line in enumerate(lines) if json.loads(line).get("seq") == seq)
    rec = json.loads(lines[i])
    rec["args"]["value"] = value
    lines[i] = json.dumps(rec, sort_keys=True, separators=(",", ":"))
    copy = receipt.with_suffix(".edited.jsonl")
    copy.write_text("\n".join(lines) + "\n")
    return m._verified(copy, signer)


out = {"stores": {}}
signer = Signer.from_seed(m.DEMO_SEED)
with tempfile.TemporaryDirectory() as d:
    w = Path(d)
    for mode in ("upsert", "insert_if_absent"):
        case = m.run_case(mode, mode, w)
        r1 = w / f"{mode}.session1.jsonl"
        calls = [r for r in case["receipts"]["session1"]["records"] if r["type"] == "call"]
        out["stores"][mode] = {
            "behaviour": case["store_behaviour"],
            "calls": [{"seq": r["seq"], "tool": r["tool"], "key": r["args"]["key"], "value": r["args"]["value"]} for r in calls],
            "receipt_valid": case["receipts"]["session1"]["verify"]["ok"],
            "recalled": case["check"]["recalled"], "expected": case["check"]["expected"], "pass": case["check"]["pass"],
            "edits": {str(r["seq"]): edited(r1, r["seq"], "Wednesday 3:00 pm", signer) for r in calls},
        }
json.dump(out, open("../data/demo.json", "w"), indent=1)
print(json.dumps(out["stores"]["insert_if_absent"]["edits"], indent=1))
