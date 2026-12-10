"""Run: python3 -m unittest discover -s tests -v   (from the repo root)"""
import json, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "public" / "py"))
import memory_demo as md                       # noqa: E402
from agent_receipts import Signer, verify      # noqa: E402


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = md.run_all()
        cls.ok, cls.bad = cls.res["cases"]

    def test_labelled_as_demo(self):
        self.assertTrue(self.res["demo"] and self.res["synthetic_data"])
        self.assertFalse(self.res["customer_deployment"])

    def test_pass_case(self):
        k = self.ok["check"]
        self.assertTrue(k["pass"] and k["corrected_fact_survived"] and k["unrelated_preference_kept"])
        self.assertEqual(k["recalled"]["appointment"], md.NEW)

    def test_fail_case_still_recalls_tuesday_and_keeps_unrelated(self):
        k = self.bad["check"]
        self.assertFalse(k["pass"] or k["corrected_fact_survived"])
        self.assertTrue(k["still_recalls_old_value"])
        self.assertEqual(k["recalled"]["appointment"], md.OLD)
        self.assertTrue(k["unrelated_preference_kept"])

    def test_receipt_is_valid_even_when_the_correction_was_lost(self):
        # The point of the demo: a valid receipt does not mean the correction survived.
        for case in (self.ok, self.bad):
            for s in ("session1", "session2"):
                v = case["receipts"][s]["verify"]
                self.assertTrue(v["ok"], (case["label"], s, v))
        recs = [r for r in self.bad["receipts"]["session1"]["records"] if r["type"] == "call"]
        self.assertEqual(recs[-1]["args"]["value"], md.NEW)          # the agent did ask to store Thursday
        self.assertEqual(recs[-1]["result"], {"stored": True})       # and the store said it did

    def test_tampering_with_a_receipt_is_caught(self):
        signer = Signer.from_seed(md.DEMO_SEED)
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            md.run_case("x", "upsert", work)
            f = work / "upsert.session1.jsonl"
            f.write_text(f.read_text().replace(md.NEW, "Friday 9:00 am"))
            rep = verify(f, trusted={md.ACTOR: signer.public_hex})
            self.assertFalse(rep.ok)

    def test_committed_results_match_the_code(self):
        data = json.loads((ROOT / "public" / "data" / "demo-results.json").read_text())
        got = [(c["store_mode"], c["check"]["pass"], c["check"]["recalled"]) for c in data["cases"]]
        want = [(c["store_mode"], c["check"]["pass"], c["check"]["recalled"]) for c in self.res["cases"]]
        self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
