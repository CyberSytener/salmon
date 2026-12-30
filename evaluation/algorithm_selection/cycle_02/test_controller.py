import unittest
from controller import *


class Steps(unittest.TestCase):
    def test_cache(self):
        state = Controller()
        self.assertEqual(state.step("a", 1, 1, lambda: 2), 2)
        self.assertEqual(state.step("a", 1, 1, lambda: 3), 2)
        self.assertEqual(state.count[1], 1)
        for k in ("b", "c"):
            state.step(k, 1, 1, lambda: 4)
        self.assertIsNone(state.step("d", 1, 1, lambda: 5))
        self.assertTrue(state.review)

    def test_budget(self):
        c = Controller(99)
        self.assertIsNone(c.step("roi", 1, 100, lambda: 1))
        self.assertTrue(c.review)

    def test_failure(self):
        c = Controller()
        c.step("roi", 1, 10, lambda: 1 / 0)
        self.assertTrue(c.fail and c.review)

    def test_no_cross_document_cache(self):
        self.assertIsNot(Controller().cache, Controller().cache)
