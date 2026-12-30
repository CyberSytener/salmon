import unittest
from copy import deepcopy
from .core import *


class Contract(unittest.TestCase):
    def setUp(self):
        self.m = read(Path(__file__).parent / "example.json")

    def test_reject(self):
        for field, value in [
            ("license", "unknown"),
            ("split", "FINAL_HOLDOUT"),
            ("script", "example"),
        ]:
            m = deepcopy(self.m)
            m["documents"][0][field] = value
            with self.assertRaises(ValueError):
                validate(m)

    def test_duplicate(self):
        self.m["documents"] *= 2
        with self.assertRaises(ValueError):
            validate(self.m)

    def test_box(self):
        self.m["documents"][0]["entities"][0]["bounding_box"] = [0.5, 0.2, 0.1, 0.3]
        with self.assertRaises(ValueError):
            validate(self.m)

    def test_geometry(self):
        self.assertEqual(overlap([0, 0, 1, 1], [0, 0, 0.5, 1]), 0.5)

    def test_seal(self):
        self.m["tier"] = "SEALED_HOLDOUT"
        self.m["documents"][0]["split"] = "FINAL_HOLDOUT"
        with self.assertRaises(ValueError):
            validate(self.m)

    def test_score(self):
        p = read(Path(__file__).parent / "prediction.json")
        self.assertEqual(evaluate(validate(self.m), p)["fn"], 0)
        p[0]["masks"] = []
        self.assertEqual(evaluate(self.m, p)["fn"], 1)
