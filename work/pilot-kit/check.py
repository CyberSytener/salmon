"""Score a single exported fixture for the scripted technical rehearsal."""

import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image


ROOT = Path(__file__).resolve().parent
BUNDLE = Path(os.environ.get("REDACTOR_PILOT_BUNDLE", ROOT.parent.parent / "outputs" / "Redactor Windows"))
os.environ["REDACTOR_RESOURCES"] = str(BUNDLE / "resources")
sys.path.insert(0, str(BUNDLE / "app"))
import media


def crop(frame, box):
    height, width = frame.shape[:2]
    x0, y0, x1, y1 = [round(value * dimension) for value, dimension in zip(box, (width, height, width, height))]
    return frame[y0:y1, x0:x1]


def strength(frame, box):
    return cv2.Laplacian(crop(frame, box), cv2.CV_64F).var()


def covered(source, output, target):
    box = target["box"]
    if target["kind"] == "solid":
        return (crop(output, box).max(axis=2) < 32).mean() >= 0.99
    return strength(output, box) <= 0.25 * strength(source, box)


def preserved(source, output, box):
    a, b = (crop(frame, box).astype(np.float32) for frame in (source, output))
    similarity = cv2.matchTemplate(b, a, cv2.TM_CCOEFF_NORMED).item()
    return similarity >= 0.8 and strength(output, box) >= 0.10 * strength(source, box)


def pixels(page):
    image = page.get_pixmap(colorspace=pymupdf.csRGB)
    return np.frombuffer(image.samples, dtype=np.uint8).reshape(image.height, image.width, 3)


def pdf_checks(source, output, targets):
    with pymupdf.open(source) as original, pymupdf.open(output) as cleaned:
        if len(cleaned) != len(original):
            return ["page-count"]
        before = [pixels(page) for page in original]
        after = [pixels(page) for page in cleaned]
        failed = [f"page-{T['page'] + 1}-area-{i}" for i, T in enumerate(targets, start=1)
                  if not covered(before[T["page"]], after[T["page"]], T)]
        if (cleaned.metadata["author"] or cleaned.embfile_count() or cleaned.get_xml_metadata()
                or any(page.get_text() or page.first_annot or page.first_widget for page in cleaned)):
            failed.append("pdf-structure")
        for page, (a, b) in enumerate(zip(before, after), start=1):
            for field, area in (("defect", (0.083, 0.66, 0.59, 0.72)),
                                ("status", (0.083, 0.76, 0.59, 0.82))):
                if not preserved(a, b, area):
                    failed.append(f"page-{page}-{field}")
        return failed


def image_checks(source, output, targets):
    with Image.open(source) as original, Image.open(output) as cleaned:
        if original.size != cleaned.size:
            return ["image-size"]
        before, after = np.array(original.convert("RGB")), np.array(cleaned.convert("RGB"))
        failed = [T["kind"] for T in targets if not covered(before, after, T)]
        if "Author" in cleaned.info or cleaned.getexif():
            failed.append("image-metadata")
        if not preserved(before, after, (0.06, 0.79, 0.49, 0.86)):
            failed.append("image-control")
        return failed


def video_checks(source, output, targets):
    info = media.video_info(output.read_bytes())
    original = media.video_info(source.read_bytes())
    failed = set()
    if info["hasAudio"]:
        failed.add("audio")
    if any(info[key] != original[key] for key in ("width", "height", "fps")):
        failed.add("video-format")
    if abs(info["duration"] - original["duration"]) > 0.02:
        failed.add("video-duration")
    with media.read_frames(source, 960, 540, "12") as before:
        with media.read_frames(output, 960, 540, "12") as after:
            try:
                for index, (a, b, box) in enumerate(zip(before, after, targets, strict=True)):
                    if any(not covered(a, b, T) for T in box):
                        failed.add(f"frame-{index}")
                    if not preserved(a, b, (0.06, 0.79, 0.49, 0.86)):
                        failed.add("video-control")
            except ValueError:
                failed.add("video-frame-count")
    return sorted(failed)


variant, kind, output = sys.argv[1:4]
checks, extensions = (
    {"pdf": pdf_checks, "photo": image_checks, "video": video_checks},
    {"pdf": "document.pdf", "photo": "photo.png", "video": "video.mp4"},
)
with (ROOT / "targets.json").open(encoding="utf-8") as source:
    targets = json.load(source)[variant][kind]
path = BUNDLE / "Pilot" / "Cases" / variant / extensions[kind]
issues = checks[kind](path, Path(output), targets)
print(json.dumps({"passed": not issues, "issues": issues}))
