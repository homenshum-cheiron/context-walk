import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import dgma_second_opinion as dgma


class TestDgmaSecondOpinion(unittest.TestCase):
    def test_stratify_tiers(self):
        self.assertEqual(
            dgma.stratify("Use Python 3.11 for tests.", "Tests require Python 3.11."),
            "agree",
        )
        self.assertEqual(
            dgma.stratify("Not in memory.", "Use Python 3.11 for tests."),
            "rescue_t",
        )
        self.assertEqual(
            dgma.stratify("Use Python 3.11 for tests.", "Cannot determine from provided memory."),
            "keep_f",
        )
        self.assertEqual(
            dgma.stratify("Use Python 3.11 for tests.", "Use Node 20 for builds."),
            "disagree",
        )
        self.assertEqual(
            dgma.stratify("Not in memory.", "No relevant memory found."),
            "both_fail",
        )

    def test_agree_locks_incumbent_without_extra_calls(self):
        called = []
        res = dgma.select_dgma_answer(
            "Which Python version is required?",
            "Python 3.11 is required.",
            "- (2026-12-01) [tests] Python 3.11 is required.",
            "Required version is Python 3.11.",
            "- (2026-12-01) [tests] Python 3.11 is required.",
            arbiter_fn=lambda *a: called.append("arb") or "B",
            escalate_fn=lambda *a: called.append("esc") or ("x", "y"),
        )
        self.assertEqual(res["tier"], "agree")
        self.assertEqual(res["action"], "lock_f")
        self.assertEqual(res["extra_calls"], 0)
        self.assertEqual(called, [])

    def test_rescue_t_gated_by_grounding(self):
        # High grounding -> rescue
        ok = dgma.select_dgma_answer(
            "Which runner is default?",
            "Not in memory.",
            "unrelated",
            "Default runner is blaxel sandbox.",
            "- (2026-12-02) [ops] Default runner is blaxel sandbox.",
        )
        self.assertEqual(ok["action"], "rescue_t")
        self.assertEqual(ok["source_view"], "second_opinion")

        # Ungrounded challenger -> keep abstention
        bad = dgma.select_dgma_answer(
            "Which runner is default?",
            "Not in memory.",
            "unrelated",
            "Quantum hyperdrive cluster.",
            "- (2026-12-02) [ops] Default runner is blaxel sandbox.",
        )
        self.assertEqual(bad["action"], "keep_abstain_low_g_t")
        self.assertEqual(bad["source_view"], "flat")

    def test_disagree_arbitration_requires_challenger_grounding(self):
        # Arbiter picks B and g_t >= 0.6 -> switches to B
        res = dgma.select_dgma_answer(
            "Where do durable files live?",
            "Put files in /tmp/build.",
            "- (2026-10-01) [box] Put files in /tmp/build.",
            "Keep durable files in /workspace/notes.",
            "- (2026-12-01) [box] Keep durable files in /workspace/notes.",
            arbiter_fn=lambda *a: "B",
        )
        self.assertEqual(res["action"], "arbitrate_t")
        self.assertEqual(res["extra_calls"], 1)

        # Arbiter picks B but g_t < 0.6 -> stays with A
        res2 = dgma.select_dgma_answer(
            "Where do durable files live?",
            "Put files in /tmp/build.",
            "- (2026-10-01) [box] Put files in /tmp/build.",
            "Unverified hallucinated folder alpha beta gamma.",
            "- (2026-12-01) [box] Keep durable files in /workspace/notes.",
            arbiter_fn=lambda *a: "B",
        )
        self.assertEqual(res2["action"], "arbitrate_f")

    def test_both_fail_escalates(self):
        res = dgma.select_dgma_answer(
            "When did Phoenix launch?",
            "Not in memory.",
            "empty",
            "Cannot determine from provided memory.",
            "empty",
            escalate_fn=lambda q, m: ("Phoenix launched on 2026-12-10.", "- (2026-12-10) [ops] Phoenix launched on 2026-12-10."),
        )
        self.assertEqual(res["action"], "escalate_both_fail_s")
        self.assertEqual(res["source_view"], "escalation")
        self.assertEqual(res["extra_calls"], 1)

    def test_preconditions_and_second_opinion_view(self):
        ok, missing = dgma.check_preconditions("When did Mercury switch modes?", "No matching record.")
        self.assertFalse(ok)
        self.assertIn("date", missing)
        self.assertIn("entity:Mercury", missing)

        corpus = [
            {"id": "F1", "time": "2026-11-01", "origin": "Mercury ops", "text": "Use mode alpha."},
            {"id": "F2", "time": "2026-12-10", "origin": "Mercury ops", "text": "Switched to mode beta."},
            {"id": "F3", "time": "2026-10-01", "origin": "Other", "text": "Unrelated lunch note."},
        ]
        view = dgma.build_second_opinion_view("What mode does Mercury use now?", corpus, flat_ids=["F1"])
        self.assertIn("F2", view["kept_ids"])
        self.assertTrue(view["changed"])


if __name__ == "__main__":
    unittest.main()
