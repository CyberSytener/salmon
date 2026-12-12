"""Regression check for exact email spans after reading a PDF soft hyphen."""
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
import server


def check():
    # Simulate OCR/PDF extraction with separate boxes before and after the soft hyphen.
    text = "Email: first\u00adlast@dept\u00adlab.invalid"
    expected = "first-last@dept-lab.invalid"
    spans = [(0, 6, (.1, .2, .2, .3)), (7, 13, (.25, .2, .35, .3)),
             (13, len(text), (.36, .2, .8, .3))]
    lines = {1: (text, spans)}

    def model(chunk):
        assert chunk == {1: "Email: " + expected}
        return [{"line": 1, "quote": expected, "kind": "contact"}]

    with patch.object(server, "ask_model", side_effect=model):
        found, status = server.scan_page(0, lines, True, {"contact"})
    assert status == "ok" and len(found) == 1
    assert found[0]["text"] == expected and found[0]["box"] == (.25, .2, .8, .3)
    assert lines[1][0] == text
    assert server.normalize_email_hyphens("co\u00adoperate " + text) == "co\u00adoperate Email: " + expected
    found, status = server.scan_page(0, {}, False, {"contact"}, ocr_emails=lines.values())
    assert status == "off" and [item["text"] for item in found] == [expected]

    # Soft hyphen in phone numbers, secrets, identifiers, and hyphenated names.
    phone_text = "Reach via: (200) 555\u00ad0103"
    phone_spans = [(0, 5, (.1, .3, .18, .35)), (6, 10, (.19, .3, .25, .35)),
                   (11, 16, (.27, .3, .36, .35)), (17, len(phone_text), (.37, .3, .55, .35))]
    secret_text = "api\u00adkey: sk\u00adlive\u00adabc"
    secret_spans = [(0, 8, (.1, .4, .25, .45)), (9, len(secret_text), (.27, .4, .55, .45))]
    name_text = "Пациент: Анна\u00adМария"
    name_spans = [(0, 8, (.1, .5, .25, .55)), (9, len(name_text), (.27, .5, .55, .55))]
    id_text = "ID: XY\u00ad12345"
    id_spans = [(0, 3, (.1, .6, .18, .65)), (4, len(id_text), (.2, .6, .45, .65))]
    mixed_lines = {
        1: (phone_text, phone_spans),
        2: (secret_text, secret_spans),
        3: (name_text, name_spans),
        4: (id_text, id_spans),
    }

    def mixed_model(chunk):
        assert chunk[1] == "Reach via: (200) 555-0103"
        assert chunk[2] == "api-key: sk-live-abc"
        assert chunk[4] == "ID: XY-12345"
        return [
            {"line": 1, "quote": "(200) 555-0103", "kind": "contact"},
            {"line": 3, "quote": "Анна-Мария", "kind": "name"},
            {"line": 4, "quote": "XY-12345", "kind": "identifier"},
        ]

    with patch.object(server, "ask_model", side_effect=mixed_model):
        found, status = server.scan_page(0, mixed_lines, True, {"contact", "secret", "name", "identifier"})
    assert status == "ok"
    assert {(item["kind"], item["text"], item["box"]) for item in found} == {
        ("contact", "(200) 555-0103", (.27, .3, .55, .35)),
        ("secret", "sk-live-abc", (.27, .4, .55, .45)),
        ("name", "Анна-Мария", (.27, .5, .55, .55)),
        ("identifier", "XY-12345", (.2, .6, .45, .65)),
    }
    assert mixed_lines[1][0] == phone_text
    assert server.normalize_soft_hyphens("co\u00adoperate " + phone_text) == "co\u00adoperate Reach via: (200) 555-0103"


if __name__ == "__main__":
    check()
    print("Email soft hyphen regression passed")
