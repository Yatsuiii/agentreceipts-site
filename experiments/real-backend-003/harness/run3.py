"""Check 003 runner. Usage: python run3.py ARM   (ARM = floor | ceiling | full | mem0 | graphiti). Results: results3_<arm>.json (+ .jsonl as it goes)."""
import datetime, json, os, shutil, sys, tempfile, threading, uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
HERE = Path(__file__).parent
RB = Path("/run/media/Yatsuiii/Windows-SSD/claude_scratch/work/realbackend")
sys.path.insert(0, str(HERE)); sys.path.append(str(RB / "h2")); sys.path.append(str(RB / "h"))
import run2
from run2 import SPEND, begin, install_meter, KEY, CLIENT
from common3 import *

CAPS = {"floor": 1.5, "ceiling": 1.5, "full": 1.5, "mem0": 4.0, "graphiti": 7.0}
def chat(system, user, max_tokens=2500):
    r = CLIENT.chat.completions.create(model="muse-spark-1.3", temperature=0, max_tokens=max_tokens, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    return (r.choices[0].message.content or "").strip()

def answer_from(memories, q):
    mem = "\n".join(f"{i+1}. {m}" for i, m in enumerate(memories)) or "(no memories)"
    return chat(SYSTEM, f"Memories:\n{mem}\n\nToday's date: {q['question_date']}\n\nQuestion: {q['question']}")

def judge(q, resp):
    raw = chat("You are a careful grader.", JUDGE.format(q=q["question"], a=q["answer"], r=resp), 1500)
    return raw, parse_judgment(raw)

def session_date(s):  # '2023/05/25 (Thu) 20:21'
    return datetime.datetime.strptime(s.split(" (")[0] + " " + s.split(") ")[1], "%Y/%m/%d %H:%M").replace(tzinfo=datetime.timezone.utc)

def sessions(q): return list(zip(q["haystack_dates"], [user_turns(s) for s in q["haystack_sessions"]]))

# ---- arms: each returns (memories for the primary answer, extras dict) ----
def arm_floor(q): return [], {}
def arm_ceiling(q): return [t["content"] for s in q["haystack_sessions"] for t in s if t.get("has_answer")], {}
def arm_full(q): return [f"[{d}] {t}" for d, ts in sessions(q) for t in ts], {}

def arm_mem0(q):
    from backends import Mem0Backend
    root = HERE / "mem0root" / uuid.uuid4().hex[:10]; root.mkdir(parents=True)
    (root / "fastembed").symlink_to(RB / "fastembed")      # one shared embedding-model cache, not one download per question
    be, user = Mem0Backend(root, KEY), "u" + uuid.uuid4().hex[:8]
    try:
        for d, ts in sessions(q):
            msgs = [{"role": "user", "content": (f"(Conversation date: {d}) " if i == 0 else "") + t} for i, t in enumerate(ts)]
            be.m.add(msgs, user_id=user); be.new_session()
        mem = be.search(user, q["question"], 10)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return mem, {}

def arm_graphiti(q):
    from run_graphiti import GraphitiBackend
    from graphiti_core.nodes import EpisodeType
    be = GraphitiBackend()
    try:
        for d, ts in sessions(q):
            be.loop.run_until_complete(be.g.add_episode(name="session", episode_body="\n".join("User: " + t for t in ts), source=EpisodeType.message,
                source_description="user messages from one chat session", reference_time=session_date(d), group_id=be.group))
            be.new_session()
        mem = be.search("u", q["question"], 10)
        plain = list(be.plain)
    finally:
        try: be.loop.run_until_complete(be.g.close())
        except Exception: pass
    return mem, {"plain": plain}

ARMS = {"floor": arm_floor, "ceiling": arm_ceiling, "full": arm_full, "mem0": arm_mem0, "graphiti": arm_graphiti}

def one(arm, q):
    u0 = SPEND["usd"]
    mem, extra = ARMS[arm](q)
    ans = answer_from(mem, q); raw, j = judge(q, ans)
    row = {"id": q["question_id"], "question": q["question"], "gold": q["answer"], "retrieved": mem, "answer": ans, "judge_raw": raw[:200], "judge": j, "det": deterministic(ans, q["answer"])}
    if "plain" in extra:
        ans2 = answer_from(extra["plain"], q); raw2, j2 = judge(q, ans2)
        row.update(plain=extra["plain"], answer_plain=ans2, judge_plain=j2, det_plain=deterministic(ans2, q["answer"]))
    row["usd"] = round(SPEND["usd"] - u0, 4)   # approximate when questions run in parallel
    return row

def safe(arm, q):
    try: return one(arm, q)
    except Exception as e:
        try: return {**one(arm, q), "retried": True, "first_error": repr(e)[:300]}
        except Exception as e2: return {"id": q["question_id"], "infra_error": repr(e2)[:300], "first_error": repr(e)[:300]}

def main(arm):
    install_meter(); (HERE / "mem0root").mkdir(exist_ok=True)
    qs = questions(); cap = CAPS[arm]; begin(cap); log = HERE / f"results3_{arm}.jsonl"
    rows, note = [], {}
    resume = bool(os.environ.get("RESUME"))     # continue an arm whose process stalled; finished questions are never rerun
    if resume:
        rows = [json.loads(l) for l in log.read_text().splitlines() if l.strip()]
        done = {r["id"] for r in rows if "infra_error" not in r}; rows = [r for r in rows if r["id"] in done]
        if arm == "graphiti":                      # the first run projected over its cap and chose the preregistered seeded 36; keep that set (plus the 3 preflight items)
            keep = {q["question_id"] for q in subset36(questions())} | {q["question_id"] for q in questions()[:3]}; qs = [q for q in qs if q["question_id"] in keep]; note["subset36"] = True
        qs = [q for q in qs if q["question_id"] not in done]; note["resumed_after"] = len(done); print(f"resuming: {len(done)} done, {len(qs)} to run", flush=True)
        log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    else: log.write_text("")
    def record(r):
        rows.append(r); log.open("a").write(json.dumps(r) + "\n")
        print(json.dumps({k: r.get(k) for k in ("id", "judge", "det", "judge_plain", "usd", "infra_error")}), flush=True)
    pre = qs[:3] if arm in ("mem0", "graphiti") and not resume else []
    for q in pre:                                   # preflight: first 3 alone, they count
        record(safe(arm, q))
    if pre:
        c = [r["usd"] for r in rows if "usd" in r and "infra_error" not in r]
        proj = (sum(c) / max(1, len(c))) * len(qs); print(f"preflight mean ${sum(c)/max(1,len(c)):.3f}/q, projected ${proj:.2f} for {len(qs)} (cap ${cap})", flush=True)
        if len([r for r in rows if "infra_error" in r]) == 3: note["stopped"] = "3 consecutive infrastructure errors in preflight"; qs = []
        elif proj > cap: sub = {q["question_id"] for q in subset36(questions())}; qs = [q for q in qs if q["question_id"] in sub or q["question_id"] in {p["question_id"] for p in pre}]; note["subset36"] = True; print("projection above cap: seeded subset of 36 (plus preflight items)", flush=True)
    rest = [q for q in qs if q["question_id"] not in {r["id"] for r in rows}]
    fails = 0
    with ThreadPoolExecutor(max_workers=4 if arm in ("mem0", "graphiti") else 6) as ex:
        futs = [ex.submit(safe, arm, q) for q in rest]
        for f in as_completed(futs):
            r = f.result(); record(r)
            fails = fails + 1 if "infra_error" in r else 0
            if fails >= 3: note["stopped"] = "3 consecutive infrastructure errors"; [x.cancel() for x in futs]; break
    ok = [r for r in rows if "infra_error" not in r]
    out = {"date": datetime.date.today().isoformat(), "protocol": "real-backend-003", "arm": arm, "n": len(ok), "infra_errors": len(rows) - len(ok), "judge_correct": sum(r["judge"] is True for r in ok),
           "judge_unparsed": sum(r["judge"] is None for r in ok), "det_correct": sum(r["det"] for r in ok), "wilson95_judge": wilson(sum(r["judge"] is True for r in ok), len(ok)),
           "usd": round(SPEND["usd"] - SPEND["arm_start"], 4), **note, "trials": rows}
    if arm == "graphiti": out["judge_correct_plain"] = sum(r.get("judge_plain") is True for r in ok); out["det_correct_plain"] = sum(r.get("det_plain", False) for r in ok)
    (HERE / f"results3_{arm}.json").write_text(json.dumps(out, indent=1))
    print("DONE", arm, json.dumps({k: out[k] for k in ("n", "infra_errors", "judge_correct", "det_correct", "wilson95_judge", "usd")}), flush=True)

if __name__ == "__main__": main(sys.argv[1])
