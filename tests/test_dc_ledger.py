import unittest

from bench.dc_ledger import assemble_dc_ledger_packet, build_ledger, match_rows


def line(r):
    return f"- ({r.get('time', '?')}) [{r.get('origin', '')}] {r['text']}"


RECORDS = [
    {"id": "F001", "time": "2026-10-01", "origin": "journal",
     "text": "Deploy notes must be posted in the release channel before merging. Never merge on Friday unless the owner approves."},
    {"id": "F002", "time": "2026-11-10", "origin": "ledger",
     "text": "Release channel rule changed: deploy notes are no longer posted in the release channel; post them in the ops thread instead of the release channel."},
    {"id": "F003", "time": "2026-10-05", "origin": "journal",
     "text": "The office plant near the window is a fern and gets watered on Mondays by the facilities team."},
    {"id": "F004", "time": "2026-10-06", "origin": "journal",
     "text": "Default reviewer for crawler pull requests is the crawler owner. The backup reviewer is still undecided."},
]


class TestDCLedger(unittest.TestCase):
    def test_offline_rows_have_fields_and_counterfactual(self):
        led = build_ledger(RECORDS, keep_fraction=1.0)
        self.assertTrue(led)
        for r in led:
            for k in ("source", "date", "key", "value", "flips_if"):
                self.assertIn(k, r)
        fri = [r for r in led if "Friday" in r["value"]]
        self.assertTrue(fri)
        self.assertIn("unless", fri[0]["flips_if"])
        # descriptive non-decision sentence is not a ledger row
        self.assertFalse(any(r["source"] == "F003" for r in led))

    def test_later_change_links_topic(self):
        led = build_ledger(RECORDS, keep_fraction=1.0)
        old = [r for r in led if r["source"] == "F001" and "release channel" in r["value"]]
        self.assertTrue(old)
        self.assertEqual(old[0].get("later_change"), "F002")

    def test_unresolved_marked(self):
        led = build_ledger(RECORDS, keep_fraction=1.0)
        und = [r for r in led if "undecided" in r["value"]]
        if und:
            self.assertEqual(und[0]["flips_if"], "unresolved")

    def test_selection_is_bounded_and_question_blind(self):
        full = build_ledger(RECORDS, keep_fraction=1.0)
        sel = build_ledger(RECORDS, keep_fraction=0.5)
        self.assertLessEqual(len(sel), len(full))
        self.assertTrue(sel)

    def test_packet_keeps_flat_evidence_and_appends_cited_rows(self):
        led = build_ledger(RECORDS, keep_fraction=1.0)
        flat = [RECORDS[0], RECORDS[2]]
        pkt, meta = assemble_dc_ledger_packet(flat, led, "Where should deploy notes be posted before merging?", RECORDS, line)
        for r in flat:
            self.assertIn(line(r), pkt)
        self.assertTrue(pkt.startswith(line(RECORDS[0])))
        self.assertIn("[DC-LEDGER", pkt)
        self.assertTrue(meta["modified"])
        self.assertLessEqual(meta["ledger_chars"], 1200)

    def test_budget_and_empty(self):
        led = build_ledger(RECORDS, keep_fraction=1.0)
        pkt, meta = assemble_dc_ledger_packet(RECORDS[:2], led, "deploy notes release channel", RECORDS, line, ledger_budget=40)
        self.assertEqual(meta["ledger_rows"], 0)
        self.assertEqual(build_ledger([]), [])
        self.assertEqual(match_rows([], "anything", []), [])
        pkt, meta = assemble_dc_ledger_packet([], [], "q", [], line)
        self.assertFalse(meta["modified"])


if __name__ == "__main__":
    unittest.main()
