# Real-backend check 003: result (run 2026-12-11)

Protocol: [PROTOCOL.md](PROTOCOL.md), committed before any arm ran (74c82b9). Harness, raw trials and per-question judgments: [harness/](harness/), `results3_*.json`. Data: LongMemEval oracle file (sha256 in the protocol), 72 knowledge-update questions written by others. One extraction, answering and judging model (muse-spark-1.3). Not comparable to published LongMemEval scores: the oracle file has no distractor sessions.

## Result
Judged correct (LongMemEval-style yes/no judgment, primary score). Mem0 ran on all 72 questions. Graphiti ran on the preregistered seeded subset of 36 plus the 3 preflight questions (39), because its preflight projected $13.31 against a $7 cap. The second table compares every arm on those same 39.

| arm | all 72 questions | 95% interval |
| --- | --- | --- |
| Floor, no memory | 0 of 72 | 0 to 5% |
| Ceiling, evidence turns only | 68 of 72 (+1 unparsed) | 87 to 98% |
| Baseline, full user history in context | 68 of 72 (+1 unparsed) | 87 to 98% |
| Mem0 2.2.1 | 61 of 72 (85%) | 75 to 91% |

| arm | the 39 questions Graphiti ran | 95% interval |
| --- | --- | --- |
| Floor | 0 of 39 | 0 to 9% |
| Ceiling | 38 of 39 | 87 to 99% |
| Full history | 38 of 39 | 87 to 99% |
| Mem0 | 33 of 39 (85%) | 70 to 93% |
| Graphiti 0.32.1 + FalkorDB, primary rendering | 28 of 39 (72%) | 56 to 84% |
| Graphiti, fact text only (fixed secondary) | 18 of 39 (46%) | |

The gate passed (floor 0%, ceiling 94%).

Paired, same questions, two-sided exact sign test (the rule fixed in the protocol: "worse" only if p < 0.05):

| comparison | A right and B wrong | B right and A wrong | p | reading |
| --- | --- | --- | --- | --- |
| Mem0 vs full history, 72 questions | 4 | 11 | 0.12 | not established |
| Mem0 vs full history, the 39 | 1 | 6 | 0.13 | not established |
| Graphiti vs Mem0, the 39 | 4 | 9 | 0.27 | not established |
| **Graphiti vs full history, the 39** | 0 | 10 | **0.002** | **Graphiti worse** |

## What the numbers say
- On these questions, handing the model the whole (short, user-turns-only) history beats both memory systems. Graphiti is statistically worse than that baseline; Mem0 is 4 to 11 questions behind it, which at n = 72 is not enough to call.
- Graphiti's temporal fields do real work. With the same retrieval, showing each fact with its "valid from" and "no longer valid since" dates scored 28 of 39, and fact text alone scored 18 of 39.
- Mem0's 11 misses were all questions the full-history arm got right. Most wrong answers look like an earlier value ("37 coins" for 38, "3 restaurants" for 4, "$350" for $420, "Hawaii" for Paris, "6 months" for 9); I did not check each against the chat turn by turn. None says it does not know. Graphiti's 11 misses: 2 say they do not know, 1 was also missed by full history. Graphiti returned records in every trial (unlike 002, where it returned none for date-valued facts).
- The deterministic gold-substring score is lower than the judge's (Mem0 52 of 72 against 61, Graphiti 24 of 39 against 28) because gold answers are phrased freely; it never exceeds the judge here.

## Predictions, scored
- Floor at most 15%: right (0%). Ceiling at least 90%: right (94%).
- Full history at least 85%: right (94%).
- Mem0 between 40% and 80%: wrong (85%). Mem0 at least 10 points below full history: wrong by a hair (9.7 points).
- Graphiti below Mem0: right in direction (72% against 85%), not established statistically. Graphiti below 60%: wrong (72%).
- At least one trial with the evidence missing from what an arm returned: not measured, so not scored.

## Judge audit (as the protocol requires)
30 judged responses drawn with seed 0 across the five arms, read by me against the gold answers: I agree with the judge on all 29 that it scored yes or no, and the one the judge left unparsed (an empty judge reply) I would have marked correct. Two judge replies were empty in total (one in the ceiling arm, one in the full-history arm), counted as not correct as the protocol says; both responses look correct, so those two arms' true scores are probably one point higher each. The judge is the same model as the answerer, which can bias it; this audit is 30 items.

## Deviations and disclosures
- **Two integer gold answers** broke the deterministic scorer (a harness bug); fixed by reading answers as strings and all baseline arms rerun from scratch (the first floor attempt is kept in the harness history, not in the results).
- **Mem0 arm resumed after question 66.** My harness created a fresh Mem0 directory per question, so each question re-downloaded the embedding model, and the downloads began to time out and stall. I stopped the process, pointed all questions at one shared model cache, added a resume mode that never reruns a finished question, and finished the last 6. No prompt or scoring changed.
- **Graphiti arm resumed after question 12.** It stalled with request timeouts to the Meta API (3 questions failed twice, recorded as infrastructure errors in the first process). Graphiti's default internal concurrency of 20 calls per question times 4 parallel questions is the likely cause. I stopped it, set Graphiti's concurrency limit to 4, and resumed on the same preregistered 39-question set; the three failed questions were attempted again in the resumed process and all 39 completed. This is a second attempt on those three questions beyond the protocol's single retry, made after changing a setting that does not affect results.
- **Spend cap.** The $7 Graphiti cap was enforced per process and the arm ran as two processes, so its total is above $7 (I estimate about $9, including the timed-out calls). Across everything since 002 the token ledger shows $17.63, which leaves roughly $59 against the $50 credit floor if the $77.25 balance read earlier tonight was right; I could not open the billing page afterwards to confirm.
- **Parallelism** was 4 questions at a time for the memory arms; the per-question cost column in the raw files is therefore approximate.
- **Graphiti subset.** The preregistered rule ran Graphiti on 36 seeded questions (plus the 3 preflight questions), not all 72.

## Limits
72 questions (39 for Graphiti), one extraction, answering and judging model, oracle subset without distractor sessions, user-turn-only ingestion, one configuration per backend, a self-judging judge. A different extraction model could change Graphiti's and Mem0's results. This says nothing about LongMemEval's S and M settings, which have long distractor histories where a full-history baseline is not available.
