"""Synthetic damaged documents. Compare projected redaction masks with known sensitive/control pixels."""
import io
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
import server
import media


def sheet(style, index):
    rng = np.random.default_rng(82 + index)
    font = ImageFont.truetype("arial.ttf", 40)
    layers = [Image.new("L", (1160, 700)) for _ in range(3)]
    control, private, labels = [ImageDraw.Draw(layer) for layer in layers]
    for n, text in enumerate(["Service report / Oslo", "Approved on 2026-11-28", "Ordren er ferdig"]):
        control.text((80, 64+n*235), text, font=font, fill=255)
    labels.text((80, 174), "Email:", font=font, fill=255)
    private.text((265, 174), f"test{index:02d} @ example . org", font=font, fill=255)
    labels.text((80, 410), "Phone:", font=font, fill=255)
    private.text((265, 410), f"+1 202 555 01{index:02d}", font=font, fill=255)
    src = np.float32([[0, 0], [1159, 0], [1159, 699], [0, 699]])
    if "perspective" in style:
        dst = np.float32([[166, 105], [1240, 27], [1330, 845], [54, 774]])
    else:
        angle = [-11, 8, 0][index % 3]
        dst = cv2.transform(src[None], cv2.getRotationMatrix2D((580, 350), angle, 1))[0]+[110, 110]
    transform = cv2.getPerspectiveTransform(src, dst.astype(np.float32))
    masks = [cv2.warpPerspective(np.asarray(layer), transform, (1380, 920)) for layer in layers]
    page = cv2.warpPerspective(np.full((700, 1160), 238, np.uint8), transform, (1380, 920),
                               borderValue=65 if "perspective" in style else 238)
    contrast = .35 if "faded" in style else .83
    noise = rng.normal(0, 3 if "faded" in style else 1, page.shape)
    image = np.uint8(np.clip(page - np.maximum.reduce(masks)*contrast + noise, 0, 255))
    success, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 72])
    assert success
    return data.tobytes(), masks


def check(style, index, kind):
    data, masks = sheet(style, index)
    if kind == "pdf":
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=552, height=368)
            page.insert_image(page.rect, stream=data)
            lines, failed, opts = server.scan_text_inputs(page, {"contact"})
            found, _ = server.scan_page(0, lines, False, {"contact"}, **opts)
            original = pdf.tobytes()
            before = server.page_image(page, 2400)
        with pymupdf.open(stream=server.export_pdf(original, json.loads(json.dumps(found))), filetype="pdf") as pdf:
            after = server.page_image(pdf[0], 2400)
    else:
        scan = server.scan_photo(data, False, {"contact"})
        found, failed = scan["findings"], scan["ocrFailed"]
        before = media.picture(data)
        after = media.picture(media.export_photo(data, json.loads(json.dumps(found))))
    a, b = np.asarray(before.convert("L")), np.asarray(after.convert("L"))
    unchanged = (np.abs(a.astype(int)-b) <= 15)
    control = unchanged[masks[0]>96].mean()
    labels = unchanged[masks[2]>96].mean()
    coverage = (b[masks[1]>96]<48).mean()
    return dict(kind=kind, style=style, index=index, masks=len(found), coverage=float(coverage),
                control=float(control), labels=float(labels),
                passed=bool(not failed and control>=.99 and coverage==1 and labels>=.98))


if __name__ == "__main__":
    results = []
    for style in ["skew", "skew-faded", "perspective", "perspective-faded"]:
        for i in ([0, 1] if "skew" in style else [2]):
            for kind in ("photo", "pdf"):
                row = check(style, i, kind)
                print(row, flush=True)
                results.append(row)
    Path(sys.argv[1]).write_text(json.dumps(results, indent=2))
    sys.exit(int(not all(row["passed"] for row in results)))
