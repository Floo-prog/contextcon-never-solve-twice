import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from memory_agent import Agent, LocalDatapack, demo, relevance

class TestSharedMemory(unittest.TestCase):
    def setUp(self):
        self.dp = LocalDatapack()
        self.a, self.b = Agent("coder", self.dp), Agent("support", self.dp)

    def test_private_memory_not_shared_until_promoted(self):
        self.a.learn("secret staging token rotation runbook", promote=False)
        self.assertIsNone(self.b.ask("staging token rotation runbook")["answer"])

    def test_promoted_memory_reused_by_other_agent(self):
        self.a.learn("login loop fix rotate session cookie on password reset")
        r = self.b.ask("login loop after password reset fix")
        self.assertTrue(r["reused"]); self.assertEqual(r["learned_by"], "coder")

    def test_gap_detected_for_unknown(self):
        self.assertIn("gap", self.b.ask("refund duplicate charge policy"))

    def test_decision_trace_audit(self):
        m = self.a.learn("decision use postgres for billing ledger")
        self.b.ask("billing ledger postgres decision")
        actions = [t["action"] for t in self.dp.why(m.id)]
        self.assertIn("add_memory", actions)
        self.assertIn("promote_to_collective", actions)
        self.assertIn("search", actions)

    def test_relevance_ranking(self):
        self.assertGreater(relevance("session cookie", "rotate session cookie"),
                           relevance("session cookie", "refund policy"))

    def test_demo_end_to_end(self):
        d = demo()
        self.assertTrue(d["support_reuse"]["reused"])
        self.assertIn("gap", d["gap_detected"])
        self.assertGreater(d["context_saved_pct"], 0)

if __name__ == "__main__":
    unittest.main()

class TestMekoLiveDatapack(unittest.TestCase):
    def test_conversation_flow_via_helper_subprocess(self):
        import json as _json
        from memory_agent import MekoLiveDatapack
        calls = []
        def fake_runner(cmd, **kw):
            calls.append(cmd)
            name = cmd[3]
            payload = {"conversation_create": {"id": "conv-1"},
                       "memory_add": {"results": [{"id": "mem-1"}]},
                       "memory_promote": {"inserted_ids": ["mem-1"]},
                       "memory_search": {"results": [{"id": "mem-1", "score": 0.9,
                           "agent_id": "coder", "memory": "rotate session"}]}}[name]
            class R: returncode = 0; stderr = ""
            R.stdout = _json.dumps({"content": [{"text": _json.dumps(payload)}]})
            return R()
        dp = MekoLiveDatapack(datapack_id="dp-1", helper="/tmp/meko_mcp.py", runner=fake_runner)
        m = dp.add("coder", "rotate session on reset")
        dp.promote(m.id, "coder")
        hits = dp.search("support", "login loop fix")
        self.assertEqual(hits[0]["agent"], "coder")
        self.assertEqual([c[3] for c in calls],
                         ["conversation_create", "memory_add", "memory_promote", "memory_search"])
        # conversation_id threaded into every later call; no key anywhere
        for c in calls[1:]:
            self.assertIn("conv-1", c[4])
        self.assertNotIn("mko_tkn", " ".join(" ".join(c) for c in calls))
