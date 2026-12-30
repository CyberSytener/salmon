from pathlib import Path
import sys, math, time, re

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cycle_02"))
from acquire import server, pdf, rois, merge, scan, timed, forms
import numpy as np
from PIL import Image


def checked(box):
    x, y, u, v = box
    if not (0 <= x < u <= 1 and 0 <= y < v <= 1):
        raise ValueError("invalid projection")
    return box


def restore(box, turn):
    a, b, c, d = checked(box)
    return checked(
        [
            (a, b, c, d),
            (1 - d, a, 1 - b, c),
            (1 - c, 1 - d, 1 - a, 1 - b),
            (b, 1 - c, d, 1 - a),
        ][turn]
    )


def crop(p, box, dpi, lang):
    x, y, u, v = checked(box)
    w, h = p.rect.width, p.rect.height
    if dpi not in (240, 300) or max((u - x) * w, (v - y) * h) * dpi / 72 > 2998:
        raise ValueError("crop limit")
    pix = p.get_pixmap(
        clip=pdf.Rect(x * w, y * h, u * w, v * h), dpi=dpi, colorspace=pdf.csGRAY
    )
    turn = p.rotation // 90
    im = Image.fromarray(
        np.rot90(
            np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width), turn
        )
    )
    with pdf.open() as doc:
        q = doc.new_page(width=im.width * 72 / dpi, height=im.height * 72 / dpi)
        q.insert_image(q.rect, stream=server.media.as_png(im))
        ev, ctx = timed(q, dpi, area=(u - x) * (v - y))
        with ctx:
            lines, failed = server.page_lines(q, language=lang)
        if failed:
            raise ValueError("ocr failure")
        found = scan(lines, {"raster_text": True, "page_aspect": im.height / im.width})
        for item in found:
            b = restore(item["box"], turn)
            item["box"] = checked(
                [
                    (b[i] * (pix.width, pix.height)[i % 2] + (pix.x, pix.y)[i % 2])
                    * 72
                    / dpi
                    / (w, h)[i % 2]
                    for i in range(4)
                ]
            )
        return found, ev


def recover(p, lines, mandatory, dpi=300, priority=True, lang="eng", budget_ms=1800):
    start = time.perf_counter()
    if p.rotation:
        return list(mandatory), [dict(reason="rotated_review", ms=0, review=True)]
    rank = lambda a: int(not re.search("phone|telephone|fax", a[1][0], re.I))
    ordered = dict(sorted(lines.items(), key=rank)) if priority else lines
    boxes = list(dict.fromkeys(rois(ordered)))[:3]
    events = []
    out = list(mandatory)
    for b in boxes:
        t = time.perf_counter()
        entry = dict(
            reason="label_or_broken_digits", dpi=dpi, language=lang, review=False
        )
        if (t - start) * 1000 > budget_ms:
            events.append(dict(reason="budget", review=True, ms=0))
            break
        try:
            extra, ev = crop(p, b, dpi, lang)
            entry.update(calls=len(ev), ocr_ms=sum(e["ms"] for e in ev))
            for m in extra:
                if tuple(m["box"]) not in {tuple(x["box"]) for x in out}:
                    out.append(m)
            if any(q < 0.001 or q > 0.999 for q in b):
                entry["review"] = True
        except (
            ValueError,
            RuntimeError,
            ArithmeticError,
            OSError,
            IndexError,
            AssertionError,
        ):
            entry["review"] = True
        events.append(dict(entry, ms=(time.perf_counter() - t) * 1000))
    return out, events
