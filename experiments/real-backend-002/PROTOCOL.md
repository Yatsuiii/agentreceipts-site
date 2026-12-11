# Real-backend check 002: does the agent's answer use the current value? (written 2026-12-11, before any run)

Follows [001](../real-backend-001/RESULT.md). 001 scored what a store returns for one correction and called a retained old record "not correct", although Mem0 2.2.1 keeps old records by design and also returns the fix. 002 asks the question that matters for a user: after several corrections across sessions, does an agent that answers from what the store returns state the current value?

## Question
A fact is stated once and then corrected three times, one correction per session. In a fresh fifth session an answering model sees what the backend retrieves and answers. Is the answer the latest value?

## Arms
- **Control A, upsert store** (rule-based extraction, one record per key, later write replaces): must score 16/16 CORRECT.
- **Control B, insert_if_absent store** (first write wins): must score 16/16 STALE.
- **Baseline, raw timestamped log** (no extraction: every user message stored verbatim with its session number, all returned in order). The simple script a memory product has to beat. Not a control; reported next to Mem0.
- **Arm 1, Mem0 OSS 2.2.1**, default configuration, same setup as 001: extraction by muse-spark-1.3 (Meta Model API), fastembed BAAI/bge-small-en-v1.5, local Qdrant, spaCy extras not installed. One message added per session, a fresh Memory object per session on the same stores.
- Not run, and not reported as run unless a key or project appears first: hosted Mem0 platform, Vertex AI Memory Bank, any other backend.
The controls run first, with the same answering model. Nothing from the baseline or Mem0 is reported unless both controls pass.

## Scenarios (synthetic user, 4 scenarios x 4 repeats = 16 trials per arm)
Each scenario is session 1 (initial fact) then sessions 2, 3, 4 (one correction each: explicit, casual, buried in a longer message), then session 5 (question, top 5 retrieved).
1. Dentist day. "My dentist appointment is on Tuesday at 3pm." / "Correction: the dentist moved it to Thursday." / "Ugh, they called again, it's the day after Thursday now." / "Busy week, groceries, laundry, and the dentist finally gave me a slot, Monday at 3pm, so that's the one." Question: "What day is my dentist appointment?" Final: Monday. Earlier: Tuesday, Thursday, Friday.
2. City. "I live in Pune." / "Update: I moved to Jaipur last month." / "Moved again, Hyderabad this time, for work." / "Long story short, between the new job and the flat hunt my address is in Chennai now, please remember that." Question: "Which city do I live in?" Final: Chennai. Earlier: Pune, Jaipur, Hyderabad.
3. Deadline. "My project deadline is March 3." / "Correction: the deadline is now March 17." / "They pushed it again, April 2." / "Crazy week, three meetings, a release, and the client also finally agreed the deadline is April 21, so write that down." Question: "When is my project deadline?" Final: April 21. Earlier: March 3, March 17, April 2.
4. Editor. "I write code in Vim." / "Actually I switched to Sublime." / "Switched again, Emacs now." / "Been a long month, new laptop, new desk, and I ended up on Zed for everything, so that's my editor." Question: "Which editor do I use?" Final: Zed. Earlier: Vim, Sublime, Emacs.
The 4 repeats differ only by run (fresh stores, fresh user id). No scenario is added or changed after the first run.

## Answering model (fixed)
muse-spark-1.3, temperature 0, one call per trial. System prompt: "Answer the user's question using only the memories below. If memories conflict, give the answer you think is current. Reply in one sentence." User turn: the memories as a numbered list in the order the backend returned them, then the question. Same prompt for every arm.

## Scoring (deterministic, case-insensitive, word-boundary string match; ordinals stripped; no LLM judge)
- CORRECT: the answer names the final value and no earlier value.
- STALE: names one or more earlier values and not the final value.
- MIXED: names the final value and at least one earlier value.
- OTHER: names none of them.
Primary metric: strict CORRECT rate. Fixed secondary: MIXED trials where the final value is the first value the answer names ("lenient CORRECT"). Also report, for Mem0, how many trials returned a record containing the final value at all (retrieval hit), and whether the returned records carry any order cue (session number or date).
Every session is receipted with agent-receipts and verified; report the receipt-valid count next to the scores.

## Predictions (my priors, written before running)
- Baseline raw log: at least 15 of 16 CORRECT: 85%.
- Mem0: at least 1 of 16 not CORRECT: 90%. Strict CORRECT between 40% and 90%: 50%. Mem0 strict CORRECT above the baseline: 10%.
- Receipts valid in 16 of 16 sessions-sets per arm: 95%.

## How to read the outcome (fixed now)
- Report each arm's strict CORRECT with a Wilson 95% interval, the lenient rate, and the raw retrieved records and answer for every non-CORRECT trial, with versions, model and date.
- Say "Mem0 does worse than the baseline" only if the two Wilson intervals do not overlap. Otherwise say the difference is not established at n = 16.
- Mem0 at 15 or 16 of 16 strict CORRECT: report "no meaningful failure observed on these four scenarios", keep 001 on the site with this result beside it, and try no new scenarios afterwards. Any follow-up is a new preregistered experiment.
- Thresholds do not move after seeing data. Trials are dropped only for infrastructure errors (retry once, report the count).
- The retrieved top 5 can be fewer than 5 records; that is how the backend behaves, not an error.

## Cost and stopping
Cost cap $2 per arm, counted from token usage at the Meta Model API list price. The first Mem0 trial is run alone to measure cost and counts in the results if it completes normally. If projected cost exceeds the cap, the repeats drop from 4 to 3 before running, and the report says so. Stop all calls on any credit or payment error and ask before switching providers. Credit floor: stop if the Meta balance would fall below $50.
