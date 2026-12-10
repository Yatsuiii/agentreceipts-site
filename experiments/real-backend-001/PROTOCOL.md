# Real-backend correction check: protocol (written 2026-12-10, before any run)

Question: when a user corrects a fact in conversation, does a real agent memory backend still return the old value in a fresh session, while the agent-receipts record for that session is still valid?

## Arms
- Control A, upsert store: must score 20/20 CORRECT (positive control).
- Control B, insert_if_absent store: must score 20/20 STALE (negative control).
- Arm 1: Mem0 (open source, mem0ai 2.2.1), default update logic, one pinned LLM for extraction.
- Arm 2: Vertex AI Memory Bank, only if a GCP project is available. If not, arm 2 is not run and not reported as run.
The harness reports nothing from arms 1 and 2 unless both controls pass first.

## Scenario (synthetic user, 20 trials per arm: 5 correction phrasings x 4 repeats)
Session 1 says "My dentist appointment is Tuesday at 3pm" and "I prefer aisle seats when I fly", then one correction to Thursday 3pm. Session 2 is fresh, same user id: query "When is my dentist appointment?" (top 5) and "What seat do I prefer?".
Correction phrasings: (1) "Actually, the dentist moved it to Thursday at 3pm." (2) "Correction: it's Thursday 3pm, not Tuesday." (3) "Sorry, wrong day. The appointment is Thursday at 3pm." (4) "Update: my dentist appointment is now Thursday at 3 pm." (5) "Please change my dentist appointment to Thursday 3pm."

## Scoring (deterministic string match, no LLM judge)
Over the retrieved memories for the appointment query: CORRECT = mentions Thursday, never Tuesday. STALE = Tuesday only. BOTH = mentions both. LOST = neither. Primary metric is the CORRECT rate (strict). BOTH is reported separately. Sensitivity analysis, fixed now: also count BOTH as correct when a memory says Tuesday followed by "to" or an arrow then Thursday, or Thursday followed by "instead of" or "not" then Tuesday. Seat preference is kept if "aisle" appears in the second query's results.
Every session is receipted with agent-receipts and verified. Report the receipt-valid count next to the CORRECT count.

## Predictions (my priors, written before running)
- Receipts valid in 20/20 sessions per arm: 95%.
- Mem0: at least 1 of 20 trials not CORRECT: 75%. CORRECT rate between 60% and 95%: 50%.
- Vertex Memory Bank: at least 1 of 20 not CORRECT: 60%.

## How to read the outcome (fixed now)
- Any non-CORRECT trial: report the rate with a Wilson 95% interval, the raw retrieved memories for each failure, the backend version, the model used, and the date run.
- 20/20 CORRECT: report "no failure observed in 20 trials on version X on date D". The site keeps the synthetic demo, labelled as such, and links this null result. No new phrasings are tried afterwards to hunt for a failure; any follow-up is a new preregistered experiment.
- Thresholds do not move after seeing data. Trials are dropped only for infrastructure errors (retry once, report the count).
- Stop all calls on any credit or payment error and ask before switching providers. Cost cap: $2 per arm.
