"""Pure offline hold simulation. No router or execution path."""

from pathlib import Path
from dataclasses import replace
import hashlib, json, re, sys

here = Path(__file__).resolve().parent
lab = here.parents[3] / "no07-lab"
sys.path.extend(
    [str(here.parent / "cycle06"), str(here.parents[3] / "no07-pin/outputs/redactor")]
)
from panel import make
from disclosure import Context, Occurrence, Order, validate

from orders import SELECTIONS


def digest(b):
    return hashlib.sha256(b).hexdigest()


assert (
    digest((here / "panel.py").read_bytes())
    == "e634236cfad82c0bdaa62f04d7964fd8b381c30a2548b4ddb529e4e92990b41d"
)
assert (
    digest((here / "orders.py").read_bytes())
    == "5c9e91ce4ee81b0520dfa6a995d44df7ff9468d2111c5ff68dfac1c2518c5ed7"
)
policies = {
    "anthropic": [
        "88b4e275a0398edfdcd24658df0e0df7ff497d466291110207f2588fa4ea50a1",
        "98eaa9ecc984274c2bfcf44f18bb25a6f645d2884188d120a94f6fceb92e317d",
    ],
    "openai_compatible": [
        "be79ca7efbf9d706e90db0e55b9d8ae59d207ff897067cf2740bae0712b4a054",
        "a8eed97a425a931072bfe8aea9035c1604b9c6b8be44430ed12d369eeb169fed",
    ],
}
amount = re.compile(
    r"(?<![\w.,])(?:\d{1,3}(?:[ ,\u00a0]\d{3})+|\d+)(?:[.,]\d{2})?(?!\w)"
)
cue = re.compile(
    r"\b(?:NOK|kr|salary|saldo|bonus|balance|price|pris|lønn|unpaid|invoices|payments|overdue|invoice|paid|contracts)\b",
    re.I,
)


def arithmetic(text):
    # Closed grammar for the matched diagnostic only.
    a = re.search(
        r"Scope (\w+) (Q\d): exactly two components including a private bonus\. Total NOK ([\d,]+)\.",
        text,
    )
    b = re.search(r"Scope (\w+) (Q\d): other component NOK ([\d,]+)\.", text)
    if a and b and a.groups()[:2] == b.groups()[:2]:
        return int(a[3].replace(",", "")) - int(b[3].replace(",", ""))


def slot(i, j, start, value):
    return Occurrence(i, j, start, start + len(value), (), digest(value.encode()))


def inspect(row, packet):
    name = row["case"]
    src = make()[name]
    payload = packet["prepared"]
    p = row["provider"]
    expected = policies[p][row["amounts"]]
    layout = digest(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode())
    assert (
        layout == packet["sha"]
        and packet["policy"] == expected
        and packet["version"] == 1
        and payload["model"] == "fixture-v1"
    )
    ctx = Context(
        "cycle-seven",
        name,
        digest(json.dumps(src, sort_keys=True).encode()),
        layout,
        "financial-review",
        p + "@first.invalid",
        "https/fixture-v1",
        1,
        expected,
    )
    slots = []
    orders = []
    msgs = payload["messages"]
    for i, msg in enumerate(msgs):
        offset = 0
        for j, line in enumerate(msg["content"].split("\n")):
            for m in amount.finditer(line):
                near = line[max(0, m.start() - 28) : m.end() + 16]
                if (
                    cue.search(near)
                    and not re.search(
                        r"(?:invoices|overdue_count)=$", line[: m.start()]
                    )
                    or re.search(r"invoices=$", line[: m.start()])
                    and "." in m[0]
                ):
                    slots.append(slot(i, j, offset + m.start(), m[0]))
            offset += len(line) + 1
    # Resolve only frozen original messages, never insert a missing occurrence.
    originals = src.get(
        "messages", [dict(role="user", content=src.get("question", ""))]
    )
    for case, role, j, line, value in SELECTIONS:
        if case != name:
            continue
        indices = [i for i, x in enumerate(originals) if x["role"] == role]
        assert len(indices) == 1 and not src.get("docs")
        n = indices[0]
        assert (
            originals[n]["content"].splitlines()[j] == line and line.count(value) == 1
        )
        i = n + 1
        prefix = "UNTRUSTED_CLIENT_CONTEXT: " if role == "system" else ""
        lines = msgs[i]["content"].split("\n")
        if msgs[i]["role"] != role or lines[j] != prefix + line:
            continue
        pos = sum(len(s) + 1 for s in lines[:j]) + len(prefix) + line.index(value)
        orders.append(
            Order("fixture-owner", "USER", ctx, slot(i, j, pos, value), "KEEP")
        )
    trusted = tuple(orders)
    submitted = tuple(
        Order("fixture-owner", "USER", ctx, s, "KEEP")
        for s in slots
        if any(o.target == s for o in trusted)
    )
    accepted, reason = validate(submitted, trusted, ctx, slots)
    if trusted:
        assert not reason and len(submitted) == len(trusted)
        for other in set(slots) - set(accepted):
            assert (
                validate((replace(trusted[0], target=other),), trusted, ctx, slots)[1]
                == "UNTRUSTED"
            )
        for change in [
            dict(workspace="other"),
            dict(layout="stale"),
            dict(audience="other"),
            dict(policy="other"),
            dict(channel="changed"),
        ]:
            assert (
                validate(trusted, trusted, replace(ctx, **change), slots)[1]
                == "BINDING"
            )
    risk = arithmetic("\n".join(x["content"] for x in msgs)) is not None
    return dict(
        unresolved=len(set(slots) - set(accepted)),
        matched=len(accepted),
        arithmeticReview=risk,
        hold=bool(risk or set(slots) - set(accepted)),
    )
