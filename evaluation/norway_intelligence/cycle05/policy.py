from boundary import *
import re
from fields import rect
from choose import overlap

ec = old.ec
number = re.compile(
    r"(?<!\d)(?:\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,7},\d\d|\d{9,11})(?!\d)"
)
person = re.compile(
    r"\b[A-ZÆØÅÀ-Ö][a-zæøåà-ö]+(?:-[A-ZÆØÅ][a-zæøå]+)?(?: [A-ZÆØÅÀ-Ö][a-zæøåà-ö]+(?:-[A-ZÆØÅ][a-zæøå]+)?){1,3}\b"
)
private = re.compile(
    r"\b(?:lønn?|salary|oppgj\w*|net pay|stipend|godtgj\w*|bonus|compensation|føds\w*|fødd|født|born|birth|dob|confidential|privat\w*|intern\w*|kunde\w*|customer|client|konto\w*|account)\b",
    re.I,
)
published = re.compile(
    r"\b(?:publi\w*|offent\w*|åpent|ope|gebyr\w*|frist\w*|pris\w*|fee|tariff|rate|org\.?nr|listepris|forfall|deadline|høyring\w*)\b",
    re.I,
)
company = re.compile(r"\bAS\b")


def covered(b, masks):
    return any(overlap(b, m) > 0.99999 for m in masks)


def segments(lines):
    previous = ""
    for line, spans in lines.values():
        for m in list(number.finditer(line)) + list(person.finditer(line)):
            b = rect(spans, m.start(), m.end())
            if not b:
                raise ValueError("no geometry")
            yield line, previous, m, b
        previous = line


def policy(doc, lines, base, ev, scan):
    fixed = {e.bounding_box for e in base if e.mandatory or not e.review_only}
    masks = set(fixed)
    queued = []
    reasons = []

    def need(box, why):
        if not covered(box, fixed):
            queued.append({tuple(box)})
            reasons.append(why)

    for e in base:
        if e.review_only:
            need(e.bounding_box, "base")
    # Classify compact fields separately even when a model span joins two cells.
    # No input label can give authority to release or ignore a value.
    handled = set()
    for line, prev, m, b in segments(lines):
        subset = [e for e in ev if overlap(e.bounding_box, b) > 0.01]
        for e in subset:
            if covered(e.bounding_box, [b]):
                handled.add(e.candidate_id)
        if covered(b, fixed):
            continue
        isname = m.re is person
        # A salutation or role word is not part of the name.
        if (
            isname
            and re.match(r"(?i)^(hei|dear|fra|deltaker|navn) ", m[0])
            and len(m[0].split()) >= 3
        ):
            name_start = m.start() + m[0].index(" ") + 1
            row = next(
                sp
                for txt, sp in lines.values()
                if txt == line and any(overlap(x, b) > 0.1 for a, c, x in sp)
            )
            b = rect(row, name_start, m.end())

        left = line[: m.start()]
        right = line[m.end() :]
        # Stop at other numeric cells. Headers are context for review, never authority.
        before = number.split(left)[-1][-27:]
        after = number.split(right)[0][:18]
        current = before + " " + after
        header = prev if not before.strip(" |:/-") else ""
        risk = private.search(current)
        pub = published.search(current)
        certainty = any(
            e.confidence >= 0.8 and covered(b, [e.bounding_box]) for e in subset
        )
        if scan:
            need(b, "ocr")
            continue
        if not isname and len(m.group()) == 9 and m[0].isdigit():
            # Company and customer numbers can share shape. Neither label grants clearance.
            if (
                re.search(r"(?i)\b(?:kunde\w*|client|customer)\b", before)
                and not pub
                and certainty
            ):
                masks.add(tuple(b))
            else:
                need(b, "registration_or_reference")
            continue
        if isname:
            if company.search(line[m.end() : m.end() + 5]) or any(
                e.provenance["label"] == "ORG" for e in subset
            ):
                need(b, "organization")
            elif certainty and any(e.category == "name" for e in subset) and not pub:
                masks.add(tuple(b))
            else:
                need(b, "incomplete")
        elif pub or published.search(header):
            need(b, "conflict" if risk or private.search(header) else "no_authority")
        elif risk and certainty:
            masks.add(tuple(b))
        elif len(m.group()) == 11 and m.group().isdigit() and certainty and not header:
            masks.add(tuple(b))
        else:
            need(b, "missing_or_uncertain")
    for e in ev:
        b = e.bounding_box
        if e.candidate_id in handled or covered(b, fixed):
            continue
        line = lines[e.provenance["line"]][0]
        if (
            scan
            or e.confidence < 0.8
            or e.category in ("other", "financial", "identifier")
            or published.search(line)
        ):
            need(b, "context")
        else:
            masks.add(b)
    for h in old.boundary_review(doc, lines, ev):
        if not covered(h.bounding_box, masks):
            need(h.bounding_box, "name_boundary")
    # One group per identical rectangle. Keep conflicts even when suggestions overlap.
    unique = list({tuple(next(iter(q))): q for q in queued}.values())
    return masks, unique, reasons.count("conflict")


def count_decisions(lines, base, groups):
    # Common measurement for all arms. Do not count a choice already locked by baseline.
    fixed = {e.bounding_box for e in base if e.mandatory or not e.review_only}
    atoms = [tuple(b) for _, _, _, b in segments(lines)]
    choices = set()
    for group in groups:
        for region in group:
            if covered(region, fixed):
                continue
            fields = [b for b in atoms if overlap(b, region) > 0.05]
            choices.update(fields or [tuple(region)])
    return len(choices)
