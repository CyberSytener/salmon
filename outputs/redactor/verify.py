"""Small regression check for OCR, coordinates and PDF export."""

import io
import os
import sys
from pathlib import Path

import pymupdf
from PIL import Image

from server import export_pdf, page_lines, scan_page


def sample_pdf():
    font = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf"
    if not font.exists():
        font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    with pymupdf.open() as pdf, pymupdf.open() as original_scan:
        page = pdf.new_page(width=560, height=420)
        page.insert_font(fontname="arial", fontfile=str(font))
        for y, text in [
            (58, "Контрольный документ"),
            (117, "Пациент: Алина Ветрова"),
            (154, "Адрес доставки: улица Маячная, дом 42, Осло"),
            (191, "Email: audit42@example.invalid"),
            (267, "Отчёт готов. Сумма: 250 крон."),
        ]:
            page.insert_text((49, y), text, fontsize=17, fontname="arial")
        page.add_text_annot((48, 370), "hidden-note")
        pdf.embfile_add("hidden.txt", b"hidden-attachment")
        pdf.set_metadata({"author": "hidden-author"})

        scan = original_scan.new_page(width=560, height=420)
        scan.insert_text((49, 58), "SCANNED TEST FORM", fontsize=23)
        scan.insert_text((49, 130), "Email: scan42@example.com", fontsize=22)
        scan.insert_text((49, 208), "Source status: complete", fontsize=18)
        flat = pdf.new_page(width=560, height=420)
        flat.insert_image(flat.rect, pixmap=scan.get_pixmap(dpi=180))
        return pdf.tobytes()


def check():
    original = sample_pdf()
    with pymupdf.open(stream=original, filetype="pdf") as pdf:
        pdf[0].set_rotation(90)
        original = pdf.tobytes()
        word = next(word for word in pdf[0].get_text("words") if word[4] == "audit42@example.invalid")
        expected = pymupdf.Rect(word[:4]) * pdf[0].rotation_matrix
        found = []
        for number, page in enumerate(pdf):
            lines, failed = page_lines(page)
            assert not failed, "OCR must be available"
            matches, _ = scan_page(number, lines, use_model=False)
            assert len(matches) == 1, matches
            found.extend(matches)
    assert found[0]["text"] == "audit42@example.invalid"
    assert found[1]["text"].lower() == "scan42@example.com"
    actual = found[0]["box"]
    assert max(abs(a - b) for a, b in zip(actual, (
        expected.x0 / 420, expected.y0 / 560, expected.x1 / 420, expected.y1 / 560,
    ))) < 0.005, "The rotated mask must cover the target text"

    result = export_pdf(original, [{"page": item["page"], "box": list(item["box"])} for item in found])
    with pymupdf.open(stream=result, filetype="pdf") as pdf:
        assert pdf.page_count == 2 and not pdf.embfile_count() and not pdf.metadata["author"]
        for page, item in zip(pdf, found):
            assert not page.get_text() and not page.get_links() and not page.first_annot
            pixmap = page.get_pixmap()
            view = Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("RGB")
            x0, y0, x1, y1 = item["box"]
            center = (int((x0 + x1) / 2 * view.width), int((y0 + y1) / 2 * view.height))
            assert view.getpixel(center) == (0, 0, 0)
            assert view.getpixel((2, 2)) == (255, 255, 255)
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
        path.mkdir(parents=True, exist_ok=True)
        (path / "synthetic.pdf").write_bytes(sample_pdf())
        (path / "redaction-check.pdf").write_bytes(result)
    print("OK: OCR, rotated coordinates, baked masks, and clean PDF structure.")


if __name__ == "__main__":
    check()
