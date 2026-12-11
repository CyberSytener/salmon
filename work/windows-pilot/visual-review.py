"""Render the reviewed copies and extract three frames per video for inspection."""
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

results = Path(sys.argv[1]).resolve()
mode = sys.argv[2] if len(sys.argv) > 2 else "reviewed"
ffmpeg = Path(__file__).resolve().parents[2] / "outputs/Redactor Windows/resources/ffmpeg/ffmpeg.exe"


def sheet(images, name, columns):
    width, height = 610, 453
    canvas = Image.new("RGB", (width * columns, height * ((len(images) + columns - 1) // columns)), "#edf0f5")
    draw = ImageDraw.Draw(canvas)
    for index, (label, image) in enumerate(images):
        x, y = index % columns * width, index // columns * height
        with Image.open(image) as source:
            page = source.convert("RGB")
        page.thumbnail((width - 20, height - 34))
        draw.text((x + 10, y + 7), label, fill="#122138")
        canvas.paste(page, (x + 10, y + 26))
    canvas.save(results / name)


with TemporaryDirectory() as tmp:
    scratch = Path(tmp)
    pdfs, photos, video = [], [], []
    for variant in ("A", "B"):
        tag = f"{variant}-{mode}"
        prefix = scratch / tag
        subprocess.run(["pdftoppm", "-r", "80", "-png", str(results / f"{tag}.pdf"), str(prefix)], check=True)
        for number in (1, 2):
            pdfs.append((f"{variant} / PDF / page {number}", scratch / f"{tag}-{number}.png"))
        photos.append((f"{variant} / PNG", results / f"{tag}.png"))
        for index in (0, 17, 35):
            frame = scratch / f"{variant}-frame-{index}.png"
            subprocess.run([
                str(ffmpeg), "-hide_banner", "-loglevel", "error", "-i", str(results / f"{tag}.mp4"),
                "-vf", f"select=eq(n\\,{index})", "-frames:v", "1", str(frame),
            ], check=True)
            video.append((f"{variant} / MP4 / frame {index + 1}", frame))
    sheet(pdfs, "checked-pdf.png", 2)
    sheet(photos, "checked-photos.png", 2)
    sheet(video, "checked-video.png", 2)
