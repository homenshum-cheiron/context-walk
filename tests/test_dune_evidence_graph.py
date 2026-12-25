import unittest
from bench.dune_evidence_graph import (
    assemble_dune_packet,
    build_evidence_graph,
    find_updating_sources,
    propagate_updates,
)


class TestDuneEvidenceGraph(unittest.TestCase):
    def test_direct_supersession_and_derived_propagation(self):
        # Running example inspired by DUNE Fig. 1:
        # E1 (source) -> E3 (derived plan depending on E1); U supersedes E1.
        records = [
            {"id": "F001", "time": "2026-10-01", "origin": "journal",
             "text": "Deployment schedule sets weekly release window to Thursday afternoon at 16:00."},
            {"id": "F002", "time": "2026-10-02", "origin": "journal",
             "text": "Therefore based on F001 the pre-launch QA freeze checklist must begin at 15:15."},
            {"id": "F003", "time": "2026-11-10", "origin": "ledger",
             "text": "Updated to replace F001 deployment schedule weekly release window; now moved to 15:30 instead of 16:00."},
            {"id": "F004", "time": "2026-10-05", "origin": "journal",
             "text": "Unrelated coffee preference: dark roast pour-over in the morning."},
        ]
        g = build_evidence_graph(records)
        self.assertIn((2, 0), g["edges"]["supersedes"])
        self.assertIn((1, 0), g["edges"]["depends_on"])

        v, c = propagate_updates(g)
        # Updater F003 stays valid and current
        self.assertGreater(v[2], 0.85)
        self.assertGreater(c[2], 0.90)
        # Superseded source F001 loses currentness
        self.assertLess(c[0], 0.30)
        # Derived memory F002 transitively loses currentness because it depends on F001
        self.assertLess(c[1], 0.45)
        # Unrelated F004 stays current
        self.assertGreater(c[3], 0.95)

        status_f1, ups_f1 = find_updating_sources(0, g, v, c)
        self.assertEqual(status_f1, "SUPERSEDED")
        self.assertIn(2, ups_f1)

        status_f2, ups_f2 = find_updating_sources(1, g, v, c)
        self.assertEqual(status_f2, "DERIVED-STALE")
        self.assertIn(2, ups_f2)

        # Packet assembly when flat only retrieved stale derived F002 and F004
        pkt, meta = assemble_dune_packet([records[1], records[3]], records, g, v, c, char_cap=4200)
        self.assertIn("F003", meta["expanded_ids"])
        self.assertIn("F002", meta["stale_annotated_ids"])
        self.assertIn("[DUNE:UPDATE-SOURCE", pkt)
        self.assertIn("[DUNE:DERIVED-STALE", pkt)
        self.assertLess(pkt.index("F003"), pkt.index("F002"))

    def test_contradiction_reduces_validity(self):
        records = [
            {"id": "F010", "time": "2026-10-01", "origin": "journal",
             "text": "Automatic retry policy enables aggressive backoff for background sync workers."},
            {"id": "F011", "time": "2026-10-01", "origin": "journal",
             "text": "Automatic retry policy never enables aggressive backoff for background sync workers."},
        ]
        g = build_evidence_graph(records)
        self.assertEqual(len(g["edges"]["contradicts"]), 1)
        v, c = propagate_updates(g)
        self.assertLess(v[0] + v[1], 1.25)

    def test_empty_and_char_cap(self):
        g = build_evidence_graph([])
        v, c = propagate_updates(g)
        self.assertEqual((v, c), ([], []))


if __name__ == "__main__":
    unittest.main()
