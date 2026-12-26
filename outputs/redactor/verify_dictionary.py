"""Synthetic regression suite for local redaction dictionaries."""

import unittest
from phrase_index import PhraseIndex, compile_dictionaries
from server import scan_page, TEXT_CATEGORIES


def lookup(text, terms, exceptions=()):
    return [text[a:b] for a, b in PhraseIndex(terms, exceptions).spans(text)]


class TestDictionary(unittest.TestCase):
    def test_multilingual_pdf(self):
        import os
        from pathlib import Path
        import pymupdf as pdf
        from server import page_lines, export_pdf

        font = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts/arial.ttf"
        if not font.exists():
            font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        terms = ["Alice Smith", "Søren Ås", "Олена Коваль", "Анна Ли"]
        modules = compile_dictionaries(
            {"name": {"terms": terms, "exceptions": ["Анна Ли парк"]}}, TEXT_CATEGORIES
        )
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_font(fontname="sample", fontfile=str(font))
            for i, term in enumerate(terms + ["Анна Ли парк"]):
                page.insert_text(
                    (50, 80 + i * 40), term, fontsize=15, fontname="sample"
                )
            lines, failed = page_lines(page)
            self.assertFalse(failed)
            found, _ = scan_page(0, lines, False, {"name"}, modules=modules)
            self.assertEqual([m["text"] for m in found], terms)
            boxes = [{"page": 0, "box": list(m["box"])} for m in found]
            out = export_pdf(doc.tobytes(), boxes)
            with pdf.open(stream=out, filetype="pdf") as redacted:
                self.assertFalse(redacted[0].get_text())
                for term in terms:
                    for rect in page.search_for(term)[:1]:
                        self.assertFalse(any(redacted[0].get_pixmap(clip=rect).samples))
                keep = page.search_for("Анна Ли парк")[0]
                pixels = redacted[0].get_pixmap(clip=keep).samples
                self.assertLess(min(pixels), 100)
                self.assertEqual(max(pixels), 255)

    def test_languages(self):
        for name in ("Alice", "Søren", "Сергій", "Анна"):
            text = f"{name}x 0{name} _{name} ({name.upper()}) {name}!"
            self.assertEqual(lookup(text, [name]), [name.upper(), name])

    def test_original_offsets(self):
        self.assertEqual(
            lookup("Straße Åse A\u030ase Лук’ян", ["STRASSE", "Åse", "лук'ян", "ян"]),
            ["Straße", "Åse", "A\u030ase", "Лук’ян"],
        )
        self.assertEqual(
            lookup("Øya\t  AS, ann. annX", ["øya AS", "ann."]), ["Øya\t  AS", "ann."]
        )
        self.assertFalse(lookup("A\u030a ß", ["a", "s"]))

    def test_exceptions_and_overlap(self):
        self.assertEqual(
            lookup("Анна Ли; Анна, Ли", ["Анна", "Ли"], ["АННА ЛИ"]), ["Анна", "Ли"]
        )
        self.assertEqual(
            lookup("Anna May Lee", ["Anna", "Anna May", "May Lee"]),
            ["Anna May", "May Lee"],
        )
        self.assertEqual(lookup("May Lee", ["May Lee"], ["May"]), ["May Lee"])
        self.assertFalse(lookup("Nord AS", ["Nord AS", "Nord"], ["nord as"]))
        self.assertEqual(lookup("A+B (A.B) A0B", ["A.B", "A+B"]), ["A+B", "A.B"])

    def test_invalid(self):
        for terms in (
            [""],
            ["*"],
            ["a\u0000b"],
            ["x" * 97],
            ["x"] * 257,
            ["x" * 96] * 86,
            [1],
            "word",
        ):
            with self.assertRaises(ValueError):
                compile_dictionaries(
                    {"name": {"terms": terms, "exceptions": []}}, TEXT_CATEGORIES
                )
        for bad in (None, [], {"face": {}}, {"name": {"terms": ["x"]}}):
            with self.assertRaises(ValueError):
                compile_dictionaries(bad, TEXT_CATEGORIES)

    def test_independent_categories_and_rules(self):
        text = "Alice alice@example.invalid"
        options = {
            "name": {"terms": ["Alice"], "exceptions": ["Alice"]},
            "other": {"terms": ["Alice"], "exceptions": []},
            "contact": {
                "terms": ["alice@example.invalid"],
                "exceptions": ["alice@example.invalid"],
            },
        }
        modules = compile_dictionaries(options, TEXT_CATEGORIES)
        lines = {
            1: (
                text,
                [(0, 5, (0.1, 0.1, 0.2, 0.2)), (6, len(text), (0.3, 0.1, 0.7, 0.2))],
            )
        }

        def results(categories):
            return {
                (m["kind"], m["source"])
                for m in scan_page(0, lines, False, categories, modules=modules)[0]
            }

        self.assertEqual(results({"name"}), set())
        self.assertEqual(
            results({"other", "contact"}),
            {("other", "Словарь"), ("contact", "Правило")},
        )
        self.assertFalse(scan_page(0, lines, False, {"other"})[0])


if __name__ == "__main__":
    unittest.main()
