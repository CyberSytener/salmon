"""Offline routing by OCR evidence, without access to test labels or filenames."""

import re
from statistics import median

LABELS = {
    "forretningsadresse",
    "telefon",
    "mobil",
    "e-postadresse",
    "navn",
    "næringskode",
    "antall ansatte",
}


def labels(fields):
    return {
        s.partition(":")[0].strip().casefold() for s, _ in fields if ":" in s
    } & LABELS


def anchors(fields):
    result = {}
    for s, (x, y, u, v) in fields:
        token = re.match(r"[a-z]{4,}", s.casefold())
        if token and y < 0.18:
            result.setdefault(token[0], (x, y))
    return result


def fit(samples):
    points = [anchors(fields) for fields, targets in samples]
    common = set.intersection(*map(set, points))
    stable = {}
    for key in sorted(common):
        xy = [p[key] for p in points]
        if all(max(axis) - min(axis) < 0.01 for axis in zip(*xy)):
            stable[key] = tuple(map(median, zip(*xy)))
    if len(stable) < 3:
        raise ValueError("Unstable layout")
    regions = []
    for group in zip(*(targets for fields, targets in samples), strict=True):
        words = [b for target in group for b in target]
        regions.append(
            [
                min(b[0] for b in words) - 14,
                min(b[1] for b in words) - 3,
                max(b[2] for b in words) + 6,
                max(b[3] for b in words) + 3,
            ]
        )
    return stable, regions


def route(fields, profile, width, height):
    stable, regions = profile
    observed = anchors(fields)
    matches = [
        (x, y)
        for key, (x, y) in stable.items()
        if any(
            (key == token or (len(key) >= 6 and key[1:] == token))
            and max(abs(x - ox), abs(y - oy)) < 0.009
            for token, (ox, oy) in observed.items()
        )
    ]
    invoice = (
        abs(width - 612) < 1
        and abs(height - 792) < 1
        and len(matches) >= 3
        and max(x for x, y in matches) - min(x for x, y in matches) > 0.5
        and max(y for x, y in matches) - min(y for x, y in matches) > 0.08
    )
    keys = labels(fields)
    registry = (
        len(keys) >= 3
        and "forretningsadresse" in keys
        and bool(keys & {"næringskode", "antall ansatte"})
    )
    if registry and not invoice:
        return "registry", []
    if invoice and not registry:
        return "invoice", [
            [a / width, b / height, u / width, v / height] for a, b, u, v in regions
        ]
    return "default", []


def masks(fields, rules, profile, width, height, predictions, automatic=True):
    mode, extra = (
        route(fields, profile, width, height) if automatic else ("default", [])
    )
    boxes = list(rules) + extra
    for s, box in fields:
        adapter = "registry" if mode == "registry" and labels([(s, box)]) else "default"
        if predictions[adapter][s]:
            boxes.append(box)
    return mode, boxes
