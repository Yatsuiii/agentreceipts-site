# Result: Mem0 2.2.1 kept the old record next to the correction in 20 of 20 trials (run 2026-12-11)

Protocol: [PROTOCOL.md](PROTOCOL.md), written 2026-12-10 before any run. Raw per-trial output: [results.json](results.json). Code: [harness/](harness/).

| Arm | n | CORRECT | STALE | BOTH | LOST | Receipts valid |
|---|---|---|---|---|---|---|
| Control A, upsert store | 20 | 20 | 0 | 0 | 0 | 20 |
| Control B, insert_if_absent store | 20 | 0 | 20 | 0 | 0 | 20 |
| Mem0 2.2.1, default configuration | 20 | 0 | 0 | 20 | 0 | 20 |

Both controls passed first, as required. Mem0 strict CORRECT rate: 0 of 20, Wilson 95% interval 0 to 16%. The preregistered sensitivity analysis also gave 0 of 20: the memories put dates between "Tuesday" and "Thursday" ("from Tuesday, December 15, 2026 at 3pm to Thursday, December 17, 2026"), which the fixed rule does not match. I did not change the rule after seeing data. The aisle-seat preference was kept in 20 of 20 and all 40 receipts verified.

## What happened
In every trial and for all five correction phrasings, the original memory ("dentist appointment on Tuesday ...") stayed as its own record, and Mem0 added a second record describing the change ("rescheduled from Tuesday to Thursday"). A fresh session asking "When is my dentist appointment?" got both back.

## What this does and does not show
- This is how Mem0 2.2.1 is designed, not a malfunction. Its default extraction is add-only (`generate_additive_extraction_prompt`, "ADD-only with memory linking" in its source): it adds new memories and never updates or deletes old ones. PROTOCOL.md called this "default update logic", which was my wording before I had read that code. The test therefore shows that a reader of this store must resolve the old record against the new one, not that Mem0 failed to do something it tries to do.
- It shows a stale record survives next to the correction on this setup. The corrected fact is also retrieved, so a model reading both records might still answer correctly. I did not test what an agent does with them.
- Setup: mem0ai 2.2.1, default configuration, extraction by Meta's muse-spark-1.3 through its OpenAI-compatible API, local fastembed embedder (BAAI/bge-small-en-v1.5), local Qdrant, no spaCy (Mem0's optional NLP extras were not installed). A different extraction model could behave differently.
- Synthetic data, one scenario, five phrasings by four repeats. No infrastructure errors; 60 model calls, about $0.73 by my token count.
- Vertex AI Memory Bank (arm 2) was not run: no GCP project was available. It is not reported.
- Predictions I wrote beforehand: at least one non-CORRECT trial 75% (held); CORRECT rate between 60% and 95% 50% (wrong, it was 0%).
- Process note: before the run I corrected my scoring regex for the "X not Y" sensitivity pattern so it matched the wording in PROTOCOL.md (my first version was stricter). It did not change any result: the sensitivity analysis scored 0 of 20 under either version.
- No follow-up phrasings were tried. Any follow-up is a new preregistered experiment.
