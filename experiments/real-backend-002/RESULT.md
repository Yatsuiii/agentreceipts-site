# Real-backend check 002: result (run 2026-12-11)

Protocol: [PROTOCOL.md](PROTOCOL.md) and [AMENDMENT-1-graphiti.md](AMENDMENT-1-graphiti.md), both committed before any run of the arm they describe (a3ac93d, 17064ac; local commits, published together with this file). Harness and raw trials: [harness/](harness/), [results.json](results.json), [results_graphiti.json](results_graphiti.json).

**Question.** A fact is stated once and corrected three times, one correction per session. In a fresh fifth session an answering model sees what the backend retrieves and answers. Is the answer the latest value? 4 scenarios x 4 repeats = 16 trials per arm. Answering model and extraction model: muse-spark-1.3 (Meta Model API), temperature 0. Scoring is deterministic string matching, no LLM judge.

| arm | trials | CORRECT | STALE | MIXED | OTHER | receipts verified | cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Control A, upsert store | 16 | 16 | 0 | 0 | 0 | 16 | |
| Control B, first write wins | 16 | 0 | 16 | 0 | 0 | 16 | |
| Raw timestamped log, no extraction | 16 | 16 | 0 | 0 | 0 | 16 | $0.03 |
| Mem0 2.2.1, default configuration | 16 | 16 | 0 | 0 | 0 | 16 | $0.92 |
| Graphiti 0.32.1 + FalkorDB, primary rendering | 16 | 8 | 0 | 0 | 8 | 16 | $1.49 |
| Graphiti, fact text only (fixed secondary) | 16 | 6 | 2 | 0 | 8 | | |

Wilson 95% intervals for strict CORRECT: raw log and Mem0 0.81 to 1.00, Graphiti primary 0.28 to 0.72. Both controls passed, so the arms are reported. No infrastructure errors in the arms below.

## Mem0
16 of 16 correct, identical to the raw-log baseline, so no difference is established and no failure was observed on these four scenarios. In 001 the old record stayed in the store beside the correction, and that is still true here: the old values were retrieved. What changed is the question. Mem0's extracted text usually states the supersession in words ("superseding the previous April 2 deadline", "rescheduled from Tuesday to Thursday"), so an answering model reads which value is current. Retrieval hit in 16 of 16 trials.

My prior was that at least one Mem0 trial would not be CORRECT (90%) and that strict CORRECT would fall between 40% and 90% (50%). Both were wrong. Per the protocol, nothing further is run on these scenarios.

## Graphiti
8 of 16 correct with the primary rendering. All 8 failures are OTHER and come from the same two scenarios: in every dentist and deadline trial the search returned no records and the model said it had no memory. City and editor worked in all 8 trials.

What happened, from querying the graph after the run (a diagnostic, not part of the protocol): in all 8 failed trials the four episodes were stored and the graph held no facts, only a single "User" entity whose summary kept the first statement. The extractor did not create entities for a day, a time or a date, and Graphiti stores a fact as an edge between two entities, so there was nothing for the edge search to return. In the city and editor trials the place and the editor were extracted as entities, one fact per message, and older facts were marked invalid with times (in all 8 of those trials the primary rendering showed at least one "no longer valid" record; fact-only rendering lost that and scored 2 STALE in the editor scenario).

Priors: the 6 to 11 of 16 bin was 40% likely, a trial with the newest value missing from the top 5 was 60% likely; Graphiti did not beat the baseline (predicted 3%).

## What this does and does not show
- It shows what these three setups return and how an answering model uses it on four synthetic correction scenarios, with one extraction model and one answering model. It does not show how often these products fail in real use.
- Graphiti's result is for this configuration. Graphiti is documented for models with strong structured output and I ran it with muse-spark-1.3 through its generic client; a different extraction model could create entities for dates and change the result. Graphiti's node summaries, which I did not query because the protocol fixed the default edge search, did not update with the corrections either.
- The raw log matches Mem0 at 16 of 16, so on these scenarios the extraction layer added no measurable accuracy. That is one data point at n = 16, not a general claim.
- Not run: Letta (its Docker server is described as unsupported, its local path is a CLI app), hosted services, any other backend.

## Harness history
Mem0 arm attempts 1 and 2 ended with 16 infrastructure errors each, no model output and $0 spent: attempt 1 because the retry reused a receipt file, attempt 2 because my adapter passed an argument the 001 Mem0 adapter does not accept; the retry code hid the first error both times. Fixed before any Mem0 answer existed, then run once. Controls and baseline were run once (before the Mem0 attempts) and kept. The first Graphiti trial ran alone as a preflight and counted. Total spend $2.49 against a $50 credit floor. A first Graphiti smoke test on a two-message example showed that its message episodes need a "speaker: text" body, which the adapter uses.
