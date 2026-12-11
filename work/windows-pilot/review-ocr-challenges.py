"""Recheck the VM exports and render their control text for visual review."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

run = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[1]
fixtures = root / "pilot-kit"
truth = fixtures / "ocr-truth"
outputs = root.parent / "outputs"
bundle = outputs / "Redactor Windows"
python = bundle / "runtime/python/python.exe"
destination = outputs / (sys.argv[2] if len(sys.argv) > 2 else "pilot-ocr-challenges")
destination.mkdir(exist_ok=True)
environment = {**os.environ, "REDACTOR_PILOT_BUNDLE": str(bundle)}
variants = json.loads((truth / "cases.json").read_text())
rows = []
canvas = Image.new("RGB", (1220, 880), "#eef1f5")
labels = ImageDraw.Draw(canvas)
masks = Image.new("RGB", (1220, 520), "#eef1f5")
mask_labels = ImageDraw.Draw(masks)

with TemporaryDirectory() as tmp:
    for number, variant in enumerate(variants):
        for column, (kind, suffix) in enumerate((("pdf", "pdf"), ("photo", "png"))):
            exported = run / f"{variant}-auto.{suffix}"
            check = subprocess.check_output(
                [python, "-B", fixtures / "check-ocr-challenge.py", variant, kind, exported],
                text=True, env=environment,
            )
            verdict = json.loads(check)
            rows.append({
                "variant": variant, "kind": kind, **verdict,
                "sha256": hashlib.sha256(exported.read_bytes()).hexdigest(),
            })
            if verdict["passed"]:
                shutil.copy2(exported, destination / exported.name)
            view = exported
            if kind == "pdf":
                prefix = Path(tmp) / variant
                subprocess.run(["pdftoppm", "-r", "180", "-png", "-singlefile", exported, prefix], check=True)
                view = prefix.with_suffix(".png")
            with Image.open(truth / f"{variant}-{kind}-defect.png") as mask:
                a = mask.getbbox()
            with Image.open(truth / f"{variant}-{kind}-status.png") as mask:
                b = mask.getbbox()
            area = (min(a[0], b[0]) - 14, min(a[1], b[1]) - 14,
                    max(a[2], b[2]) + 14, max(a[3], b[3]) + 14)
            with Image.open(view) as page:
                rendered = page.convert("RGB")
            control = rendered.crop(area)
            control.thumbnail((593, 180))
            x, y = column * 610, number * 220
            labels.text((x + 8, y + 10), f"{variant} / {suffix.upper()}", fill="#18263b")
            canvas.paste(control, (x + 8, y + 35))
            if verdict["passed"]:
                with Image.open(truth / f"{variant}-{kind}-email.png") as glyphs:
                    left, top, right, bottom = glyphs.getbbox()
                label_path = truth / f"{variant}-{kind}-label.png"
                if verdict.get("labelPreservation") is not None:
                    with Image.open(label_path) as label:
                        lx, ly, rx, ry = label.getbbox()
                    left, top, right, bottom = min(left, lx), min(top, ly), max(right, rx), max(bottom, ry)
                email = rendered.crop((left - 14, top - 14, right + 14, bottom + 14))
                email.thumbnail((593, 92))
                y = number * 130
                mask_labels.text((x + 8, y + 10), f"{variant} / {suffix.upper()}", fill="#18263b")
                masks.paste(email, (x + 8, y + 35))
canvas.save(destination / "control-text.png")
masks.save(destination / "email-masks.png")
(destination / "Проверки.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
for row in rows:
    print(json.dumps(row))
