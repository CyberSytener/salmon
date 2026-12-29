"""Review suggestions for a local group of explicitly labelled quasi-identifiers."""

import re
from datetime import date

LABELS = {
    "birth": (
        "birth year",
        "year of birth",
        "fødselsår",
        "fodselsar",
        "fødselsar",
        "fodselsår",
        "fødeår",
        "год рождения",
        "рік народження",
    ),
    "age": ("age", "alder", "возраст", "вік"),
    "role": (
        "role",
        "position",
        "job title",
        "rolle",
        "stilling",
        "должность",
        "роль",
        "посада",
    ),
    "place": (
        "municipality",
        "kommune",
        "муниципалитет",
        "громада",
        "city",
        "by",
        "город",
        "місто",
    ),
    "unit": ("department", "avdeling", "отдел", "подразделение", "відділ", "підрозділ"),
    "org": ("employer", "arbeidsgiver", "работодатель", "роботодавець"),
}
KEYS = {label: kind for kind, labels in LABELS.items() for label in labels}
DESCRIPTIONS = {
    "birth": "год рождения",
    "age": "возраст",
    "place": "муниципалитет или город",
    "unit": "подразделение",
    "org": "работодатель",
}
FIELD = re.compile(r"\s*([^:=;|]{1,32}?)\s*[:=]\s*([^;|]{1,96}?)\s*")
MISSING = {"unknown", "none", "n/a", "ukjent", "нет", "неизвестно", "невідомо", "немає"}


def parse(line):
    text, spans = line
    parts = []
    for segment in re.finditer(r"[^;|]+", text):
        match = FIELD.fullmatch(segment[0])
        if not match:
            return []
        kind = KEYS.get(" ".join(match[1].casefold().split()))
        value = match[2]
        if not kind or value.casefold() in MISSING:
            return []
        if kind == "birth":
            if (
                not re.fullmatch(r"[0-9]{4}", value)
                or not 1900 <= int(value) <= date.today().year
            ):
                return []
        elif kind == "age":
            age = re.fullmatch(
                r"([1-9][0-9]{0,2})(?:\s+(?:years?|år|лет|год|года|років|роки|рік))?",
                value,
                re.I,
            )
            if not age or int(age[1]) > 120:
                return []
        elif sum(c.isalpha() for c in value) < 2:
            return []
        start = segment.start() + match.start(2)
        parts.append((kind, line, start, start + len(value)))
    return parts


def suggestions(lines):
    # A complete row or three adjacent aligned lines. Never bridge a heading,
    # a repeated attribute, a wide gap or a second column.
    pending = []
    previous = None
    for line in lines.values():
        parts = parse(line)
        if not parts or not line[1]:
            pending = []
            continue
        if len(parts) == 1:
            x = min(box[0] for _, _, box in line[1])
            y = min(box[1] for _, _, box in line[1])
            bottom = max(box[3] for _, _, box in line[1])
            if pending:
                px, py, pb = previous
                if abs(px - x) > 0.035 or not py < y <= pb + min(0.04, 2 * (pb - py)):
                    pending = []
            previous = (x, y, bottom)
            if any(p[0] == parts[0][0] for p in pending):
                pending = []
            pending.extend(parts)
            if len(pending) < 3:
                continue
            parts = pending
        pending = []
        fields = {p[0]: p for p in parts}
        ages = fields.keys() & {"birth", "age"}
        contexts = fields.keys() & {"unit", "place", "org"}
        if (
            len(fields) != len(parts)
            or "role" not in fields
            or len(ages) != 1
            or not contexts
        ):
            continue
        age = ages.pop()
        _, target, start, end = fields[age]
        reason = " + ".join(
            [DESCRIPTIONS[age], "роль"] + [DESCRIPTIONS[k] for k in sorted(contexts)]
        )
        yield target, start, end, reason


def retry_norwegian(lines):
    """A second OCR pass is useful only when a Norwegian age field lacks a group."""
    anchors = 0
    for text, spans in lines.values():
        key = re.split(r"[:=]", text, 1)[0].casefold().strip()
        if key in {
            "fødselsår",
            "fødselsar",
            "fodselsår",
            "fodselsar",
            "fødeår",
            "alder",
        }:
            anchors += 1
    return anchors > 0 and anchors > sum(1 for _ in suggestions(lines))
