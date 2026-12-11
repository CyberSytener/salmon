"""Compare coverage and readable control glyphs against independent fixture masks."""
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image

bundle = Path(os.environ["REDACTOR_PILOT_BUNDLE"])
truth = Path(__file__).resolve().with_name("ocr-truth")
variant, kind, output = sys.argv[1:4]
slot = bundle / "Pilot/Challenges" / variant


def raster(file):
    if kind == "pdf":
        with pymupdf.open(file) as pdf:
            if pdf.page_count != 1:
                raise ValueError("expected a single scanned page")
            page = pdf[0]
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2.5, 2.5), colorspace=pymupdf.csGRAY)
            structure_ok = not (page.get_text() or pdf.embfile_count()
                                or pdf.metadata["author"] or pdf.get_xml_metadata())
            return np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width), structure_ok
    with Image.open(file) as image:
        return np.asarray(image.convert("L")), not (image.getexif() or "Author" in image.info)


original, _ = raster(slot / ("document.pdf" if kind == "pdf" else "photo.jpg"))
copy, clean = raster(output)
issues = []
if not clean:
    issues.append("metadata-or-text-layer")
if original.shape != copy.shape:
    raise ValueError("output dimensions differ from the source")
fields = ("email", "defect", "status")
if variant == "skew" and kind == "photo":
    fields += ("label",)
details = {}
for name in fields:
    with Image.open(truth / f"{variant}-{kind}-{name}.png") as image:
        mask = np.asarray(image)
    glyphs = mask >= 96
    if name == "email":
        coverage = float((copy[glyphs] < 48).mean())
        if coverage < 0.99:
            issues.append("email-visible")
    elif name == "label":
        preserved = float((np.abs(copy[glyphs].astype("int16") - original[glyphs]) <= 16).mean())
        details["labelPreservation"] = round(preserved, 4)
        if preserved < 0.98:
            issues.append("label-altered")
    else:
        y, x = np.where(mask >= 32)
        region = np.s_[y.min() - 3:y.max() + 4, x.min() - 3:x.max() + 4]
        original_crop, copy_crop = original[region], copy[region]
        correlation = cv2.matchTemplate(copy_crop, original_crop, cv2.TM_CCOEFF_NORMED).item()
        preserved = (np.abs(copy[glyphs].astype("int16") - original[glyphs]) <= 16).mean()
        if correlation < 0.94 or preserved < 0.98:
            issues.append(name + "-altered")
print(json.dumps({"passed": not issues, "issues": issues, "emailCoverage": round(coverage, 4), **details}))
