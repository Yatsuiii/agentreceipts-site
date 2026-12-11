# Real-backend check 003: knowledge-update questions from LongMemEval (written 2026-12-11, before any run of any arm)

Follows [002](../real-backend-002/RESULT.md). 002 used four scenarios I wrote myself, and my choice of scenarios decided Graphiti's result. 003 uses questions written by others.

## Data
LongMemEval (Wu et al., ICLR 2025, [paper](https://arxiv.org/abs/2410.10813), code and data MIT licensed), file `longmemeval_oracle.json` from the Hugging Face dataset `xiaowu0162/longmemeval-cleaned`, 15,388,478 bytes, sha256 `821a2034d219ab45846873dd14c14f12cfe7776e73527a483f9dac095d38620c`. 500 items; I use the 78 with question_type "knowledge-update" and drop the 6 abstention items (id ends in "_abs"), leaving **72 questions**. Each has 2 chat sessions with dates (the oracle file holds only the evidence sessions, with no distractor sessions, so this is easier than the benchmark's S and M settings and not comparable to published scores). In all 72 the gold evidence turns are user turns (checked before writing this), so every arm ingests **user turns only**.
Some gold answers are the previous value ("my previous personal best", "before the 7/22 trip"), so the check is "answers the question as asked", not "states the latest value".

## Arms
All arms answer with the same model and prompt and are scored the same way.
- **Floor, no memory:** the question and the current date only. Measures guessing and prior knowledge.
- **Ceiling, evidence turns only:** only the turns flagged has_answer. Measures whether the answerer and judge can score a question at all.
- **Baseline, full history:** all user turns of both sessions, in order, each session headed by its date, all in context. No retrieval.
- **Mem0 2.2.1**, default configuration, same stack as 002 (extraction muse-spark-1.3, fastembed BAAI/bge-small-en-v1.5, local Qdrant). One add per session with its user turns as user messages, the first prefixed "(Conversation date: <session date>) ". Fresh Memory object per session on the same stores, fresh user id per question. Retrieval: search with the question, top 10.
- **Graphiti 0.32.1** with FalkorDB (image falkordb/falkordb digest sha256:56160275dcd432daf441e761873c0747016ae222d9be4218433f5d009bf02079), same adapter as 002 amendment 1 (muse-spark-1.3 via the generic client, fastembed embedder, identity reranker, default search). One message episode per session, body one line per user turn as "User: <turn>", reference time = the session date, fresh group per question. Top 10 edges. Primary rendering and fixed secondary (fact text only) as in the amendment.

## Answering and scoring
- Answering model muse-spark-1.3, temperature 0. System prompt: "You are given memories from earlier conversations with the user, and today's date. Answer the question using only the memories. If memories conflict, give the most recent information unless the question asks about an earlier one. Reply briefly." The user turn lists the memories (numbered, in the order the arm returned them; the baseline lists session-dated turns) then "Today's date: <question_date>" then the question.
- **Primary score: LongMemEval-style yes/no judgment** by muse-spark-1.3 at temperature 0, given the question, the gold answer and the response, with the benchmark's knowledge-update rule: a response that contains earlier information together with the correct answer counts as correct. The judge prompt is committed in the harness before the first run. The judge is the same model as the answerer, which can bias it; this is a deviation from 002's rule of no model judge, because gold answers are free text.
- **Secondary score, deterministic:** the gold answer, lowercased with punctuation removed and split on " or " and parenthetical alternatives, appears as a substring in the normalized response. Reported next to the primary, never instead of it.
- **Judge audit:** after all arms finish, I read 30 randomly chosen (seed 0) judged responses across arms and report how many I would have marked the same way.

## Gate
The floor must score at most 15% and the ceiling at least 80% on the primary score, otherwise the pipeline is not measuring memory and nothing else is reported as a result.

## Predictions (priors, written before running)
- Floor at most 15%: 85%. Ceiling at least 90%: 80%.
- Full history at least 85%: 70%.
- Mem0 between 40% and 80%: 55%. Mem0 at least 10 points below the full-history baseline: 80%.
- Graphiti below Mem0: 60%. Graphiti below 60%: 65%.
- At least one arm with a trial in which the evidence is missing from what it returned: 90%.

## How to read the outcome (fixed now)
- Report each arm's primary and secondary rate with a Wilson 95% interval, and compare arms on the same questions with paired counts (questions one arm got right and the other wrong) and a two-sided exact sign test. Say an arm is worse only if p < 0.05; otherwise say the difference is not established at n = 72.
- Report every non-correct response with what the arm returned, so the cause (not retrieved, retrieved and misread, not extracted) is visible. Do not change prompts, scoring or question set after seeing results. Questions are dropped only for infrastructure errors (retry once on fresh state, record both errors, stop an arm after three consecutive failed questions).
- Spend caps: Mem0 $4, Graphiti $7, other arms $1.5 combined, and the $50 Meta credit floor. The first 3 questions of each memory arm run alone as a preflight and count if they complete normally; if the arm projects over its cap, it runs a seeded (seed 0) random 36 of the 72, the same 36 for both memory arms, and the report says so. Up to 4 questions run in parallel; this does not change any result.

## Limits stated in advance
72 questions, one extraction/answering/judging model, oracle subset without distractors, user-turn-only ingestion, one configuration per backend. Not run: LongMemEval S and M, Letta, hosted services. Results are not comparable to LongMemEval's published scores.
