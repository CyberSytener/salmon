"""Additive proposals. Normalized displayed coordinates only."""

import re

WORD = r"[a-zæøå][a-zæøå'’.-]+"
HOUSE = r"\d{1,5}[a-z]?(?:[-/]\d{1,4})?"
ROAD = r"(?:street|st\.?|road|rd\.?|avenue|ave\.?|drive|lane|boulevard|blvd|way|court|place|close|terrace|grove|hill|park|square|gate|vei|veg)"
NAME = rf"(?:(?:{WORD} ){{1,4}}{ROAD}|{WORD}(?:veien|vegen|gata|gaten|plassen|vegen|bakken|stien|allé))"
LABEL = re.compile(
    r"^(?:(?:billing|shipping|delivery|service|postal) )?(?:address|location|adresse|postadresse|forretningsadresse|leveringssted)\s*[:.]?$",
    re.I,
)
STREET = re.compile(
    rf"^(?:(?:{HOUSE} {NAME}|{NAME} {HOUSE})(?:,? (?:apt\.?|unit|flat|suite|leil\.?) ?[\w-]+)?|(?:p\.?\s*o\.? box|postboks) \d{{1,6}})(?:,? (?:\d{{4,5}} )?{WORD}(?: {WORD}){{0,2}}(?: \d{{4,5}})?)?$",
    re.I,
)
POST = re.compile(
    rf"^(?:\d{{4,5}} {WORD}(?: {WORD})?|{WORD}(?: {WORD})?,? [a-z]{{2}} \d{{5}})$", re.I
)


def address(text, context=False):
    label, sep, value = text.partition(":")
    value = " ".join((value if sep else label).split())
    if any(ch in value for ch in ("@", "$", "€", ":")) or "www." in value.lower():
        return False
    return bool(
        STREET.fullmatch(value)
        or (
            context and sep and LABEL.fullmatch(label.strip()) and POST.fullmatch(value)
        )
    )


def proposals(lines, geometry=True, context=True):
    prior = None
    out = []
    for s, spans in lines.values():
        if not spans:
            continue
        start = s.index(":") + 1 if ":" in s else 0
        bs = [b for a, z, b in spans if z > start]
        if not bs:
            bs = [b for a, z, b in spans]
        box = tuple(fn(b[k] for b in bs) for k, fn in enumerate([min, min, max, max]))
        direct = address(s, context)
        adjacent = False
        if prior and geometry:
            prev, old = prior
            adjacent = bool(
                prev
                and POST.fullmatch(s.strip())
                and abs(box[0] - old[0]) < 0.06
                and -0.002 <= box[1] - old[3] < 0.04
            )
        if direct or adjacent:
            a, b, c, d = box
            out.append(
                dict(
                    page=0,
                    kind="address",
                    box=[
                        max(0, a - 0.003),
                        max(0, b - 0.003),
                        min(1, c + 0.003),
                        min(1, d + 0.003),
                    ],
                )
            )
        prior = (direct or bool(LABEL.fullmatch(s.strip())), box)
    return out
