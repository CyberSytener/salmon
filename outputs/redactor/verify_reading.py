"""Check recognition models, field selection, mask-coordinate mapping and noisy text spans."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pymupdf

import handwriting
import form_fields
import word_hints
import server


def scan(text):
    spans = []
    for i, word in enumerate(text.split()):
        start = text.index(word, spans[-1][1] if spans else 0)
        spans.append((start, start+len(word), (.05*i, .1, .05*i+.04, .2)))
    return server.scan_page(0, {1:(text,spans)}, False, {"contact"})[0]


def check():
    for line, quote in [
            ("Почта: eva @ example . org", "eva @ example . org"),
            ("Email: test[at]example.org", "test[at]example.org"),
            ("Tlf: +47 41O 12 345", "+47 41O 12 345"),
            ("Телефон: +7 9О1 555 О1 02", "+7 9О1 555 О1 02")]:
        assert [r["text"] for r in scan(line)] == [quote]
    for control in ("Цена 12.50", "Order 2026-12-12", "Lab @ Oslo", "Tlf: Oslo", "ID: 12345678"):
        assert not scan(control)
    a = ("x @ example", [(0, 11, (.1, .1, .35, .2))])
    b = (". org", [(0, 5, (.36, .1, .45, .2))])
    assert server.join_email_fragments({1:a, 2:b})[1][0] == "x @ example . org"
    assert len(server.join_email_fragments({1:a, 2:(b[0], [(0,5,(.36,.3,.45,.4))])})) == 2
    sheet = Image.new("L", (760, 640), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("arial.ttf", 40)
    draw.text((60, 80), "test", fill=0, font=font)
    assert handwriting.recognize(sheet, [.075,.14,.17,.19])["words"]
    assert handwriting.recognize(sheet, [.075,.14,.17,.19], line=True)["words"]
    assert not word_hints.candidates("а12345")
    assert not word_hints.candidates("name@example.org")
    assert word_hints.lexicon()[0]
    draw.text((280,80), "123456", fill=0, font=font)
    def labels(im):
        return {0:("Soker:",[(0,6,(.08,.14,.23,.20))])},False
    fields = form_fields.read(sheet,labels,{"name"})["words"]
    assert len(fields)==1 and fields[0]["kind"]=="name" and fields[0]["box"][0]>.23
    assert fields[0]["reader"] == "no" and "suggestion" not in fields[0]
    assert not form_fields.read(sheet,labels,{"contact"})["words"]
    assert not form_fields.read(Image.new("L",sheet.size,255),labels,{"name"})["words"]
    assert not handwriting.recognize(Image.new("L", sheet.size, 255))["words"]
    sample = np.full((200,480),255,dtype=np.uint8)
    sample[63:82,180:330] = 0
    sample[98:118,180:310] = 0
    sample[130:148,180:350] = 0
    sample[130:148,25:100] = 0
    sample[:,::5] = 255
    bounds,rows = form_fields.address_lines(sample,[.05,.10,.25,.20],(166,10,355,50),sample[14:42,180:340])
    assert len(rows)==3 and 118 <= bounds[3] < 130
    sample[63:82,25:100] = 0
    sample[:,::5] = 255
    bounds,rows = form_fields.address_lines(sample,[.05,.10,.25,.20],(166,10,355,50),sample[14:42,180:340])
    assert len(rows)==1 and bounds[3]==50
    mask = {"page":0, "box":[.1,.1,.9,.9], "polygon":[[.1,.1],[.9,.7],[.9,.9],[.1,.3]]}
    with pymupdf.open() as pdf:
        pdf.new_page(width=160, height=160)
        result = server.export_pdf(pdf.tobytes(), [mask])
    with pymupdf.open(stream=result, filetype="pdf") as pdf:
        raster = np.array(server.page_image(pdf[0],400))
        assert raster[200,200].max() == 0 and raster[90,290].min() == 255
    print("OK: OCR noise, field profiles, all four ONNX networks and projected PDF masks")


if __name__ == "__main__":
    check()
