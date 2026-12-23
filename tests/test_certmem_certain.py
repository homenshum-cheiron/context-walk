import unittest
from bench.certmem_certain import (
    build_certmem_packet,
    dominates,
    format_resolution,
    resolve_key,
    select_certmem_keys,
)


class TestCertMemCertain(unittest.TestCase):
    def test_dominates_temporal_and_authority(self):
        old = {"source_id": "F001", "valid_time": "2026-12-10", "authority": "owner_direct", "status": "active"}
        new = {"source_id": "F002", "valid_time": "2026-12-18", "authority": "owner_direct", "status": "active"}
        self.assertTrue(dominates(new, old))
        self.assertFalse(dominates(old, new))

        lower_new = {"source_id": "F003", "valid_time": "2026-12-19", "authority": "inferred_note", "status": "active"}
        self.assertFalse(dominates(lower_new, old))
        self.assertFalse(dominates(old, lower_new))

        undated = {"source_id": "F004", "valid_time": None, "authority": "owner_direct", "status": "active"}
        self.assertFalse(dominates(undated, old))
        self.assertFalse(dominates(old, undated))

        explicit = {"source_id": "F005", "valid_time": None, "authority": "owner_direct", "status": "active", "supersedes": ["F001"]}
        self.assertTrue(dominates(explicit, old))

    def test_resolve_key_certain_and_not_determined(self):
        store = {
            "merge_gate": {
                "key": "merge_gate",
                "topic": "Merge gate policy",
                "aliases": ["merge", "gate"],
                "versions": [
                    {"vid": "v1", "source_id": "F100", "valid_time": "2026-12-16", "authority": "owner_direct", "status": "active", "value": "Merges are gated."},
                    {"vid": "v2", "source_id": "F101", "valid_time": "2026-12-18", "authority": "owner_direct", "status": "active", "value": "Merges are ungated for Module 1.", "supersedes": ["F100"]},
                ],
            },
            "ambiguous_rule": {
                "key": "ambiguous_rule",
                "topic": "Ambiguous schedule",
                "aliases": ["schedule"],
                "versions": [
                    {"vid": "v1", "source_id": "F200", "valid_time": "2026-12-17", "authority": "teammate_decision", "status": "active", "value": "Run at 9 AM."},
                    {"vid": "v2", "source_id": "F201", "valid_time": "2026-12-17", "authority": "teammate_decision", "status": "active", "value": "Run at 11 AM."},
                ],
            },
            "derived_rule": {
                "key": "derived_rule",
                "topic": "Derived deployment step",
                "aliases": ["deploy"],
                "versions": [
                    {"vid": "v1", "source_id": "F300", "valid_time": "2026-12-17", "authority": "owner_direct", "status": "active", "value": "Wait for merge approval before deploy.", "depends_on": ["merge_gate"]},
                ],
            },
        }
        r1 = resolve_key("merge_gate", store)
        self.assertEqual(r1["verdict"], "CERTAIN")
        self.assertEqual(r1["winner"]["source_id"], "F101")

        r2 = resolve_key("ambiguous_rule", store)
        self.assertEqual(r2["verdict"], "NOT_DETERMINED")
        self.assertEqual(r2["reason"], "partial_order_conflict")

        r3 = resolve_key("derived_rule", store)
        self.assertEqual(r3["verdict"], "NOT_DETERMINED")
        self.assertEqual(r3["reason"], "dependency_changed")

    def test_build_certmem_packet_budget_and_expansion(self):
        store_keys = [
            {
                "key": "merge_gate",
                "topic": "Merge gate policy",
                "aliases": ["merge", "gate", "module"],
                "versions": [
                    {"vid": "v1", "source_id": "F100", "valid_time": "2026-12-16", "authority": "owner_direct", "status": "active", "value": "Merges are gated."},
                    {"vid": "v2", "source_id": "F101", "valid_time": "2026-12-18", "authority": "owner_direct", "status": "active", "value": "Merges are ungated for Module 1.", "supersedes": ["F100"]},
                ],
            }
        ]
        anchors = [{"id": "F100", "time": "2026-12-16", "text": "Merges are gated."}]
        flat_lines = ["[F100 | 2026-12-16] Merges are gated."]
        records_by_id = {
            "F100": anchors[0],
            "F101": {"id": "F101", "time": "2026-12-18", "text": "Merges are ungated for Module 1."},
        }
        res = build_certmem_packet(
            "What is the current merge gate for Module 1?",
            anchors,
            flat_lines,
            store_keys,
            records_by_id,
            max_chars_cap=4200,
        )
        self.assertTrue(res["changed"])
        self.assertIn("merge_gate", res["kept_keys"])
        self.assertIn("F101", res["kept_extra"])
        self.assertIn("[CERTAIN | merge_gate | F101 (2026-12-18)]", res["packet"])


if __name__ == "__main__":
    unittest.main()

