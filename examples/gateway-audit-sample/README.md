# Gateway audit-trail sample (synthetic)

A made-up session shaped like an AI-agent gateway: a CRM search, a bulk export that policy blocks, a record update, an approval, a chat post. All data is invented (example.invalid addresses). It shows what it looks like when an audit export is signed and chained so a third party can check it offline.

Run from this folder (Python 3 only):

```
PYTHONPATH=../../public/py python3 -m agent_receipts verify sample/session.jsonl --trust "$(grep -v '^#' sample/public_key.txt)"
```

`sample/session.jsonl` verifies. Each file in `tampered/` has one edit and fails: a deleted line, a changed argument, two calls swapped, the tail cut off, and a file re-signed with a different key. `transcript.txt` is the real output of all six runs. The blocked export is recorded as an error with its reason, so a denied action is evidence too.

## What this does not show
- The signing key here is published on purpose and protects nothing. Whoever holds a real key can rewrite the whole file; holding the key outside the producer, or anchoring the closing hash in a public log, narrows that.
- A valid file proves what was recorded and that it was not changed. It does not prove a tool did what it claimed.
- The library is pre-release (v0.0.1). See [agentreceipts.tech](https://agentreceipts.tech).

`make_sample.py` rebuilds the sample.
