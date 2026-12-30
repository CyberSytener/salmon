import unittest
from portfolio import Replay, ROUTES
from oracle import best, measure
from features import page, document
from sequential_router import route


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.engine = Replay.__new__(Replay)
        self.s = "Client: abc"
        self.fields = [(1, self.s, "abc", False)]
        self.rules = [(2, "mandatory", "secret")]
        self.x = document([page([self.s])])
        self.engine.cache = {
            k: {self.s: [1.0, 0, 0, 0, 0, 0, 0]} for k in ("0.6B", "1.7B", "select1.7B")
        }

    def apply(self, mode="E"):
        r, _ = route(
            self.engine, self.fields, self.rules, self.x, mode, lambda x: "union"
        )
        self.assertEqual(r.masks[2, "mandatory"], "secret")
        return r

    def test_missing(self):
        self.engine.cache["0.6B"].clear()
        self.engine.cache["1.7B"][self.s] = [0, 1, 0, 0, 0, 0, 0]
        for mode in "DEFG":
            r = self.apply(mode)
            self.assertIn("error", r.reasons)
            self.assertIn((1, "abc"), r.masks)

    def test_unknown(self):
        self.x = document([page(["X: 000"])])
        self.assertIn("unknown", self.apply().reasons)

    def test_conflict(self):
        self.engine.cache["1.7B"][self.s] = [0, 1, 0, 0, 0, 0, 0]
        self.assertIn("conflict", self.apply("F").reasons)

    def test_low(self):
        self.engine.cache["0.6B"][self.s] = [0.5, 0.5, 0, 0, 0, 0, 0]
        self.assertIn("uncertain", self.apply().reasons)

    def test_empty(self):
        self.assertIn(
            "empty", route(self.engine, self.fields, [], self.x, "E")[0].reasons
        )

    def test_contract(self):
        for k in ROUTES:
            r = self.engine.run([(2, "x", "mandatory", True)], self.rules, k)
            self.assertEqual(r.masks, {(2, "mandatory"): "secret"})
            self.assertFalse(r.stages)

    def test_bad_cache(self):
        self.engine.cache["0.6B"][self.s] = [float("nan")] * 7
        self.assertIn("error", self.apply().reasons)

    def test_oracle(self):
        rows = {k: measure([], self.engine.run(self.fields, [], k)) for k in ROUTES}
        self.assertEqual(best(rows), "rules")
        rows["rules"]["miss"] = 1
        self.assertNotEqual(best(rows), "rules")

    def test_no_literal(self):
        self.assertTrue(all(type(v) in (int, float) for v in self.x.values()))
        self.assertTrue(document([page([]), page([], layer=False)])["mixed"])
