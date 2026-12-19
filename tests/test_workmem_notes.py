import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bench"))
import workmem_notes as W

R = [
    {"id": "A", "time": "2026-11-01", "text": "Weekly sync is on Monday mornings."},
    {"id": "B", "time": "2026-12-01", "text": "Weekly sync moved to Thursday afternoons, video only."},
    {"id": "C", "time": "2026-11-10", "text": "Lunch budget is ten dollars."},
    {"id": "D", "time": "2026-12-15", "text": "Release pushes are allowed autonomously; only external sends stay gated."},
]
NOTES = [
    {
        "id": "WM001",
        "topic": "Weekly sync schedule",
        "kind": "fact",
        "status": "amended",
        "scope": "team meetings",
        "latest_date": "2026-12-01",
        "current_requirement": "Weekly sync is on Thursday afternoons, video only.",
        "superseded_summary": "Replaced Monday mornings.",
        "supporting_sources": ["B"],
        "superseded_sources": ["A"],
        "keywords": ["sync", "weekly", "meeting", "schedule", "thursday"],
    },
    {
        "id": "WM002",
        "topic": "Autonomous release pushes",
        "kind": "procedure",
        "status": "active",
        "scope": "PR stacks",
        "latest_date": "2026-12-15",
        "current_requirement": "Agents may push and merge PRs autonomously; only external sends remain gated.",
        "superseded_summary": "",
        "supporting_sources": ["D"],
        "superseded_sources": [],
        "keywords": ["push", "merge", "release", "external", "sends"],
    },
]


class TestWorkMemNotes(unittest.TestCase):
    def test_direct_note_match_and_source_expansion(self):
        idx = W.NoteIndex(NOTES)
        sel = W.select_notes("are release pushes allowed autonomously", ["C"], NOTES, idx, tau_n=0.5)
        self.assertEqual([NOTES[i]["id"] for i, *_ in sel], ["WM002"])
        by = {r["id"]: r for r in R}
        extra = W.expand_sources(sel, NOTES, ["C"], by)
        self.assertEqual([r["id"] for r in extra], ["D"])

    def test_superseded_anchor_surfaces_reconciled_note_and_new_source(self):
        idx = W.NoteIndex(NOTES)
        sel = W.select_notes("when is the weekly sync", ["A"], NOTES, idx, tau_n=0.5, anchor_tau=0.2)
        self.assertEqual(NOTES[sel[0][0]]["id"], "WM001")
        self.assertTrue(sel[0][3])
        by = {r["id"]: r for r in R}
        extra = W.expand_sources(sel, NOTES, ["A"], by)
        self.assertEqual([r["id"] for r in extra], ["B"])

    def test_unrelated_query_returns_empty(self):
        idx = W.NoteIndex(NOTES)
        sel = W.select_notes("coffee machine brand", ["C"], NOTES, idx)
        self.assertEqual(sel, [])

    def test_verbalize_contains_sources_and_superseded(self):
        line = W.verbalize_note(NOTES[0])
        self.assertIn("[WORKMEM WM001 | fact | amended | latest 2026-12-01", line)
        self.assertIn("superseded: Replaced Monday mornings.", line)
        self.assertIn("[sources: B]", line)


if __name__ == "__main__":
    unittest.main()

