# Amendment 1 to 002: add Graphiti as a second real backend (written 2026-12-11, before any Graphiti trial was scored)

Everything in PROTOCOL.md stands. This adds one arm and fixes how it is read. The Mem0 arm of 002 was still running when this was written; its result is not used here and nothing below is chosen after seeing it.

## Why
Mem0's extraction is add-only by design, so "does the answer use the current value" mostly tests whether the answering model can pick the latest of several records. Graphiti (the open engine behind Zep) is built to track facts that change: it stores facts as edges with valid and invalid times and invalidates contradicted edges. It is the fairest real test of a system that claims to handle corrections.

## Arm 2: Graphiti
- Software: graphiti-core 0.32.1; FalkorDB container, image falkordb/falkordb:latest, digest sha256:56160275dcd432daf441e761873c0747016ae222d9be4218433f5d009bf02079, one fresh container for the run, a fresh group id per trial.
- LLM for extraction: muse-spark-1.3 through the Meta Model API with Graphiti's OpenAIGenericClient (temperature 0). Embeddings: BAAI/bge-small-en-v1.5 via fastembed (local). Cross-encoder: an identity ranker (the default needs an OpenAI key), so ranking is Graphiti's own hybrid search order. Default search configuration, top 5 edges.
- Input: one message per session as an episode of type message, body "User: <message>", reference time = 2026-12-01 plus (session number - 1) days, so sessions are one day apart. Same scenarios, same session order, same question as PROTOCOL.md.
- The same fresh-session rule: a new Graphiti object per session on the same database.

## How retrieved records reach the answering model (fixed now)
- Primary rendering: each returned edge as its fact text, followed by " (valid from YYYY-MM-DD)" if valid_at is set and " (no longer valid since YYYY-MM-DD)" if invalid_at is set. This is what the library exposes on each result, so it is what an agent built on it can show.
- Fixed secondary rendering: fact text only, from the same retrieval, answered by the same model and prompt. Reported next to the primary, never instead of it.
- Everything else (answering model, system prompt, scoring, intervals, rules for reading the outcome) is as in PROTOCOL.md. The primary metric for this arm is the primary rendering.

## Predictions for Graphiti (my priors, written before running)
- Primary rendering strict CORRECT of at least 12 of 16: 45%. Between 6 and 11 of 16: 40%. Under 6 of 16: 15%.
- Graphiti strict CORRECT above the raw-log baseline, with non-overlapping Wilson intervals: 3%. (The baseline is expected near 16 of 16.)
- At least one trial in which the newest value is returned only as an invalidated edge, or is missing from the top 5: 60%.
- All sessions receipt-valid: 95%.

## Rules
- The first Graphiti trial runs alone to measure cost and counts in the results if it completes normally. Cost cap $5 for the arm; if the first trial projects above that, repeats drop from 4 to 3 before running and the report says so. Credit floor of $50 on the Meta balance still applies.
- No silent retries: an infrastructure error is retried once on fresh state, both errors are recorded, and the arm stops after two consecutive failed trials. Infrastructure errors are reported with their count.
- Reading the outcome follows PROTOCOL.md, including: no threshold or scenario changes after seeing data, and "worse than the baseline" only if the Wilson intervals do not overlap.
- Not run: Letta (its Docker server is described as unsupported and its current local path is a CLI app I cannot script), any hosted service.

## Harness history, disclosed
- Mem0 arm, attempt 1 of 3: 16 infrastructure errors, no model output, $0, because the harness reused a receipt file on retry. Attempt 2: 16 infrastructure errors, $0, because the harness passed an argument the 001 Mem0 adapter does not accept. The retry code hid the first error in both. Both were harness bugs fixed before any Mem0 answer existed. Controls and baseline were run once and kept.
- For this arm a one-trial preflight per backend runs before the full arm, and a smoke run of Graphiti on a two-message example (not a scenario) showed that Graphiti's message episodes need a "speaker: text" body, which the adapter now uses.
