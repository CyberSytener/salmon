import unittest
import server
from phrase_index import compile_dictionaries, NameVariants


def candidates(s, names, exceptions=()):
    return [
        (s[a:b], term) for a, b, term, _ in NameVariants(names, exceptions).spans(s)
    ]


class VariantTest(unittest.TestCase):
    def test_languages(self):
        for term, read in [
            ("Søren Berg", "Soren Berg"),
            ("Alice Parker", "Alice Pakrer"),
            ("Олена Коваль", "Олена К0валь"),
            ("Анна Соколова", "Ана Соколова"),
        ]:
            self.assertEqual(candidates("(" + read + ")", [term]), [(read, term)])

    def test_missing_space(self):
        terms = ["Anna Hansen"]
        for text in ("AnnaHansen", "__AnnaHansen", "(AnnaHansen)"):
            self.assertEqual(candidates(text, terms), [("AnnaHansen", terms[0])])
        for text in (
            "xAnnaHansen",
            "id__AnnaHansen",
            "_AnnaHansen",
            "AnnaHansen_1",
            "AnnaHansen@example.org",
            "AnaHansen",
        ):
            self.assertFalse(candidates(text, terms))
        for other in ("Ann Ahansen", "AnnaHansen"):
            self.assertFalse(candidates("AnnaHansen", terms + [other]))
        for skip in ("Anna Hansen", "AnnaHansen", "Hansen"):
            self.assertFalse(candidates("__AnnaHansen", terms, [skip]))

    def test_controls(self):
        for value in [
            "Jens Berg",
            "Søren Berg",
            "Soren Berg",
            "S0ren Borg",
            "S0ren, Berg",
            "S0ren Bergson",
            "S0ren",
            "S0ren_Berg",
        ]:
            self.assertFalse(candidates(value, ["Søren Berg", "Soren Berg"]))
        self.assertFalse(candidates("S0ren Berg", ["Søren Berg", "Soren Berg"]))
        self.assertFalse(candidates("S0ren Berg", ["Søren Berg"], ["S0ren Berg"]))
        self.assertFalse(candidates("S0ren Berg", ["Søren Berg"], ["Søren Berg"]))
        self.assertFalse(
            candidates("S0ren Berg", ["Søren Berg", "S0ren Berg".replace("0", "о")])
        )
        self.assertFalse(candidates("J0nes", ["Jones"]))

    def test_different_people(self):
        # These hypothetical people have similar spellings. Exact entries take priority.
        for ref, other in [
            ("Anna Hansen", "Ana Hansen"),
            ("Sara Berg", "Sára Berg"),
            ("Jonas Vik", "Jónas Vik"),
            ("Milla Lund", "Mila Lund"),
        ]:
            self.assertFalse(candidates(other, [ref, other]))
            self.assertFalse(candidates(other, [ref], [other]))
            self.assertEqual(candidates(other, [ref]), [(other, ref)])

    def test_scan_margin(self):
        lines = {1: ("Soren Berg", [(0, 10, (0.001, 0.2, 0.3, 0.3))])}
        for term in ("Soren Berg", "Søren Berg"):
            modules = compile_dictionaries(
                {"name": dict(terms=[term], exceptions=[])},
                server.TEXT_CATEGORIES,
                review_names=True,
            )

            def boxes(raster):
                hits, _ = server.scan_page(
                    0,
                    lines,
                    False,
                    {"name"},
                    modules=modules,
                    raster_text=raster,
                    page_aspect=2,
                )
                return [hit["box"] for hit in hits]

            (box,) = boxes(True)
            for actual, expected in zip(box, (0, 0.186, 0.328, 0.314)):
                self.assertAlmostEqual(actual, expected)
            if term == "Soren Berg":
                self.assertEqual(boxes(False), [(0.001, 0.2, 0.3, 0.3)])
            else:
                self.assertFalse(boxes(False))

    def test_scope(self):
        text = "Soren Berg"
        lines = {
            1: (text, [(0, 5, (0.1, 0.2, 0.2, 0.3)), (6, 10, (0.21, 0.2, 0.3, 0.3))])
        }

        def result(terms, raster=True, enabled=True, kind="name"):
            modules = compile_dictionaries(
                {kind: dict(terms=terms, exceptions=[])},
                server.TEXT_CATEGORIES,
                review_names=enabled,
            )
            return server.scan_page(
                0, lines, False, {kind}, modules=modules, raster_text=raster
            )[0]

        for kwargs in [{"raster": False}, {"enabled": False}, {"kind": "other"}]:
            self.assertFalse(result(["Søren Berg"], **kwargs))
        self.assertFalse(result(["Søren Berg", text])[0].get("reviewOnly"))
        (hit,) = result(["Søren Berg"])
        self.assertTrue(hit["nameVariant"] and hit["reviewOnly"])
        self.assertEqual((hit["text"], hit["suggestion"]), (text, "Søren Berg"))
        self.assertNotIn(text, hit["source"])


if __name__ == "__main__":
    unittest.main()
