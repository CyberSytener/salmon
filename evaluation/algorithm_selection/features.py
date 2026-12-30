"""No file, group, target, or literal text in the returned vectors."""

import re
from collections import Counter
from statistics import mean


def region(s):
    label, sep, value = s.partition(":")
    return dict(
        label=int(bool(sep)),
        digits=sum(c.isdigit() for c in s),
        identifier=int(bool(re.search(r"\b(?=[\w/-]*\d)[A-Z\d/-]{5,}\b", s))),
        cyr=int(bool(re.search("[а-яё]", s.lower()))),
        no=int(
            bool(
                re.search(
                    r"[æøå]|\b(kunde|offentlig|neste|ikkje|eg|leveringssted|identitetsnummer)\b",
                    s.lower(),
                )
            )
        ),
        en=int(
            bool(
                re.search(r"\b(client|public|next|identity|service|reach)\b", s.lower())
            )
        ),
        noise=sum(c == "�" or not c.isprintable() for c in s) / max(len(s), 1),
    )


def page(strings, boxes=(), layer=True, conflicts=0):
    rows = [region(s) for s in strings]
    left = Counter(round(b[0], 2) for b in boxes)
    tops = Counter(round(b[1], 2) for b in boxes)
    shapes = Counter(
        re.sub(r"\d+", "#", s.partition(":")[0].casefold()) for s in strings if ":" in s
    )
    return dict(
        (
            {k: mean(r[k] for r in rows) for k in region("")}
            if rows
            else {k: 0 for k in region("")}
        ),
        lines=len(rows),
        layer=int(layer),
        density=sum(map(len, strings)),
        repeat=sum(v - 1 for v in shapes.values()),
        columns=sum(n >= 2 for n in left.values()),
        grid=sum(n >= 2 for n in tops.values()),
        height=sum(b[3] - b[1] for b in boxes) / max(len(boxes), 1),
        adjacent=sum(
            0 <= b[1] - a[3] < 0.04 and abs(a[0] - b[0]) < 0.035
            for a, b in zip(boxes, boxes[1:])
        ),
        conflicts=conflicts,
    )


def document(pages):
    return {k: mean(p[k] for p in pages) for k in pages[0]} | {
        "pages": len(pages),
        "mixed": int(len({p["layer"] for p in pages}) > 1),
    }
