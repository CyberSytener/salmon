from common04 import *
from dataclasses import replace
from fields import rect
from choose import overlap
import re, math, evidence_contract as ec

categories = {
    k: v
    for v, labels in {
        "name": "FULLNAME",
        "contact": "EMAIL TELEPHONENUM",
        "address": "STREET CITY ZIPCODE BUILDINGNUM PROVINCE",
        "financial": "AMOUNT IBAN CREDITCARDNUMBER",
        "identifier": "CF DOCID ID_DOC CATASTO TARGA PIVA",
        "other": "AGE GENDER DATE TIME ORG",
    }.items()
    for k in labels.split()
}
private = re.compile(
    r"\b(årslønn?|lønn?|salary|fortrolig|fortruleg|confidential|settlement|oppgjør|oppgjer|fødselsdato|fødd|date of birth|private person|privatperson)\b"
)
public = re.compile(
    r"\b(offentlig gebyr|offentleg gebyr|public fee|publisert fakturatotal|publisert fakturasum|published invoice total|innleveringsfrist|leveringsfrist|filing deadline|offentlig virksomhet|offentleg verksemd|public company)\b"
)
formats = {
    "AMOUNT": r"(?:offentlig gebyr|offentleg gebyr|public fee|publisert fakturatotal|publisert fakturasum|published invoice total) nok",
    "DATE": r"(?:innleveringsfrist|leveringsfrist|filing deadline)",
    "ORG": r"(?:offentlig virksomhet|offentleg verksemd|public company)",
}
values = {
    "AMOUNT": r"\d{1,7},\d{2}",
    "DATE": r"\d{2}\.\d{2}\.\d{4}",
    "ORG": r"[\w &.-]+ as",
}


def contextual(line, tag, a, b, score):
    l = line.casefold()
    pub = bool(public.search(l))
    priv = bool(private.search(l))
    if pub and priv:
        return "CONFLICT"
    if score < 0.8:
        return "UNCERTAIN"
    if tag in formats:
        if (
            pub
            and re.fullmatch(formats[tag] + r"(?::| -) ", line[:a].casefold())
            and b == len(line)
            and re.fullmatch(values[tag], line[a:b].casefold())
        ):
            return "PUBLIC"
        if priv and tag != "ORG" and re.fullmatch(values[tag], line[a:b]):
            return "MASK"
        return "UNCERTAIN"
    if pub:
        return "CONFLICT"
    if re.match(
        r"^(?:part|party|dato|date|beløp|amount|tariff|pris etter sats|fastsett pris|svar innen|svar innan|respond by)(?: -|:)",
        l,
    ):
        return "UNCERTAIN"
    return "MASK"


def project(doc, text, lines, pred):
    if "\n".join(x[0] for x in lines.values()) != text:
        raise ValueError("alignment")
    out = []
    for start, end, tag, score in pred:
        if tag not in categories or not (
            0 <= start < end <= len(text) and math.isfinite(score) and 0 <= score <= 1
        ):
            raise ValueError("span")
        a = start + len(text[start:end]) - len(text[start:end].lstrip())
        b = start + len(text[start:end].rstrip())
        if b <= a or "\n" in text[a:b]:
            raise ValueError("boundary")
        off = 0
        for row, (line, sp) in lines.items():
            if off <= a < b <= off + len(line):
                break
            off += len(line) + 1
        else:
            raise ValueError("line")
        box = rect(sp, a - off, b - off)
        if not box or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
            raise ValueError("geometry")
        e = ec.adapt_model_finding(
            dict(
                page=0,
                kind=categories[tag],
                box=box,
                span=(a, b),
                source="native",
                confidence=score,
            ),
            model_id="rizzo-pii",
            document_id=doc,
        )
        provenance = dict(
            e.provenance,
            revision=rev,
            git=gitsha,
            label=tag,
            rawSpan=[start, end],
            line=row,
            score="mean token softmax",
        )
        out.append(
            replace(
                e,
                detector_version="1.5.0",
                provenance=provenance,
                geometry_support=True,
                context_support=False,
            )
        )
    return out


def plan(base, extra, text, context):
    items = list(base)
    ignored = []
    for e in extra:
        a, b = e.text_span
        start = text.rfind("\n", 0, a) + 1
        line = text[start:].split("\n", 1)[0]
        state = (
            contextual(line, e.provenance["label"], a - start, b - start, e.confidence)
            if context
            else "MASK"
        )
        if state == "PUBLIC":
            if not any(
                overlap(e.bounding_box, h.bounding_box) > 0
                for h in base + extra
                if h is not e
            ):
                ignored.append(
                    ec.MaskDecision(
                        e.candidate_id,
                        "IGNORE",
                        reason_codes=["EXPLICIT_PUBLIC"],
                        supporting_evidence_ids=[e.candidate_id],
                    )
                )
                continue
            state = "CONFLICT"
        if state in ["CONFLICT", "UNCERTAIN"]:
            e = replace(
                e, review_only=True, ui_state="REVIEW_REQUIRED", conflict_flags=[state]
            )
        items.append(e)
    fixed = {h.bounding_box for h in base if h.mandatory or not h.review_only}
    masks = set(fixed)
    pending = []
    conflicts = 0
    for group in ec.merge_evidence(items):
        decision = group["decision"]
        boxes = {x.bounding_box for x in group["evidence"]}
        conflict = bool(group["conflictFlags"])
        if (
            decision.mandatory
            or decision.action == "MASK"
            or (not context and any(e in extra for e in group["evidence"]))
        ):
            masks.update(boxes)
        if context and (decision.action == "REVIEW" or conflict):
            pending.append(boxes)
            conflicts += int(
                "CONFLICT" in group["conflictFlags"]
                or "CATEGORY_CONFLICT" in group["conflictFlags"]
            )
        elif not context and any(x.review_only for x in group["evidence"] if x in base):
            pending.append(boxes)
    assert fixed <= masks
    return masks, pending, conflicts, len(ignored)


def boundary_review(doc, lines, extra):
    # Only expand the review region, never the model evidence or a public exemption.
    off = 0
    for line, sp in lines.values():
        label = re.match(r"(?i)^(?:recipient|mottaker|mottakar)(?:: | - )", line)
        left = label.end() if label else 0
        value = line[left:]
        if re.fullmatch(r"[^\W\d_]+(?:[- ][^\W\d_]+){1,5}", value):
            pieces = [
                e
                for e in extra
                if off + left <= e.text_span[0] < off + len(line)
                and e.category == "name"
            ]
            if (label or pieces) and not any(
                e.text_span == (off + left, off + len(line)) for e in pieces
            ):
                box = rect(sp, left, len(line))
                if not box:
                    raise ValueError("missing geometry")
                yield ec.adapt_spatial_finding(
                    dict(
                        page=0,
                        box=box,
                        span=(off + left, off + len(line)),
                        kind="name",
                        reviewOnly=True,
                        conflictFlags=["INCOMPLETE_NAME"],
                    ),
                    document_id=doc,
                )
        off += len(line) + 1
