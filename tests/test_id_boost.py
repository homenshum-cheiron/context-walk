import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bench"))
import id_boost as B  # noqa: E402


def recs():
    rows = [{"id": f"n{i}", "text": f"lane review note about lane routing and run status number {i}"} for i in range(12)]
    rows.append({"id": "ledger", "text": "2026-11-14 | stack-9001-20261114-1046 | cli-a | model-x | high | 270s | pass"})
    return rows


class IdBoostTest(unittest.TestCase):
    def test_id_tokens_skip_dates_and_years(self):
        self.assertEqual(B.id_tokens("What ran on 2026-11-14 in 2026?"), [])
        self.assertEqual(B.id_tokens("Which model did lane stack-9001-20261114-1046 use?"), ["stack-9001-20261114-1046"])
        self.assertEqual(B.id_tokens("what does F051 say"), ["f051"])

    def test_exact_id_record_goes_first(self):
        top, ids = B.boosted_top_k(recs(), "lane run status for stack-9001-20261114-1046", k=10)
        self.assertEqual(top[0]["id"], "ledger")
        self.assertEqual(len(top), 10)

    def test_without_id_matches_plain_bm25(self):
        q = "lane routing review status"
        top, ids = B.boosted_top_k(recs(), q, k=10)
        self.assertEqual(ids, [])
        self.assertEqual([r["id"] for r in top], [r["id"] for s, r in B.bm25(recs(), q) if s > 0][:10])

    def test_cap_limits_boosted_slots(self):
        rows = [{"id": f"m{i}", "text": f"abc-123 row {i}"} for i in range(5)] + recs()
        top, _ = B.boosted_top_k(rows, "abc-123 lane", k=10, cap=3)
        self.assertEqual(sum(1 for r in top[:3] if r["id"].startswith("m")), 3)


if __name__ == "__main__":
    unittest.main()
