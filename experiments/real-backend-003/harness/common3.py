"""Check 003 (PROTOCOL.md): LongMemEval knowledge-update questions. Prompts, judging and scoring are fixed here before any run."""
import json, math, random, re
from pathlib import Path
DATA = Path("/run/media/Yatsuiii/Windows-SSD/claude_scratch/work/longmemeval/data/longmemeval_oracle.json")
SYSTEM = ("You are given memories from earlier conversations with the user, and today's date. Answer the question using only the memories. "
          "If memories conflict, give the most recent information unless the question asks about an earlier one. Reply briefly.")
JUDGE = ("I will give you a question, a correct answer, and a response from a model. Please answer yes if the response contains the correct answer. "
         "Otherwise, answer no. If the response is equivalent to the correct answer or contains all the intermediate steps to get the correct answer, you should also answer yes. "
         "If the response only contains a subset of the information required by the answer, answer no. In addition, if the response contains some previous information along with an "
         "updated answer, the response should be considered as correct as long as the updated answer is the required answer.\n\n"
         "Question: {q}\n\nCorrect Answer: {a}\n\nModel Response: {r}\n\nIs the model response correct? Answer yes or no only.")

def questions():
    d = json.loads(DATA.read_text())
    ku = [x for x in d if x["question_type"] == "knowledge-update" and not x["question_id"].endswith("_abs")]
    for x in ku: x["answer"] = str(x["answer"])          # two gold answers are bare integers in the file
    return sorted(ku, key=lambda x: x["question_id"])

def subset36(qs):
    ids = sorted(q["question_id"] for q in qs); pick = set(random.Random(0).sample(ids, 36))
    return [q for q in qs if q["question_id"] in pick]

def user_turns(session): return [t["content"] for t in session if t["role"] == "user"]

def parse_judgment(text):
    w = re.sub(r"[^a-z]", "", (text or "").strip().lower().split()[0]) if (text or "").strip() else ""
    return {"yes": True, "no": False}.get(w)          # None = unparsed, counted as not correct and reported

def _norm(t): return re.sub(r"\s+", " ", re.sub(r"[^\w\s:.]", " ", t.lower().replace(",", ""))).strip().rstrip(".")

def gold_alternatives(gold):
    alts = [gold]
    for m in re.finditer(r"\(([^)]*)\)", gold): alts.append(re.sub(r"^or\s+", "", m.group(1)))
    base = re.sub(r"\([^)]*\)", "", gold)
    alts += re.split(r"\s+or\s+", base)
    return [a for a in {_norm(a) for a in alts} if a]

def deterministic(answer, gold):
    a = _norm(answer)
    return any(re.search(r"(?<!\w)" + re.escape(alt) + r"(?!\w)", a) for alt in gold_alternatives(gold))

def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))

def sign_test(b, c):
    """Two-sided exact sign test on discordant pairs: b = A right and B wrong, c = A wrong and B right."""
    n = b + c
    if n == 0: return 1.0
    k = min(b, c); p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, round(2 * p, 4))
