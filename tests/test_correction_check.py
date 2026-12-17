"""Run: python3 -m unittest discover -s tests -v   (from the repo root)"""
import io, json, os, sys, tarfile, tempfile, threading, types, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "public" / "py"))
sys.path.insert(0, str(ROOT / "examples" / "correction-check"))
import correction_check as cc                  # noqa: E402

# passed / failed for the example cases with every condition on
EXPECTED = {"none": (4, 0), "dropped_correction": (1, 3), "stale_rank": (1, 3), "append_only": (1, 3),
            "whole_document": (1, 3), "forget_ignored": (3, 1), "truncated": (1, 3), "merged_users": (0, 4)}


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = cc.run(cc.EXAMPLE_CASES, {s: cc.SimStore(s) for s in cc.STORES})

    def test_every_store_is_covered(self):
        self.assertEqual(set(EXPECTED), set(cc.STORES))

    def test_pass_fail_counts(self):
        got = {k: (v["passed"], v["failed"]) for k, v in self.rep["summary"].items()}
        self.assertEqual(got, EXPECTED)

    def test_receipts_are_valid_even_where_the_check_fails(self):
        for name, s in self.rep["summary"].items():
            self.assertTrue(s["receipts_valid"], name)

    def test_working_store_passes_without_conditions_too(self):
        rep = cc.run(cc.EXAMPLE_CASES, {"none": cc.SimStore("none")}, conditions=())
        self.assertEqual(rep["summary"]["none"]["failed"], 0)

    def test_merged_users_needs_the_second_user_to_show(self):
        rep = cc.run(cc.EXAMPLE_CASES, {"m": cc.SimStore("merged_users")}, conditions=("retry",))
        self.assertEqual(rep["summary"]["m"]["failed"], 0)

    def test_tampered_receipt_is_invalid(self):
        name = self.rep["results"]["dropped_correction"][0]["receipts"][0]
        text = cc.receipt_text(self.rep, "dropped_correction", name)
        good = cc.verify_text(text, self.rep["public_key"])
        self.assertTrue(good["ok"], good)
        bad = cc.verify_text(text.replace("Thursday", "Friday"), self.rep["public_key"])
        self.assertFalse(bad["ok"])
        self.assertIn("bad_signature", bad["codes"])
        other = cc.verify_text(text, "00" * 32)
        self.assertIn("untrusted_key", other["codes"])
        self.assertFalse(cc.verify_text("not json", None)["ok"])

    def test_bundle_holds_report_key_and_receipts(self):
        with tarfile.open(fileobj=io.BytesIO(cc.bundle(self.rep)), mode="r:gz") as t:
            names = t.getnames()
        self.assertTrue(any(n.endswith("/report.json") for n in names))
        self.assertTrue(any(n.endswith("/public_key.txt") for n in names))
        self.assertGreater(sum(n.endswith(".receipt.jsonl") for n in names), 8 * 4)

    def test_cli_exit_codes(self):
        self.assertEqual(cc.main(["--store", "none"]), 0)
        self.assertEqual(cc.main(["--store", "dropped_correction"]), 1)


class CaseValidationTests(unittest.TestCase):
    def bad(self, case):
        with self.assertRaises(ValueError):
            cc.load_cases({"cases": [case]})

    def test_rejects_incomplete_cases(self):
        base = {"id": "a", "said": "x", "correction": "y", "ask": "q", "expect": "y"}
        cc.load_cases({"cases": [base]})
        self.bad({k: v for k, v in base.items() if k != "expect"})
        self.bad(dict(base, id="_hidden"))
        self.bad(dict(base, forget=True))
        self.bad({"id": "a", "said": "x", "ask": "q", "forget": True})
        self.bad(dict(base, keep=[{"id": "a", "said": "s", "ask": "q", "expect": "e"}]))
        with self.assertRaises(ValueError):
            cc.load_cases({"cases": []})

    def test_judge(self):
        c = {"id": "a", "said": "Tue", "correction": "Thu", "ask": "q", "expect": "Thu", "not": "Tue",
             "keep": [{"id": "k", "said": "aisle", "ask": "q", "expect": "aisle"}]}
        self.assertTrue(cc.judge(c, ["Thu"], {"k": ["aisle"]})["pass"])
        self.assertEqual(cc.judge(c, ["Tue", "Thu"], {"k": ["aisle"]})["problems"], ["old value still returned"])
        self.assertIn("lost unrelated fact 'k'", cc.judge(c, ["Thu"], {"k": []})["problems"])


class HttpAdapterTests(unittest.TestCase):
    def test_http_path_matches_in_process(self):
        import kv_server, http_adapter
        for store in ("none", "whole_document", "merged_users"):
            srv = kv_server.make_server(store, port=0)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                url = f"http://127.0.0.1:{srv.server_address[1]}"
                rep = cc.run(cc.EXAMPLE_CASES, {"http": http_adapter.Backend(url=url, token="")})
                self.assertEqual((rep["summary"]["http"]["passed"], rep["summary"]["http"]["failed"]), EXPECTED[store], store)
            finally:
                srv.shutdown()
                srv.server_close()


class Mem0AdapterTests(unittest.TestCase):
    """Plumbing only, against a stand-in for mem0.Memory that keeps every message (no LLM). Not a test of Mem0."""

    def test_adapter_against_stand_in(self):
        store = []

        class Memory:
            def add(self, messages, user_id):
                for m in messages:
                    store.append({"id": str(len(store)), "memory": m["content"], "user_id": user_id})
                return {"results": [{"event": "ADD"}]}

            def search(self, query, user_id, limit=5):
                words = set(query.lower().strip("?").split())
                hits = [m for m in store if m["user_id"] == user_id and words & set(m["memory"].lower().split())]
                return {"results": hits[:limit]}

            def delete(self, memory_id):
                store[:] = [m for m in store if m["id"] != memory_id]

        fake = types.ModuleType("mem0")
        fake.Memory = Memory
        sys.modules["mem0"] = fake
        try:
            import mem0_adapter
            rep = cc.run(cc.EXAMPLE_CASES, {"mem0": mem0_adapter.Backend()}, conditions=())
            rows = {r["id"]: r for r in rep["results"]["mem0"]}
            self.assertTrue(rep["summary"]["mem0"]["receipts_valid"])
            self.assertEqual(rows["appointment"]["problems"], ["old value still returned"])
            self.assertTrue(rows["standing-meeting"]["pass"])
        finally:
            del sys.modules["mem0"]


if __name__ == "__main__":
    unittest.main()
