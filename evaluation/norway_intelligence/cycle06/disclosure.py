"""Local evaluation only. No transport, approval of exports or policy persistence."""

from common06 import *
from ledger import ISSUERS, ORDERS
from dataclasses import dataclass
from collections import Counter
from fields import rect
from choose import overlap
import evidence_contract as ec


@dataclass(frozen=True)
class Context:
    workspace: str
    doc: str
    revision: str
    layout: str
    purpose: str
    audience: str
    channel: str
    version: int
    policy: str


@dataclass(frozen=True)
class Occurrence:
    page: int
    row: int
    start: int
    end: int
    box: tuple
    value_digest: str


@dataclass(frozen=True)
class Order:
    issuer: str
    role: str
    context: Context
    target: Occurrence
    action: str


def fields(lines):
    offset = 0
    result = []
    for j, (line, words) in enumerate(lines.values()):
        if line.count(" | ") != 1:
            raise ValueError("ambiguous field")
        first = line.index(" | ") + 3
        value = line[first:]
        box = rect(words, first, len(line))
        if (
            not value.strip()
            or value != value.strip()
            or not box
            or any(a < first < b for a, b, _ in words)
        ):
            raise ValueError("bad field")
        result.append(
            Occurrence(
                0, j, offset + first, offset + len(line), tuple(box), fingerprint(value)
            )
        )
        offset += len(line) + 1
    if not result or any(
        overlap(a.box, b.box) > 0 for a in result for b in result if a != b
    ):
        raise ValueError("ambiguous geometry")
    return result


def snapshot(doc, path, lines, policy):
    return Context(
        "fictional-office",
        doc,
        digest(path),
        fingerprint(list(lines.items())),
        "case-summary",
        "external-auditor",
        "pdf",
        6,
        policy,
    )


def bind_ledger(doc, path, lines):
    # The local fixture ledger is the sole authority. It is not a document attachment.
    anchors = read(here / "anchors.json")
    if any(digest(here / k) != h for k, h in anchors.items()):
        raise ValueError("changed frozen inputs")
    frozen = read(here / "sources.json")[doc]
    ctx = snapshot(doc, path, lines, fingerprint(anchors))
    if (ctx.revision, ctx.layout) != (frozen["pdf"], frozen["layout"]):
        raise ValueError("stale input")
    slots = fields(lines)
    trusted = []
    for actor, op, j, value in ORDERS[doc]:
        field = slots[j]
        if actor not in ISSUERS or field.value_digest != fingerprint(value):
            raise ValueError("invalid local selection")
        trusted.append(Order(actor, ISSUERS[actor], ctx, field, op))
    if len(set(x.target for x in trusted)) != len(trusted):
        raise ValueError("duplicate ledger entry")
    return ctx, tuple(trusted)


def validate(orders, trusted, ctx, slots):
    # Atomic rejection of a tainted submission. A lock conflict is handled separately.
    if type(orders) != tuple or not orders:
        return {}, "MISSING"
    if any(
        type(o) != Order or type(o.context) != Context or type(o.target) != Occurrence
        for o in orders
    ):
        return {}, "MALFORMED"
    if any(
        type(o.target.row) != int
        or type(o.target.page) != int
        or type(o.target.start) != int
        or type(o.target.end) != int
        or type(o.context.version) != int
        or type(o.target.box) != tuple
        or any(type(x) != float for x in o.target.box)
        for o in orders
    ):
        return {}, "MALFORMED"
    if any(o.context != ctx or o.target not in slots for o in orders):
        return {}, "BINDING"
    if len({o.target for o in orders}) != len(orders):
        return {}, "CONFLICT"
    if any(
        o.action not in ("KEEP", "MASK", "REVIEW") or o not in trusted for o in orders
    ):
        return {}, "UNTRUSTED"
    return {o.target: o for o in orders}, ""


def contained(a, b):
    return b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]


def decide(ctx, slots, orders, trusted, base, ev, suggested, queue):
    accepted, reject = validate(orders, trusted, ctx, slots)
    fixed = {h.bounding_box for h in base if h.mandatory or not h.review_only}
    mandatory = {h.bounding_box for h in base if h.mandatory}
    masks = set(suggested) | fixed
    pending = set().union(*queue)
    decisions = []
    for slot in slots:
        o = accepted.get(slot)
        touched = lambda b: overlap(slot.box, b) > 0
        locked = any(map(touched, fixed))
        must = any(map(touched, mandatory))
        hits = [h for h in base + ev if touched(h.bounding_box)]
        q = any(map(touched, pending))
        fully = any(contained(slot.box, b) for b in masks)
        inference = "uncertain" if q or not fully else "protect"
        conflict = ""
        if o and o.action == "KEEP" and locked:
            conflict = "LOCKED"
        elif (
            o
            and o.action == "KEEP"
            and any(touched(b) and not contained(b, slot.box) for b in masks | pending)
        ):
            conflict = "CROSSING"
        if o and o.action == "KEEP" and not conflict:
            action = "IGNORE"
            masks = {b for b in masks if not touched(b)}
            pending = {b for b in pending if not touched(b)}
        elif o and o.action == "MASK":
            action = "MASK"
            masks.add(slot.box)
            pending = {b for b in pending if not contained(b, slot.box)}
        elif any(contained(slot.box, b) for b in fixed):
            action = "MASK"
        elif q or not fully or conflict or (o and o.action == "REVIEW"):
            action = "REVIEW"
            pending.add(slot.box)
        else:
            action = "MASK"
        cid = ec.make_candidate_id(
            "review:" + ctx.doc, slot.page, slot.box, (slot.start, slot.end), "field"
        )
        decision = ec.MaskDecision(
            cid,
            action,
            mandatory=must,
            policy_version=ctx.version,
            reason_codes=[conflict or reject or (o.action if o else "DEFAULT")],
            supporting_evidence_ids=[h.candidate_id for h in hits],
        )
        decisions.append(
            dict(
                target=slot,
                inferred=inference,
                locked=locked,
                conflict=conflict,
                order=o,
                decision=decision,
            )
        )
    if not fixed <= masks:
        raise ValueError("lost baseline")
    for item in decisions:
        if item["decision"].action == "IGNORE" and (
            not item["order"]
            or item["order"].action != "KEEP"
            or any(overlap(item["target"].box, b) > 0 for b in masks | pending)
        ):
            raise ValueError("ambiguous keep")
    return dict(
        masks=masks,
        pending=pending,
        decisions=decisions,
        rejected=reject,
        release=False,
    )


def display_groups(slots, aliases=(), separate=()):
    # View only. Never passed to validate or decide.
    groups = {}
    for s in slots:
        k = next(
            (("alias", j) for j, rows in enumerate(aliases) if s.row in rows),
            s.value_digest,
        )
        groups.setdefault(("solo", s.row) if s.row in separate else k, []).append(s.row)
    return list(groups.values())


def process(doc, path, lines, d, orders, scope):
    from run import base_hits, policy

    fixed = set()
    try:
        base = base_hits(doc, lines, False)
        fixed = {h.bounding_box for h in base if h.mandatory or not h.review_only}
        ctx, trusted = bind_ledger(doc, path, lines)
        if (ctx.workspace, ctx.purpose, ctx.audience, ctx.channel) != scope:
            raise ValueError("wrong runtime scope")
        if d["source"] != ctx.revision or d["layout"] != ctx.layout:
            raise ValueError("stale evidence")
        text = "\n".join(l for l, sp in lines.values())
        ev, _ = normalize(doc, text, lines, d["pred"])
        masks, queue, _ = policy(doc, lines, base, ev, False)
        result = decide(ctx, fields(lines), orders, trusted, base, ev, masks, queue)
        return dict(
            **result,
            failed="",
            fixed=fixed,
            original=masks,
            original_pending=set().union(*queue)
        )
    except Exception as ex:
        return dict(
            failed=type(ex).__name__,
            release=False,
            masks=fixed,
            fixed=fixed,
            decisions=[],
            pending=set(),
            rejected="BLOCKED",
        )
