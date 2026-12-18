import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bench"))
import transition_expansion as X

R = [{"id": "A", "time": "2026-01-01", "text": "Weekly sync is on Monday mornings."},
     {"id": "B", "time": "2026-02-01", "text": "Weekly sync moved to Tuesday afternoons."},
     {"id": "C", "time": "2026-03-01", "text": "Weekly sync is now Thursday, video only."},
     {"id": "D", "time": "2026-01-05", "text": "Lunch budget is ten dollars."}]
T = [{"id": "T1", "old_src": "A", "new_src": "B", "topic": "weekly sync day", "old_state": "Monday mornings",
      "new_state": "Tuesday afternoons", "type": "replace", "rationale": "", "t_valid": "2026-02-01"},
     {"id": "T2", "old_src": "B", "new_src": "C", "topic": "weekly sync day", "old_state": "Tuesday afternoons",
      "new_state": "Thursday, video only", "type": "replace", "rationale": "", "t_valid": "2026-03-01"}]


def idx():
    return X.Index([r["text"] for r in R] + [X.transition_text(t) for t in T])


class Test(unittest.TestCase):
    def test_anchor_on_old_record_reaches_chain(self):
        acc = X.expand("when is the weekly sync", ["A"], T, idx())
        self.assertEqual([T[i]["id"] for i, _ in acc], ["T1", "T2"])

    def test_no_adjacent_transition_no_expansion(self):
        self.assertEqual(X.expand("lunch budget", ["D"], T, idx()), [])

    def test_threshold_blocks_unrelated(self):
        self.assertEqual(X.expand("lunch budget", ["A"], T, idx(), tau_c=0.5), [])

    def test_verbalize_has_old_and_new(self):
        by = {r["id"]: r for r in R}
        line = X.verbalize(T[0], by)
        self.assertIn("was: Monday mornings -> now: Tuesday afternoons", line)
        self.assertIn("[old A 2026-01-01 -> new B 2026-02-01]", line)

    def test_cap_total(self):
        acc = X.expand("weekly sync", ["A", "B"], T, idx(), max_total=1)
        self.assertEqual(len(acc), 1)


if __name__ == "__main__":
    unittest.main()
