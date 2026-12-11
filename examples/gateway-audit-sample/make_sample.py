"""Builds a synthetic gateway-style session and five tampered copies. All data is invented (example.invalid addresses)."""
import json, itertools, shutil, sys
from pathlib import Path
here = Path(__file__).parent; sys.path.insert(0, str(here.parents[1] / "public" / "py"))
from agent_receipts import Recorder, Signer, verify
ACTOR = "sample-gateway@example.invalid"
signer = Signer.from_seed(bytes(range(32)))          # published sample key, protects nothing
clk = (lambda c=itertools.count(): 1_800_100_000.0 + next(c) * 0.7)
p = here / "sample" / "session.jsonl"
if p.exists(): p.unlink()

def search(query): return {"matches": 3, "ids": ["c-101", "c-102", "c-107"]}
def export(object, count): raise PermissionError("blocked by policy 'no-bulk-pii-export' (requested 18402 records)")
def update(id, field, value): return {"updated": id, "field": field}
def approve(action, approver): return {"approved": True, "approver": approver, "channel": "chat"}
def post(channel, text): return {"posted": True, "channel": channel}

rec = Recorder(p, signer=signer, actor=ACTOR, clock=clk, meta={"synthetic": True, "agent": "scout-sample", "on_behalf_of": "alice@example.invalid"})
rec.call("crm.search_contacts", search, {"query": "renewals due this quarter"}, sources=["user:turn-1"])
try: rec.call("crm.export_records", export, {"object": "contacts", "count": 18402}, sources=["user:turn-2"])
except PermissionError: pass
rec.call("crm.update_record", update, {"id": "c-101", "field": "stage", "value": "renewal-sent"}, sources=["user:turn-3"])
rec.call("approval.request", approve, {"action": "post to #sales", "approver": "bob@example.invalid"}, sources=["user:turn-4"])
rec.call("chat.post_message", post, {"channel": "#sales", "text": "Renewal batch sent for 3 accounts."}, sources=["user:turn-4"])
rec.close()
(here / "sample" / "public_key.txt").write_text(f"# sample key: it is published here on purpose and protects nothing\n{ACTOR}={signer.public_hex}\n")

lines = p.read_text().splitlines()
def w(name, ls): (here / "tampered" / name).write_text("\n".join(ls) + "\n")
recs = [json.loads(l) for l in lines]
# 1 delete the blocked-export line
i = next(k for k, r in enumerate(recs) if r.get("tool") == "crm.export_records")
w("1_deleted_the_blocked_export.jsonl", lines[:i] + lines[i+1:])
# 2 edit a result (pretend the update touched a different record)
k = next(k for k, r in enumerate(recs) if r.get("tool") == "crm.update_record"); r = json.loads(lines[k]); r["args"]["id"] = "c-999"
w("2_edited_an_argument.jsonl", lines[:k] + [json.dumps(r, separators=(",", ":"))] + lines[k+1:])
# 3 swap two calls
a, b = 3, 4; l2 = lines[:]; l2[a], l2[b] = l2[b], l2[a]
w("3_reordered_two_calls.jsonl", l2)
# 4 cut the tail (drop the last call and the close)
w("4_truncated_the_tail.jsonl", lines[:-2])
# 5 a different signer rewrote the whole file
other = Signer.from_seed(bytes([7]) * 32); pr = here / "tampered" / "5_resigned_by_someone_else.jsonl"
if pr.exists(): pr.unlink()
r5 = Recorder(pr, signer=other, actor=ACTOR, clock=clk, meta={"synthetic": True})
r5.call("crm.search_contacts", search, {"query": "renewals due this quarter"}, sources=["user:turn-1"]); r5.close()
print("built", len(lines), "records")
