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


if __name__ == "__main__":
    check()
    print("Email soft hyphen regression passed")
