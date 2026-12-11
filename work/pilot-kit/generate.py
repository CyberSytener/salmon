"""Create matched fictional pilot inputs and independent checking coordinates."""

import json
import os
import subprocess
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin


ROOT = Path(__file__).resolve().parent
WINDOWS = ROOT.parent.parent / "outputs" / "Redactor Windows"
PILOT = WINDOWS / "Pilot"
FFMPEG = WINDOWS / "resources" / "ffmpeg" / "ffmpeg.exe"
ARIAL = Path(os.environ["WINDIR"]) / "Fonts" / "arial.ttf"
BOLD = ARIAL.with_name("arialbd.ttf")
VALUES = {
    "A": ("Марина Вельская", "ул. Тихих Сосен, 14", "marina.a@example.test", "service.a@example.test"),
    "B": ("Игорь Рябцев", "ул. Речных Фонарей, 27", "igor.b@example.test", "service.b@example.test"),
}
WIDTH, HEIGHT, COUNT = 960, 540, 36


def normalized(box, width=WIDTH, height=HEIGHT):
    return [value / dim for value, dim in zip(box, (width, height, width, height))]


def make_document(variant, destination):
    targets = []
    values = VALUES[variant]
    with pymupdf.open() as doc:
        for number in (0, 1):
            with pymupdf.open() as artwork:
                page = artwork.new_page(width=620, height=430)
                page.insert_font(fontname="Office", fontfile=str(ARIAL))
                page.insert_font(fontname="OfficeBold", fontfile=str(BOLD))
                page.draw_rect(pymupdf.Rect(36, 32, 584, 392), color=(0.74, 0.80, 0.86))
                page.draw_rect(pymupdf.Rect(36, 32, 584, 88), color=None, fill=(0.12, 0.20, 0.32))
                title = "Заявка на обслуживание" if number == 0 else "Скан заявки. Лист согласования"
                page.insert_text((52, 66), title, fontsize=20, fontname="OfficeBold", color=(1, 1, 1))
                rows = (
                    [(140, "Имя клиента", values[0]), (184, "Адрес объекта", values[1]),
                     (228, "Email клиента", values[2])]
                    if number == 0 else [(172, "Email для согласования", values[3])]
                )
                for y, label, value in rows:
                    page.insert_text((53, y), label, fontsize=13, fontname="Office", color=(0.22, 0.29, 0.40))
                    page.insert_text((226, y), value, fontsize=16, fontname="Office")
                    match = page.search_for(value)
                    if len(match) != 1:
                        raise RuntimeError(f"Missing printed test field on page {number + 1}")
                    targets.append({"page": number, "kind": "solid", "box": normalized(match[0], 620, 430)})
                page.draw_line((52, 268), (568, 268), color=(0.75, 0.80, 0.86))
                page.insert_text((52, 302), "Дефект — вибрация насоса", fontsize=16, fontname="Office")
                page.insert_text((52, 345), "Статус — ожидает ремонта", fontsize=16, fontname="Office")
                if number:
                    scan = doc.new_page(width=620, height=430)
                    scan.insert_image(scan.rect, pixmap=page.get_pixmap(dpi=160, colorspace=pymupdf.csRGB))
                else:
                    doc.insert_pdf(artwork)
        doc.set_metadata({"author": f"Pilot Synthetic {variant}"})
        doc.embfile_add("fixture-note.txt", b"Synthetic pilot document metadata check")
        doc.save(destination, deflate=True)
    return targets


def tiles(variant):
    index = int(variant == "B")
    with Image.open(ROOT / "portraits.png") as sheet:
        half = sheet.width // 2
        head = sheet.crop((index * half, 0, (index + 1) * half, sheet.height)).resize((220, 294))
    with Image.open(ROOT / "cars.png") as sheet:
        half = sheet.width // 2
        car = sheet.crop((index * half, 325, (index + 1) * half, 905)).resize((330, 300))
    return head.convert("RGB"), car.convert("RGB")


def make_media(variant, destination):
    head, car = tiles(variant)
    head_x, car_x = (103, 516) if variant == "A" else (624, 106)
    head_y, car_y = 92, 90
    font = ImageFont.truetype(str(ARIAL), 25)
    title = ImageFont.truetype(str(BOLD), 27)
    email = f"ticket.{variant.lower()}@example.test"

    def tableau(index, photo=False):
        shift = round(index * 0.85)
        head_delta, car_delta = (shift, -shift) if variant == "A" else (-shift, shift)
        hx, cx = (head_x, car_x) if photo else (head_x + head_delta, car_x + car_delta)
        frame = Image.new("RGB", (WIDTH, HEIGHT), "#e8eef4")
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, WIDTH, 66), fill="#1d2d46")
        draw.text((38, 17), "Фото осмотра" if photo else "Видео осмотра", font=title, fill="white")
        frame.paste(head, (hx, head_y))
        frame.paste(car, (cx, car_y))
        draw.rounded_rectangle((40, 414, 920, 513), radius=12, fill="white")
        draw.text((65, 430), "Статус — требуется осмотр", fill="#1d2d46", font=font)
        areas = [
            {"kind": "face", "box": normalized((hx + 63, head_y + 78, hx + 160, head_y + 169))},
            {"kind": "plate", "box": normalized((cx + 62, car_y + 176, cx + 273, car_y + 226))},
        ]
        if photo:
            x = 65 + draw.textlength("Email: ", font=font)
            draw.text((65, 469), "Email: " + email, fill="#172337", font=font)
            box = draw.textbbox((x, 469), email, font=font)
            areas.append({"kind": "solid", "box": normalized(box)})
        return frame, areas

    photo, photo_boxes = tableau(0, photo=True)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Author", f"Pilot Synthetic {variant}")
    photo.save(destination / "photo.png", pnginfo=metadata)

    command = [
        str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
        "-pixel_format", "rgb24", "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", "12", "-i", "pipe:0",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "3",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(destination / "video.mp4"),
    ]
    video_boxes = []
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for index in range(COUNT):
            frame, boxes = tableau(index)
            video_boxes.append(boxes)
            encoder.stdin.write(frame.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg could not generate the pilot fixture")
    return photo_boxes, video_boxes


def main():
    manifest = {}
    for variant in VALUES:
        destination = PILOT / "Cases" / variant
        destination.mkdir(parents=True, exist_ok=True)
        pdf = make_document(variant, destination / "document.pdf")
        photo, video = make_media(variant, destination)
        manifest[variant] = {"pdf": pdf, "photo": photo, "video": video}
    (ROOT / "targets.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
