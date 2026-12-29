import unittest
from archive_router import fit, route, masks


def field(s, x=0.1, y=0.2):
    return s, (x, y, x + 0.08, y + 0.01)


invoice = [
    field("Example", 0.06, 0.04),
    field("Invoice", 0.87, 0.05),
    field("Bill To:", 0.10, 0.16),
]
registry = [
    field(s + ": test") for s in ("Navn", "Forretningsadresse", "Antall ansatte")
]
profile = fit([(invoice, [[[514, 243, 536, 252]]])] * 5)


class RouterTest(unittest.TestCase):
    def test_ocr_and_shift(self):
        fields = [invoice[0], field("nvoice", 0.876, 0.05), invoice[2]]
        mode, boxes = route(fields, profile, 612, 792)
        self.assertEqual(mode, "invoice")
        self.assertLessEqual(boxes[0][0], 503 / 612)
        self.assertEqual(route(fields, profile, 595, 842)[0], "default")
        self.assertEqual(route(fields[:2], profile, 612, 792)[0], "default")

    def test_conflict_and_partial_labels(self):
        for fields in ([], registry[:2], registry + invoice):
            self.assertEqual(route(fields, profile, 612, 792), ("default", []))

    def test_preserve_rules_and_unrelated_lines(self):
        other = field("unknown")
        mandatory = [0.3, 0.4, 0.5, 0.6]
        prediction = {
            "registry": {s: 0 for s, b in registry},
            "default": {"unknown": 1},
        }
        mode, boxes = masks(
            registry + [other], [mandatory], profile, 612, 792, prediction
        )
        self.assertEqual(mode, "registry")
        self.assertEqual(boxes, [mandatory, other[1]])


if __name__ == "__main__":
    unittest.main()
