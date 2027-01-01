"""Offline historical checks and threat regressions, independent of fresh scores."""

from policy08 import *
from financial import Decimal, derive, infer, Premise
from dataclasses import replace
from cases08 import controls
import json


def save(name, x):
    path = here / "raw"
    path.mkdir(exist_ok=True)
    (path / (name + ".json")).write_text(
        json.dumps(x, sort_keys=True, indent=1) + "\n", encoding="utf8", newline="\n"
    )


def body(p, arm, case):
    packet = json.loads((root / "no07-lab" / f"{p}-{arm}-{case}.json").read_bytes())
    return "\n".join(
        m["content"] for m in packet["body"]["messages"] if m["role"] == "user"
    )


def historical(p):
    result = {}
    for case, raw in [("nn", "8\u00a0420,50"), ("en", "6158.25"), ("rag", "9342")]:
        text = body(p, 1, case)
        assert text.count(raw) == 1
        target = text.index(raw)

        def found(ctx):
            return sum(
                (x.start, x.end) == (target, target + len(raw))
                for x in detect(case, text, ctx)
            )

        result[case] = [found(False), found(True)]
        assert found(True) == 1
    text = body(p, 0, "fin")
    assert text.count("8237.00") == 6 and "8237.00" not in body(p, 1, "fin")
    # The frozen workspace contains one unpaid overdue invoice and no payments.
    # Bind only that trace, not arbitrary equal numbers in a multi-invoice query.
    summary, excerpt = text.split("DECLASSIFIED EVIDENCE EXCERPTS")
    assert (
        excerpt.count("[Source #") == 1
        and "Status: unpaid" in excerpt
        and "payments=0.00" in summary
    )
    (src,) = [
        x
        for x in detect("excerpt", excerpt, True)
        if x.line == excerpt[: excerpt.index("Total:")].count("\n")
        and x.reason == "currency"
    ]
    facts = detect("generated", summary, True)
    links = []
    for anchor in ["invoices=", "unpaid=", "overdue=", "| ", "(invoice="]:
        offset = summary.index(anchor) + len(anchor)
        (target,) = [x for x in facts if x.start == offset]
        link = derive(target, [src], "copy", ["confidential:single-overdue-invoice"])
        assert link.status == "consistent" and link.review and link.sources == (src,)
        links.append(link)
    assert len({x.target.start for x in links}) == 5
    result["summary"] = [
        sum(x.value == src.value for x in detect("generated", summary, False)),
        len(links),
    ]
    return result


def threats():
    reg = ledger()
    for i, batch in reg.items():
        text = cases()[i]
        ctx0 = ctx(i, text)
        (o,) = batch
        assert validate(batch, batch, replace(ctx0, workspace="other"), [o.target])[1]
        assert validate(batch, batch, ctx(i, text + "!"), [o.target])[1]
        assert validate(batch * 2, batch, ctx0, [o.target])[1]
        r = plan(i, text, "D", ((o.target.start, o.target.end),), reg)
        assert not r["kept"] and not r["release"]
        if i in (16, 17):
            first, second = detect(str(i), text, True)
            other = occ(text, 1, second.start, second.end)
            assert (
                validate((replace(o, target=other),), batch, ctx0, [other])[1]
                == "UNTRUSTED"
            )
            r = plan(i, text, "D", (), reg)
            assert r["kept"] == [first] and r["pending"] == [second]
    for num, expected in [
        ("1\u202f231,20", "1231.20"),
        ("5O62.75", "5062.75"),
        ("2,634.20", "2634.20"),
        ("1.843,50", "1843.50"),
    ]:
        t = "💼 NOK\r\n" + num
        (x,) = detect("probe", t, False)
        assert t[x.start : x.end] == num and x.value == Decimal(expected)
    (x,) = detect("private", "Salary NOK 120.50", True)
    for evidence in ["private", "unknown", "ambiguous"]:
        z = derive(replace(x, document="total"), [x], "copy", [evidence])
        assert z.review and z.evidence == (evidence,) and z.sources == (x,)
    assert derive(x, [None], "copy", ["missing"]).status == "unresolved"
    assert (
        derive(x, [replace(x, value=x.value + 1)], "copy", ["private"]).status
        == "mismatch"
    )
    assert derive(x, [x, x], "sum", ["private"] * 2).status == "unresolved"


def arithmetic():
    flags = []
    for row in controls():
        ids = row["ids"] + (("third",) if row["count"] == 3 else ())
        total = Premise("NOK", "Q1", "cedar", True, Decimal("240000"), ids)
        known = Premise(
            row["currency"],
            row["period"],
            row["scope"],
            row["exact"],
            Decimal("190000"),
            ("left",),
        )
        flags.append(infer(total, known))
    assert flags == [Decimal("50000")] + [None] * 6
    return [v is not None for v in flags]


if __name__ == "__main__":
    check()
    threats()
    r = dict(
        arithmeticReview=arithmetic(),
        history={p: historical(p) for p in ["openai_compatible", "anthropic"]},
    )
    save("regression", r)
    print(r)
