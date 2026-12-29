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

    def test_stacked(self):
        def rows(word="Hansen", x=0.25, y=0.32):
            return {
                0: ("Anna", [(0, 4, (0.3, 0.2, 0.7, 0.3))]),
                1: ("~", [(0, 1, (0, 0, 1, 1))]),
                2: (word, [(0, len(word), (x, y, x + 0.5, y + 0.1))]),
            }

        index = NameVariants(["Anna Hansen"], [])
        (hit,) = index.stacked(rows())
        self.assertEqual(hit[0], "Anna Hansen")
        self.assertEqual(hit[1][:3], (0.25, 0.2, 0.75))
        for data in (rows("Hanson"), rows(x=0), rows(y=0.7), rows(y=0.21)):
            self.assertFalse(list(index.stacked(data)))
        self.assertFalse(
            list(NameVariants(["Anna Hansen"], ["Hansen"]).stacked(rows()))
        )
        intervening = rows()
        intervening[1] = ("and", [(0, 3, (0, 0, 1, 1))])
        self.assertFalse(list(index.stacked(intervening)))

    def test_photo_retry(self):
        from unittest.mock import patch
        from PIL import Image

        image = Image.new("RGB", (120, 120), "black")

        def scan(enabled=True, categories={"name"}, lines=None):
            modules = compile_dictionaries(
                {"name": dict(terms=["Anna Hansen"], exceptions=[])},
                server.TEXT_CATEGORIES,
                review_names=enabled,
            )
            with patch.object(
                server,
                "photo_inputs",
                return_value=(lines or {}, False, {"raster_text": True}),
            ):
                return server.scan_photo(
                    server.media.as_png(image), False, categories, modules=modules
                )

        with patch.object(
            server, "light_photo_names", return_value=([], False)
        ) as retry:
            self.assertFalse(scan(False)["nameReviewNeeded"])
            self.assertFalse(scan(categories={"other"})["nameReviewNeeded"])
            self.assertFalse(
                scan(lines={0: ("Anna Hansen", [(0, 11, (0, 0, 1, 1))])})[
                    "nameReviewNeeded"
                ]
            )
            retry.assert_not_called()
            missed = scan()
            self.assertTrue(missed["nameReviewNeeded"])
            self.assertFalse(missed["ocrFailed"])
            retry.assert_called_once()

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
