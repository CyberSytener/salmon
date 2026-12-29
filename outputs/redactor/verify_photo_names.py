"""Regression tests for local photo retries. No external data or model needed."""

import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

import server
from phrase_index import compile_dictionaries


def name_index(exceptions=()):
    modules = compile_dictionaries(
        {
            "name": dict(
                terms=["Anna Hansen", "Eva Nord", "Smith"], exceptions=list(exceptions)
            )
        },
        server.TEXT_CATEGORIES,
        review_names=True,
    )
    return modules[0][2]


class PhotoRetryTests(unittest.TestCase):
    def test_adaptive_edges(self):
        gray = np.full((1000, 1000), 255, np.uint8)
        box = (0.2, 0.1, 0.4, 0.125)

        def result():
            return server.photo_name_box(box, gray, server.PHOTO_EDGE_THRESHOLD)

        self.assertEqual(result(), box)
        gray[105:120, 197:204] = 0
        gray[105:120, 395:403] = 0
        expanded = result()
        self.assertAlmostEqual(expanded[0], 0.196)
        self.assertAlmostEqual(expanded[2], 0.404)
        self.assertEqual(expanded[1::2], box[1::2])
        self.assertEqual(server.photo_name_box(box, gray, 0), box)
        gray[:] = 255
        gray[115, 100:500] = 0
        self.assertEqual(result(), box)
        gray[101:124, 196:200] = 0
        self.assertEqual(result(), box)
        gray[101:124, 150:240] = 0
        self.assertEqual(result(), box)
        self.assertEqual(
            server.photo_name_box((0, 0, 0.1, 0.03), gray, 0.3), (0, 0, 0.1, 0.03)
        )

    def test_extra_form_variants(self):
        from phrase_index import NameVariants

        index = NameVariants(["José Silva", "Anna Hansen"], [])
        self.assertTrue(index.has_latin_names())
        self.assertTrue(NameVariants(["José Silva"], []).has_latin_names())
        self.assertFalse(NameVariants(["Анна Петрова"], []).has_latin_names())
        for text, expected in [
            ("Jose Silva", "José Silva"),
            ("Anna:Hansen", "Anna Hansen"),
        ]:
            (item,) = index.form_variants(text)
            self.assertEqual(item, (0, len(text), expected))
        for text in (
            "Ana:Hansen",
            "Anna: Hansen",
            "Anna:Hansen@example.org",
            "https://Anna:Hansen",
            "id_Anna:Hansen",
            "Anna:Hansen:Port",
        ):
            self.assertFalse(list(index.form_variants(text)))
        self.assertFalse(
            list(
                NameVariants(["Anna Hansen"], ["Anna:Hansen"]).form_variants(
                    "Anna:Hansen"
                )
            )
        )
        self.assertFalse(
            list(
                NameVariants(["José Silva", "Josè Silva"], []).form_variants(
                    "Jose Silva"
                )
            )
        )

    def test_form_variant_is_pending(self):
        photo = Image.new("RGB", (1000, 1000), "white")
        ImageDraw.Draw(photo).line((50, 100, 800, 100), fill="black")
        lines = {1: ("Anna:Hansen", [(0, 11, (0.1, 0.1, 0.3, 0.13))])}
        with patch.object(server, "form_ocr", return_value=(lines, False)):
            hits, failed = server.form_name_suggestions(photo, name_index(), [])
        self.assertFalse(failed)
        (hit,) = hits
        self.assertTrue(hit["reviewOnly"] and hit["nameVariant"])
        self.assertEqual(hit["suggestion"], "Anna Hansen")
        self.assertEqual(hit["text"], "Anna:Hansen")

    def test_panel_bounds(self):
        channel = np.full((500, 500), 240, np.uint8)
        for x, y in [(0, 0), (80, 100), (210, 200), (350, 300)]:
            channel[y : y + 80, x : x + 90] = 40
            channel[y + 20 : y + 40, x + 30 : x + 40] = 245
        panels = server.dark_panels(channel)
        self.assertEqual(len(panels), 2)
        self.assertTrue(all(x > 0 and y > 0 for x, y, w, h in panels))
        self.assertFalse(server.dark_panels(np.zeros_like(channel)))
        self.assertFalse(server.dark_panels(np.full_like(channel, 255)))

    def test_crop_coordinates(self):
        lines = {
            1: ("ANNA", [(0, 4, (0.2, 0.25, 0.8, 0.40))]),
            2: ("HANSEN", [(0, 6, (0.1, 0.42, 0.9, 0.59))]),
        }
        (hit,) = server.stacked_photo_hits(
            lines, name_index().variants, 1000, 500, (300, 100, 200, 100)
        )
        self.assertTrue(hit["reviewOnly"] and hit["nameVariant"])
        for got, expected in zip(hit["box"], (0.3179, 0.2458, 0.4821, 0.3222)):
            self.assertAlmostEqual(got, expected)
        self.assertFalse(
            server.stacked_photo_hits(
                lines,
                name_index(["Anna Hansen"]).variants,
                1000,
                500,
                (300, 100, 200, 100),
            )
        )

    def test_rules_removed_only_from_copy(self):
        src = Image.new("RGB", (1000, 800), "white")
        pen = ImageDraw.Draw(src)
        pen.line((200, 100, 800, 100), fill="black", width=2)
        pen.line((810, 50, 810, 700), fill="black", width=2)
        for x in range(50, 700, 6):
            pen.rectangle((x, 200, x + 1, 201), fill="black")
        pen.rectangle((300, 400, 302, 408), fill="black")
        before = src.tobytes()
        out = server.cleaned_photo_form(src)
        self.assertEqual(src.tobytes(), before)
        for xy in [(400, 100), (810, 400), (110, 200)]:
            self.assertEqual(out.getpixel(xy), (255, 255, 255))
        self.assertEqual(out.getpixel((301, 403)), (0, 0, 0))
        for color in ["black", "white"]:
            self.assertIsNone(
                server.cleaned_photo_form(Image.new("RGB", (400, 400), color))
            )

    def test_only_new_full_names_are_suggested(self):
        photo = Image.new("RGB", (1000, 1000), "white")
        ImageDraw.Draw(photo).line((50, 100, 800, 100), fill="black")
        lines = {
            1: (
                "Anna Hansen",
                [(0, 4, (0.1, 0.1, 0.2, 0.13)), (5, 11, (0.21, 0.1, 0.3, 0.13))],
            ),
            2: ("Eva Nord", [(0, 8, (0.1, 0.4, 0.3, 0.43))]),
            3: ("Smith", [(0, 5, (0.1, 0.5, 0.3, 0.53))]),
            4: ("Ana Hansen", [(0, 10, (0.1, 0.6, 0.3, 0.63))]),
        }
        found = [dict(kind="name", box=(0.1, 0.4, 0.3, 0.43))]
        with patch.object(server, "form_ocr", return_value=(lines, False)):
            hits, failed = server.form_name_suggestions(photo, name_index(), found)
            self.assertFalse(failed)
            (hit,) = hits
            self.assertTrue(hit["reviewOnly"] and hit["formRetry"])
            self.assertEqual(hit["text"], "Anna Hansen")
            self.assertFalse(
                server.form_name_suggestions(photo, name_index(["Hansen"]), found)[0]
            )
        with patch.object(server, "form_ocr", return_value=({}, True)):
            self.assertEqual(
                server.form_name_suggestions(photo, name_index(), found), ([], True)
            )


if __name__ == "__main__":
    unittest.main()
