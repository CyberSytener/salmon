import unittest
from arbitration import *


class EvidenceTests(unittest.TestCase):
    def test_mandatory(self):
        x = Evidence(
            "id",
            "rules",
            "v",
            "s",
            "parse",
            "p",
            "r",
            "name",
            None,
            False,
            None,
            None,
            False,
            None,
            None,
            True,
            (),
            None,
        )
        for mode in ["A2", "A3", "learned"]:
            self.assertEqual(decide([x], mode), "MASK")

    def test_exposes_context_risk(self):
        # Negative control: optional personal value following a public label.
        self.assertTrue(metadata("Manual: Example Person"))

    def test_fold_disjoint(self):
        rows, e = corpus()
        for r in rows:
            p = r["p"]
            self.assertLessEqual(p["B"].keys(), p["C"].keys())
            self.assertTrue(p["Rules"].items() <= p["C"].items())
