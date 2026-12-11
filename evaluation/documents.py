"""Create a held-out collection of 1,000 fictitious one-page PDFs and entity labels."""
import argparse
import io
import json
import os
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageEnhance, ImageFilter

FONT = Path(os.environ["WINDIR"]) / "Fonts/arial.ttf"
FIRST = (
    "Evelyn Imogen Rowan Silas Astrid Viggo Olav Ingrid",
    "Анна Ирина Мария Павел Алексей Ольга Евгений Сергей",
)
LAST = (
    "Kestrel Ashwood Linden Sunward Stormvik Liheim Brevik Bergset",
    "Ясенева Зорина Лучина Мелов Волнин Соколова Синицын Полянский",
)
FIELDS = (
    ("Client", "Service location", "Reach via", "Identity ref"),
    ("Владелец", "Место доставки", "Обратная связь", "Документ клиента"),
    ("Kunde", "Leveringssted", "Kontakt", "Identitetsnummer"),
)
HEADINGS = (
    ("Maintenance receipt", "Intake note", "Onsite instructions", "Delivery slip", "Customer change request"),
    ("Квитанция обслуживания", "Карточка обращения", "Памятка монтажника", "Лист доставки", "Заявление клиента"),
    ("Vedlikeholdskvittering", "Registreringsnotat", "Serviceinstruks", "Leveringskvittering", "Endringsmelding"),
)
CONTROL = (
    ("Status: awaiting inspection", "Public route: Maple Signal", "Manual: CH-204", "Next review: 14 days"),
    ("Статус: ожидает проверки", "Публичный маршрут: Маяк", "Инструкция: CH-204", "Следующая проверка: 14 дней"),
    ("Status: venter på kontroll", "Offentlig rute: Fyrlys", "Håndbok: CH-204", "Neste kontroll: 14 dager"),
)
KINDS = ("name", "address", "contact", "identifier")


def make_document(i, folder, font):
    rng = random.Random(491702 + i)
    locale = i % 3
    family = (i // 3) % 5
    scan = i % 5 == 0
    name_index = int(locale == 1)
    first = rng.choice(FIRST[name_index].split())
    last = rng.choice(LAST[name_index].split())
    street = (
        rng.choice(("Cobalt Terrace", "Fernspur Lane", "Quartz Court")) + f" {i % 94 + 2}",
        rng.choice(("ул. Акварельная", "пер. Кленовый", "ул. Мостовая")) + f", д. {i % 94 + 2}",
        rng.choice(("Fjellglimtveien", "Kvartsstien", "Sildregata")) + f" {i % 94 + 2}",
    )[locale]
    if i % 4 < 2:
        contact = f"sample-{i:04d}.{last.lower().encode('ascii', 'ignore').decode() or 'inbox'}@cobalt.invalid"
    else:
        area = 200 + i // 100
        suffix = 100 + i % 100
        contact = f"+1 {area} 555 {suffix:04d}" if i % 4 == 2 else f"({area}) 555-{suffix:04d}"
    values = (f"{first} {last}", street, contact, f"XY{(i * 1847 + 28513):07d}")
    rows = [HEADINGS[locale][family], CONTROL[locale][family % 4] + f" / {10000 + i}", ""]
    entities = []
    order = list(range(len(KINDS)))
    rng.shuffle(order)
    selected = [] if i % 13 == 0 else [k for k in order if rng.random() < .75] or order[:1]
    size = (9, 10, 11, 12, 10)[family]
    width, height = 420, 340
    x = 27 + family * 5
    step = 22 + family % 3
    style = family % 3
    with pymupdf.open() as doc:
        page = doc.new_page(width=width, height=height)
        page.insert_font(fontname="EvalArial", fontfile=str(FONT))
        for k in selected:
            label = FIELDS[locale][k]
            value = values[k]
            if style == 2:
                rows.append(label)
                prefix, tail = "    ", ""
            elif style == 1:
                prefix, tail = label + "    ", "   /   " + CONTROL[locale][0].split(":")[0]
            else:
                prefix, tail = label + ": ", ""
            line = len(rows)
            y = 35 + line * step
            left = x + font.text_length(prefix, fontsize=size)
            right = left + font.text_length(value, fontsize=size)
            entities.append({"kind": KINDS[k], "text": value,
                             "box": [left / width, (y - size) / height, right / width, (y + 3) / height]})
            rows.append(prefix + value + tail)
        rows += [CONTROL[locale][(family + 1) % 4]]
        shade = .37 if scan and i % 2 else .09
        for line, value in enumerate(rows):
            page.insert_text((x, 35 + line * step), value, fontsize=size, fontname="EvalArial",
                             color=(shade, shade, shade))
        filename = f"case-{i:04d}.pdf"
        target = folder / filename
        if scan:
            pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csGRAY)
            frame = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            frame = frame.rotate((-2, -1, 0, 1, 2)[(i // 5) % 5], resample=Image.Resampling.BICUBIC,
                                 fillcolor=255)
            if i % 2:
                frame = ImageEnhance.Contrast(frame).enhance(.56).filter(ImageFilter.GaussianBlur(.45))
            image = io.BytesIO()
            frame.save(image, format="JPEG", quality=68)
            with pymupdf.open() as flat:
                canvas = flat.new_page(width=width, height=height)
                canvas.insert_image(canvas.rect, stream=image.getvalue())
                flat.save(target, deflate=True)
        else:
            doc.subset_fonts()
            doc.save(target, deflate=True)
    return {"id": filename[:-4], "file": "pdf/" + filename, "language": ("en", "ru", "nb")[locale],
            "family": family, "format": "scan" if scan else "text", "lines": rows, "entities": entities}


def generate(root):
    folder = root / "pdf"
    folder.mkdir(parents=True, exist_ok=False)
    font = pymupdf.Font(fontfile=str(FONT))
    with (root / "truth.jsonl").open("x", encoding="utf-8") as stream:
        for i in range(1000):
            stream.write(json.dumps(make_document(i, folder, font), ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    generate(parser.parse_args().output)
