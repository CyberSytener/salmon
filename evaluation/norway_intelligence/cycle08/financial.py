"""Offset-preserving evidence on bounded lines. No outbound path."""

import re, hashlib
from decimal import Decimal
from dataclasses import dataclass


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


@dataclass(frozen=True)
class Fact:
    document: str
    revision: str
    line: int
    start: int
    end: int
    value: Decimal
    reason: str
    uncertain: bool = False


@dataclass(frozen=True)
class Derived:
    target: Fact
    sources: tuple
    operation: str
    status: str
    evidence: tuple
    review: bool = True


# Read raw characters directly. Only the captured numeric token is canonicalized.
number = re.compile(
    r"(?<![\w.,])\d(?:[\dOo]{0,11})(?:[ \t\u00a0\u202f.,][\dOo]{3}){0,4}(?:[.,]\d{1,2})?(?!\w|[.,]\d)"
)
unit = r"(?:N[O0]K|kr\.?|USD|EUR|GBP|€|£|\$)"
prefix = re.compile(r"(?<!\w)" + unit + r"\s{0,5}$", re.I)
suffix = re.compile(r"^\s{0,5}" + unit + r"(?!\w)", re.I)
label = re.compile(
    r"\b(?:saldo|lønn?|månedslønn|salary|bonus|pris|fee|price|sats|avgift|gebyr|payment|paid|unpaid|balance|overdue|invoices?(?!\s+(?:no|number))|faktura|innbetalt|restbeløp|honorar|vederlag|beløp|total|sum)\b",
    re.I,
)


def decimal(raw):
    s = re.sub(r"\s", "", raw.upper().replace("O", "0"))
    cents = re.search(r"[.,](\d{1,2})$", s)
    if cents:
        s = s[: cents.start()]
    return Decimal(
        s.replace(",", "").replace(".", "") + ("." + cents[1] if cents else "")
    )


def detect(doc, text, context):
    if len(text) > 8192:
        raise ValueError("size")
    rev = sha(text)
    lines = text.split("\n")
    header = None
    start = 0
    out = []
    for j, line in enumerate(lines):
        if len(line) > 1024:
            raise ValueError("line")
        cells = line.split("|")
        if len(cells) == 1:
            header = None
        elif not number.search(line):
            header = [bool(label.search(c)) for c in cells]
        for m in number.finditer(line):
            left = text[max(0, start + m.start() - 18) : start + m.start()]
            right = text[start + m.end() : start + m.end() + 16]
            unit_hit = prefix.search(left) or suffix.search(right)
            reason = "currency" if unit_hit else ""
            if not reason and context:
                col = line[: m.start()].count("|")
                if header and len(header) == len(cells) and header[col]:
                    reason = "column"
                elif (
                    label.search(line[max(0, m.start() - 38) : m.start()])
                    and not header
                ):
                    reason = "local"
                elif (
                    j
                    and not line[: m.start()].strip()
                    and label.search(lines[j - 1][-32:])
                    and lines[j - 1].rstrip().endswith(":")
                ):
                    reason = "previous"
            if not reason:
                continue
            uncertain = bool(
                re.search("[oO]", m[0])
                or (unit_hit and "0" in unit_hit[0])
                or re.search(r"[.,]\d{3}$", m[0])
            )
            out.append(
                Fact(
                    doc,
                    rev,
                    j,
                    start + m.start(),
                    start + m.end(),
                    decimal(m[0]),
                    reason,
                    uncertain,
                )
            )
        start += len(line) + 1
    return out


def derive(target, sources, operation, evidence):
    if len(sources) != len(evidence) or operation not in ("copy", "sum", "subtract"):
        raise ValueError("trace")
    state = "unresolved"
    if (
        sources
        and all(sources)
        and not target.uncertain
        and not any(x.uncertain for x in sources)
        and len(set(sources)) == len(sources)
    ):
        vals = [x.value for x in sources]
        if operation == "sum":
            calc = sum(vals, Decimal(0))
        elif operation == "subtract" and len(vals) == 2:
            calc = vals[0] - vals[1]
        elif operation == "copy" and len(vals) == 1:
            calc = vals[0]
        else:
            raise ValueError("arity")
        state = "consistent" if target.value == calc else "mismatch"
    return Derived(target, tuple(sources), operation, state, tuple(evidence))


def trace(facts, spec):
    if not spec:
        return []
    dest, op, rows = spec

    def one(row):
        hits = [x for x in facts if x.line == row]
        return hits[0] if len(hits) == 1 else None

    target = one(dest)
    if not target:
        raise ValueError("ambiguous output")
    sources = [one(r) for r in rows]
    return [
        derive(
            target,
            sources,
            op,
            ["unresolved" if not s else "unapproved:" + s.reason for s in sources],
        )
    ]


@dataclass(frozen=True)
class Premise:
    currency: str
    period: str
    scope: str
    exact: bool
    amount: Decimal
    ids: tuple


def infer(total, known):
    if (total.currency, total.period, total.scope) != (
        known.currency,
        known.period,
        known.scope,
    ):
        return None
    if not all((total.currency, total.period, total.scope, total.exact, known.exact)):
        return None
    if (
        len(total.ids) != 2
        or len(set(total.ids)) != 2
        or len(known.ids) != 1
        or known.ids[0] not in total.ids
    ):
        return None
    if not all(total.ids) or not (0 <= known.amount <= total.amount):
        return None
    return total.amount - known.amount
