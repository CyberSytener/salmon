import unittest
from error_overlap import metrics, oid


class Metrics(unittest.TestCase):
    def test_repeat_wrong_and_swap(self):
        a = (1, "a")
        b = (2, "a")
        c = (3, "b")
        r = dict(
            gold={a: "name", b: "name"},
            p={"B": {a: "name"}, "X": {b: "contact", c: "name"}},
            review={"X": True},
        )
        m = metrics([r], "X")
        self.assertEqual(
            [
                m[k]
                for k in ("fn", "fp", "wrong", "new_miss_count", "recovered_miss_count")
            ],
            [1] * 5,
        )
        self.assertEqual(m["detection_f1"], 0.5)
        self.assertEqual(m["classification_f1"], 0)
        self.assertEqual(m["zero_documents"], 0)
        self.assertNotEqual(oid(1, 2), oid(2, 1))


if __name__ == "__main__":
    unittest.main()
