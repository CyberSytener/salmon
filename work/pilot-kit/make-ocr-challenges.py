"""Build fixed, synthetic OCR challenges with independently rendered glyph masks."""
import io
import json
import os
import shutil
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

work = Path(__file__).resolve().parent
outputs = work.parents[1] / "outputs"
source = outputs / "redactor/pilot/Challenges"
bundle = outputs / "Redactor Windows/Pilot/Challenges"
truth = work / "ocr-truth"
font_path = Path(os.environ["WINDIR"]) / "Fonts/arial.ttf"
size = (1440, 900)
cases = {
    "small": (19, 0, 75, 240),
    "skew": (32, 8, 75, 240),
    "faded": (30, 0, 154, 207),
    "mixed": (19, -7, 154, 207),
}
controls = {
    "defect": "Дефект — вибрация насоса",
    "status": "Статус — требуется осмотр",
}


def make_image(variant, kind, settings):
    pixels, angle, ink, paper = settings
    page = Image.new("L", size, paper)
    draw = ImageDraw.Draw(page)
    field = ImageFont.truetype(str(font_path), pixels)
    draw.rectangle((120, 112, 1310, 732), outline=paper - 21, width=2)
    draw.text((184, 158), "Карточка осмотра оборудования",
              font=ImageFont.truetype(str(font_path), 35), fill=ink)
    draw.line((184, 364, 1240, 364), fill=paper - 22, width=2)
    fields = {
        "label": (184, 270, "Email:"),
        "email": (270, 270, f"{kind}.{variant}@example.test"),
        "defect": (184, 435, controls["defect"]),
        "status": (184, 520, controls["status"]),
    }
    masks = {}
    for name, (x, y, value) in fields.items():
        draw.text((x, y), value, font=field, fill=ink)
        mask = Image.new("L", size)
        ImageDraw.Draw(mask).text((x, y), value, font=field, fill=255)
        masks[name] = mask.rotate(angle, Image.Resampling.BICUBIC)
    page = page.rotate(angle, Image.Resampling.BICUBIC, fillcolor=paper)
    return page, masks


def main():
    truth.mkdir(exist_ok=True)
    for variant, settings in cases.items():
        folder = source / variant
        folder.mkdir(parents=True, exist_ok=True)
        for kind, name in (("pdf", "document.pdf"), ("photo", "photo.jpg")):
            page, masks = make_image(variant, kind, settings)
            for field, mask in masks.items():
                mask.save(truth / f"{variant}-{kind}-{field}.png")
            if kind == "pdf":
                with pymupdf.open() as pdf:
                    image = io.BytesIO()
                    page.save(image, "PNG")
                    scanned = pdf.new_page(width=576, height=360)
                    scanned.insert_image(scanned.rect, stream=image.getvalue())
                    pdf.set_metadata({"author": "Synthetic OCR pilot"})
                    pdf.embfile_add("fixture.txt", b"Synthetic inspection copy")
                    pdf.save(folder / name, deflate=True)
            else:
                exif = page.getexif()
                exif[315] = "Synthetic OCR pilot"
                page.convert("RGB").save(folder / name, quality=72, exif=exif)
            (bundle / variant).mkdir(parents=True, exist_ok=True)
            shutil.copy2(folder / name, bundle / variant / name)
    (truth / "cases.json").write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
