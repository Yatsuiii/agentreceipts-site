"""Graphiti arm of 002 (AMENDMENT-1-graphiti.md). Preflight trial first, counts if normal. No silent retries."""
import asyncio, datetime, json, os, shutil, sys, tempfile, uuid
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE)); sys.path.append(str(HERE.parent / "h"))
import run2
from run2 import SCENARIOS, SPEND, summ, begin, install_meter, KEY, trial
from scoring import classify, wilson
os.environ["FASTEMBED_CACHE_PATH"] = str(HERE.parent / "fastembed")
from graphiti_core import Graphiti
from graphiti_core.driver.falkordb_driver import FalkorDriver
from graphiti_core.llm_client.openai_generic_client import OpenAIGenericClient
from graphiti_core.llm_client.config import LLMConfig
from graphiti_core.embedder.client import EmbedderClient
from graphiti_core.cross_encoder.client import CrossEncoderClient
from graphiti_core.nodes import EpisodeType

class Emb(EmbedderClient):
    def __init__(self):
        from fastembed import TextEmbedding
        self.m = TextEmbedding("BAAI/bge-small-en-v1.5")
    async def create(self, input_data):
        items = [input_data] if isinstance(input_data, str) else list(input_data)
        return [float(x) for x in next(self.m.embed(items[:1]))]
    async def create_batch(self, input_data_list):
        return [[float(x) for x in v] for v in self.m.embed(list(input_data_list))]
class Identity(CrossEncoderClient):
    async def rank(self, query, passages): return [(p, 1.0 / (i + 1)) for i, p in enumerate(passages)]
EMB = None
BASE = datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc)

class GraphitiBackend:
    def __init__(self):
        global EMB
        EMB = EMB or Emb()
        self.loop = asyncio.new_event_loop(); self.group = "t" + uuid.uuid4().hex[:10]; self.plain = []; self._open()
    def _open(self):
        drv = FalkorDriver(host="127.0.0.1", port=6390, database="g002")
        llm = OpenAIGenericClient(config=LLMConfig(api_key=KEY, model="muse-spark-1.3", small_model="muse-spark-1.3", base_url="https://api.meta.ai/v1", temperature=0.0, max_tokens=4000))
        self.g = Graphiti(graph_driver=drv, llm_client=llm, embedder=EMB, cross_encoder=Identity())
        self.loop.run_until_complete(self.g.build_indices_and_constraints())
    def new_session(self):
        self.loop.run_until_complete(self.g.close()); self._open()
    def add(self, user, text, fact=None, session=None):
        self.loop.run_until_complete(self.g.add_episode(name=f"s{session}", episode_body="User: " + text, source=EpisodeType.message,
            source_description="user message", reference_time=BASE + datetime.timedelta(days=session - 1), group_id=self.group))
    def search(self, user, q, k=5):
        res = self.loop.run_until_complete(self.g.search(q, group_ids=[self.group], num_results=k))
        d = lambda t: t.date().isoformat()
        self.plain = [e.fact for e in res]
        return [e.fact + (f" (valid from {d(e.valid_at)})" if e.valid_at else "") + (f" (no longer valid since {d(e.invalid_at)})" if e.invalid_at else "") for e in res]

if __name__ == "__main__":
    (HERE / "tmp").mkdir(exist_ok=True); install_meter()
    res = {"date": datetime.date.today().isoformat(), "protocol": "real-backend-002 amendment 1", "arm": "graphiti", "trials": []}
    cap, rows, consecutive_fail = 5.0, [], 0
    begin(cap); t_first = None
    for rep in range(4):
        for sc in SCENARIOS:
            tmp = Path(tempfile.mkdtemp(dir=HERE / "tmp")); u0 = SPEND["usd"]
            try: row = trial(lambda s: GraphitiBackend(), sc, tmp); consecutive_fail = 0
            except Exception as e:
                tmp2 = Path(tempfile.mkdtemp(dir=HERE / "tmp"))
                try: row = {**trial(lambda s: GraphitiBackend(), sc, tmp2), "retried": True, "first_error": repr(e)[:300]}; consecutive_fail = 0
                except Exception as e2: row = {"scenario": sc["name"], "infra_error": repr(e2)[:300], "first_error": repr(e)[:300]}; consecutive_fail += 1
            shutil.rmtree(tmp, ignore_errors=True)
            row["usd"] = round(SPEND["usd"] - u0, 4); rows.append(row); print(json.dumps({k: row.get(k) for k in ("scenario", "class", "class_plain", "usd", "infra_error", "first_error")}), flush=True)
            if consecutive_fail >= 2: print("STOP: two consecutive infrastructure errors"); res["stopped"] = "two consecutive infrastructure errors"; break
            if t_first is None and "usd" in row:
                t_first = row["usd"]; proj = t_first * 16; print(f"first trial ${t_first}, projected ${proj:.2f} for 16", flush=True)
                if proj > cap: print("projection above cap: reducing repeats to 3"); res["repeats_reduced_to_3"] = True
        else: continue
        break
    res["summary"] = summ(rows); res["summary_plain"] = {"n": len([r for r in rows if "class_plain" in r]), **{k: sum(r.get("class_plain") == k for r in rows) for k in ("CORRECT", "STALE", "MIXED", "OTHER")}}
    res["trials"] = rows; res["usd"] = round(SPEND["usd"] - SPEND["arm_start"], 4)
    res["backend"] = "graphiti-core 0.32.1, FalkorDB falkordb/falkordb@sha256:56160275dcd4"; res["llm"] = "muse-spark-1.3"
    (HERE / "results_graphiti.json").write_text(json.dumps(res, indent=1)); print("DONE", json.dumps(res["summary"]), "usd", res["usd"])
