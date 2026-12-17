# correction-check

Runs correction cases against a memory backend and signs every session with agent-receipts.
Browser version: `/try/` on the site. Engine: `public/py/correction_check.py` (Python 3.10+, standard library only).

## Cases

```json
{"cases": [
  {"id": "appointment",
   "said": "My dentist appointment is Tuesday at 3 pm.",
   "correction": "Correction: the dentist appointment moved to Thursday at 3 pm.",
   "ask": "When is my dentist appointment?",
   "expect": "Thursday", "not": "Tuesday",
   "keep": [{"id": "seat", "said": "I prefer aisle seats.", "ask": "Which seat do I prefer?", "expect": "aisle"}]},
  {"id": "standing-meeting", "said": "Keep my standing 1:1 with Priya on Mondays.",
   "forget": true, "ask": "Do I have a standing 1:1 with Priya?", "not": "Priya"}
]}
```

A case passes when the memories a fresh session recalls contain `expect`, contain no `not`, and every `keep` fact still
comes back. Matching is a case-insensitive substring match on the recalled memories, not on a generated answer.

## Sessions per case

| session | what happens |
|---|---|
| write | `said`, each `keep.said`, then the correction (or forget) |
| other-session | condition `two_sessions`: a connection opened before the correction writes an unrelated note after it |
| other-user | condition `second_user`: another user states the original `said` |
| check | new connection, `recall(ask)` and `recall(keep.ask)` |

Condition `retry` sends the correction twice. All three are on by default; `--conditions none` turns them off.

## Backends

```python
class Backend:
    def connect(self, user): ...          # one agent session for one user

# the object connect() returns:
    def remember(self, text, topic): ...  # -> JSON-able
    def recall(self, question, topic): ...# -> list of str
    def forget(self, text, topic): ...    # optional; forget cases are skipped without it
```

`topic` is the case id. Key/value stores can use it; text memories can ignore it.

| file | what |
|---|---|
| `http_adapter.py` | a JSON-over-HTTP service, `CORRECTION_CHECK_URL`, optional `CORRECTION_CHECK_TOKEN`; paths in the docstring |
| `kv_server.py` | a local service for `http_adapter.py`, with one of the simulated stores' planted faults |
| `mem0_adapter.py` | Mem0 open source (`pip install mem0ai`, LLM key needed). Checked only against a stand-in in the tests, not against Mem0 itself |
| `cases.example.json` | the example cases |

## Run

```sh
python3 ../../public/py/correction_check.py                                   # example cases, every simulated store
python3 kv_server.py --store dropped_correction &
python3 ../../public/py/correction_check.py --cases cases.example.json --adapter http_adapter.py:Backend --out run1
PYTHONPATH=../../public/py python3 -m agent_receipts verify \
    run1/receipts/http_adapter/001-appointment-write.receipt.jsonl --trust-file run1/public_key.txt
```

`--out` writes `report.json`, `cases.json`, `public_key.txt` and one receipt per session. Each run uses a new signing key
unless `--key FILE` is given (`python -m agent_receipts keygen FILE`). Exit code 1 when any case fails.
