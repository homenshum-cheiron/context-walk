import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bench"))
import supersession_links as S

R = [{"id": "A", "time": "2026-01-01", "text": "old"}, {"id": "B", "time": "2026-02-01", "text": "new"},
     {"id": "C", "time": "2026-03-01", "text": "newest"}, {"id": "D", "time": "2026-01-05", "text": "x"},
     {"id": "E", "time": "2026-01-06", "text": "y"}]


class T(unittest.TestCase):
    def test_pull_in_replacement(self):
        out = S.resolve([R[0]], R, [{"from": "B", "to": "A", "type": "SUPERSEDES"}])
        self.assertEqual([r["id"] for r, _ in out], ["B", "A"])
        self.assertTrue(out[1][1].startswith("[SUPERSEDED by B"))

    def test_chain_goes_to_newest(self):
        links = [{"from": "B", "to": "A", "type": "SUPERSEDES"}, {"from": "C", "to": "B", "type": "SUPERSEDES"}]
        out = S.resolve([R[0]], R, links)
        self.assertEqual(out[0][0]["id"], "C")

    def test_conflict_tags_both(self):
        out = S.resolve([R[3]], R, [{"from": "D", "to": "E", "type": "CONFLICTS_WITH"}])
        self.assertEqual([r["id"] for r, _ in out], ["D", "E"])
        self.assertTrue(all(t.startswith("[CONFLICTS_WITH") for _, t in out))

    def test_unlinked_unchanged_and_no_dupes(self):
        out = S.resolve([R[1], R[0]], R, [{"from": "B", "to": "A", "type": "SUPERSEDES"}])
        self.assertEqual([r["id"] for r, _ in out], ["B", "A"])
        out = S.resolve([R[3]], R, [])
        self.assertEqual(out, [(R[3], "")])


if __name__ == "__main__":
    unittest.main()
