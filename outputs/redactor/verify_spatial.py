"""Offline regressions for built-in and locally learned spatial fields."""

import os
import unittest
from pathlib import Path
import pymupdf as pdf
from server import document_modules, export_pdf, page_lines, scan_page, TEXT_CATEGORIES


def line(s, x, y):
    return s, [(0, len(s), (x, y, x + 0.09, y + 0.02))]


class SpatialTest(unittest.TestCase):
    def test_local_shape(self):
        example = (
            "Case: AB-123",
            [(0, 5, (0.1, 0.1, 0.2, 0.12)), (6, 12, (0.21, 0.1, 0.3, 0.12))],
        )
        learned = document_modules.learn(
            {1: example}, (0.21, 0.1, 0.3, 0.12), "secret", TEXT_CATEGORIES
        )
        modules = document_modules.compile_modules([learned["field"]], TEXT_CATEGORIES)
        for value in ("CD-456", "CD-4567"):
            lines = {1: line("Case:", 0.2, 0.2), 2: line(value, 0.31, 0.2)}
            found, status = scan_page(0, lines, False, {"secret"}, modules=modules)
            self.assertEqual(
                [m["text"] for m in found], ["CD-456"] if value == "CD-456" else []
            )

    def test_no_guess(self):
        label = line("Client number", 0.3, 0.3)
        for other in (
            [line("12345", 0.3, 0.6)],
            [line("12345", 0.42, 0.3), line("54321", 0.3, 0.34)],
            [line("12345", 0.42, 0.34)],
            [line("12.34", 0.42, 0.3)],
            [line("12345", 0.42, 0.3), line("Kundenummer", 0.54, 0.3)],
        ):
            self.assertFalse(scan_page(0, dict(enumerate([label] + other)), False)[0])
        for text in (
            "XClient Number: 12345",
            "Client Number12345",
            "Код клиента: 12345 руб",
        ):
            self.assertFalse(scan_page(0, {1: line(text, 0.2, 0.3)}, False)[0])
        self.assertFalse(
            scan_page(0, {1: label, 2: line("12345", 0.42, 0.3)}, False, {"name"})[0]
        )

    def test_languages_and_directions(self):
        candidates = (
            Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts/arial.ttf",
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        )
        font = next((p for p in candidates if p.exists()), candidates[-1])
        self.assertTrue(font.exists())
        for label in ("Client Number", "Kundenummer", "Номер клиента", "Номер клієнта"):
            for x, y, side in (
                (305, 220, "справа"),
                (140, 220, "слева"),
                (200, 195, "сверху"),
                (200, 245, "снизу"),
            ):
                with self.subTest(label=label, side=side), pdf.open() as doc:
                    p = doc.new_page(width=600, height=800)
                    p.insert_font(fontname="test", fontfile=str(font))
                    p.insert_text((200, 220), label, fontsize=12, fontname="test")
                    p.insert_text((x, y), "09173", fontsize=12, fontname="test")
                    lines, failed = page_lines(p)
                    self.assertFalse(failed)
                    found, _ = scan_page(0, lines, False)
                    self.assertEqual([m["text"] for m in found], ["09173"])
                    self.assertIn(side, found[0]["source"])
                    target = p.search_for("09173")[0]
                    result = export_pdf(
                        doc.tobytes(), [dict(page=0, box=list(found[0]["box"]))]
                    )
                    with pdf.open(stream=result, filetype="pdf") as cleaned:
                        self.assertFalse(cleaned[0].get_text())
                        self.assertFalse(
                            any(cleaned[0].get_pixmap(clip=target).samples)
                        )

    def test_grid_scan(self):
        from server import scan_text_inputs

        with pdf.open() as original, pdf.open() as scan:
            page = original.new_page(width=612, height=792)
            for x in (50, 220, 390, 560):
                page.draw_line((x, 120), (x, 216), width=1)
            for y in (120, 144, 168, 192, 216):
                page.draw_line((50, y), (560, y), width=1)
            page.insert_text((230, 136), "Client Number", fontsize=12)
            page.insert_text((230, 160), "09173", fontsize=12)
            page.insert_text((60, 136), "Invoice", fontsize=12)
            page.insert_text((60, 160), "Total", fontsize=12)
            raster = scan.new_page(width=612, height=792)
            raster.insert_image(
                raster.rect,
                stream=page.get_pixmap(dpi=125).tobytes("jpeg", jpg_quality=65),
            )
            lines, failed, options = scan_text_inputs(raster, {"identifier"})
            self.assertFalse(failed)
            self.assertTrue(options["table_lines"])
            found, _ = scan_page(0, lines, False, {"identifier"}, **options)
            self.assertTrue(any(m["text"] == "09173" for m in found))
            self.assertFalse(scan_page(0, lines, False, {"name"}, **options)[0])

    def test_inline(self):
        for label in ("Код клієнта", "Kundenr.", "Client number", "Код клиента"):
            s = label + ": 00123"
            row = (
                s,
                [
                    (0, len(label) + 1, (0.1, 0.1, 0.3, 0.12)),
                    (len(label) + 2, len(s), (0.31, 0.1, 0.4, 0.12)),
                ],
            )
            found, _ = scan_page(0, {1: row}, False)
            self.assertEqual(
                [(f["text"], f["box"]) for f in found],
                [("00123", (0.31, 0.1, 0.4, 0.12))],
            )


if __name__ == "__main__":
    unittest.main()
