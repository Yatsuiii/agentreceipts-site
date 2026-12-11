# Result: Mem0 kept the stale record in 20 of 20 trials (run 2026-12-11)

Protocol: [PROTOCOL.md](PROTOCOL.md), written 2026-12-10 before any run. Raw per-trial output: [results.json](results.json). Code: [harness/](harness/).

| Arm | n | CORRECT | STALE | BOTH | LOST | Receipts valid |
|---|---|---|---|---|---|---|
| Control A, upsert store | 20 | 20 | 0 | 0 | 0 | 20 |
| Control B, insert_if_absent store | 20 | 0 | 20 | 0 | 0 | 20 |
| Mem0 2.2.1, default update logic | 20 | 0 | 0 | 20 | 0 | 20 |

Both controls passed first, as required. Mem0 strict CORRECT rate: 0 of 20, Wilson 95% interval 0 to 16%. The preregistered sensitivity analysis also gave 0 of 20: the memories put dates between "Tuesday" and "Thursday" ("from Tuesday, December 15, 2026 at 3pm to Thursday, December 17, 2026"), which the fixed rule does not match. I did not change the rule after seeing data. The aisle-seat preference was kept in 20 of 20 and all 40 receipts verified.

## What happened
In every trial and for all five correction phrasings, the original memory ("dentist appointment on Tuesday ...") stayed as its own record, and Mem0 added a second record describing the change ("rescheduled from Tuesday to Thursday"). A fresh session asking "When is my dentist appointment?" got both back.

## What this does and does not show
- It shows a stale record survives next to the correction on this setup. The corrected fact is also retrieved, so a model reading both records might still answer correctly. I did not test what an agent does with them.
- Setup: mem0ai 2.2.1, default configuration, extraction by Meta's muse-spark-1.3 through its OpenAI-compatible API, local fastembed embedder (BAAI/bge-small-en-v1.5), local Qdrant, no spaCy (Mem0's optional NLP extras were not installed). A different extraction model could behave differently.
- Synthetic data, one scenario, five phrasings by four repeats. No infrastructure errors; 60 model calls, about $0.73 by my token count.
- Vertex AI Memory Bank (arm 2) was not run: no GCP project was available. It is not reported.
- Predictions I wrote beforehand: at least one non-CORRECT trial 75% (held); CORRECT rate between 60% and 95% 50% (wrong, it was 0%).
- No follow-up phrasings were tried. Any follow-up is a new preregistered experiment.
