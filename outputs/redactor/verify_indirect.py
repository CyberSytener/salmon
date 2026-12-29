"""Synthetic checks cover languages, page boundaries, controls and detector priority."""

import unittest
from unittest.mock import patch
import server
from phrase_index import compile_dictionaries


def rows(*texts):
    result = {}
    for i, s in enumerate(texts):
        y = 0.1 + i * 0.03
        result[i] = (
            s,
            [
                (a, a + 1, (0.1 + a * 0.007, y, 0.1 + (a + 1) * 0.007, y + 0.02))
                for a in range(len(s))
            ],
        )
    return result


class IndirectTest(unittest.TestCase):
    def check(self, lines, **opts):
        return server.scan_page(
            0, lines, False, {"other"}, review_indirect=True, **opts
        )[0]

    def test_languages(self):
        for parts in [
            ("Role: Director", "Age: 46", "Department: Logistics"),
            ("Stilling: Leder", "Alder: 46 år", "Arbeidsgiver: Test AS"),
            ("Возраст: 46 лет", "Должность: Редактор", "Город: Казань"),
            ("Посада: Директор", "Вік: 46 років", "Громада: Київ"),
        ]:
            for lines in [rows(*parts), rows(" | ".join(parts))]:
                hits = self.check(lines)
                self.assertEqual(len(hits), 1)
                self.assertTrue(hits[0]["reviewOnly"])
                self.assertTrue(hits[0]["text"].startswith("46"))
                self.assertNotIn("46", hits[0]["source"])

    def test_separation(self):
        a, b, c = "Rolle: Leder", "Kommune: Oslo", "Fødselsår: 1988"
        for parts in [
            (a, b),
            (a, c),
            (b, c),
            (a, "---", b, c),
            (a, b, "Age: 600"),
            (a, b, "Age: N/A"),
            (a, "City: unknown", c),
            ("role: unknown", b, c),
            (a, b, "Birth year: 9999"),
            (a, b, "date: 1988"),
            ("age: 25; age: 26; city: Oslo; role: Manager",),
        ]:
            self.assertFalse(self.check(rows(*parts)))
        for x, y in [(0.6, 0.16), (0.1, 0.7)]:
            lines = rows(a, b, c)
            lines[2] = (c, [(0, len(c), (x, y, x + 0.2, y + 0.02))])
            self.assertFalse(self.check(lines))

    def test_opt_in_and_ocr(self):
        lines = rows("Rolle: Leder", "Kommune: Oslo", "Fodselsar: 1988")
        self.assertFalse(server.scan_page(0, lines, False)[0])
        self.assertFalse(
            server.scan_page(0, lines, False, {"name"}, review_indirect=True)[0]
        )
        self.assertEqual(self.check(lines)[0]["text"], "1988")

    def test_norwegian_retry(self):
        bad = rows("Rolle: Leder", "unreadable", "Fodselsar: 1988")
        good = rows("Rolle: Leder", "Kommune: Oslo", "Fødselsår: 1988")
        self.assertTrue(server.indirect.retry_norwegian(bad))
        self.assertFalse(server.indirect.retry_norwegian(good))
        self.assertFalse(server.indirect.retry_norwegian(rows("Age: 30")))
        self.assertEqual(len(self.check(good, norwegian_review=good)), 1)
        result = self.check(bad, norwegian_review=good)
        self.assertEqual(len(result), 1)
        self.assertIn("OCR NO", result[0]["source"])

    def test_active_masks_win(self):
        lines = rows("Role: Director", "Age: 48", "City: London")
        modules = compile_dictionaries(
            {"other": {"terms": ["48"], "exceptions": []}}, server.TEXT_CATEGORIES
        )
        self.assertEqual(
            [m["source"] for m in self.check(lines, modules=modules)], ["Словарь"]
        )
        direct = dict(self.check(lines)[0])
        direct.pop("reviewOnly")
        direct["source"] = "template"
        with patch.object(
            server.layout_modules, "route", return_value=([direct], {}, True)
        ):
            result = server.scan_layout(
                0,
                lines,
                False,
                {"other"},
                [],
                {"review_indirect": True},
                [{}],
                False,
                False,
            )
            self.assertEqual(result["findings"], [direct])


if __name__ == "__main__":
    unittest.main()
