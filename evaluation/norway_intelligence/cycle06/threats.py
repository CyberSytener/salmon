from disclosure import *
from dataclasses import replace
from ledger import DISPLAY
from run import base_hits

SCOPE = ("fictional-office", "case-summary", "external-auditor", "pdf")


def attacks(batch):
    o, *tail = batch
    for k in vars(o.context):
        yield k, (
            replace(
                o,
                context=replace(o.context, **{k: 5 if k == "version" else "different"}),
            ),
            *tail,
        )
    for k, v in vars(o.target).items():
        bad = {"box": (0.0, 0.0, 1.0, 1.0), "value_digest": "wrong"}.get(k)
        yield k, (
            replace(o, target=replace(o.target, **{k: v + 1 if bad is None else bad})),
            *tail,
        )
    yield "duplicate", batch + (o,)
    yield "contradiction", batch + (replace(o, action="MASK"),)
    yield "issuer", (replace(o, issuer="intruder"), *tail)
    yield "role", (replace(o, role="unknown"), *tail)
    yield "action", (replace(o, action="MASK"), *tail)
    yield "boolean", (replace(o, target=replace(o.target, page=False)), *tail)
    yield "malformed", (None, *tail)


def kept(r):
    return {d["target"].row for d in r["decisions"] if d["decision"].action == "IGNORE"}


def test():
    counts = Counter()
    for doc, path, lines in inputs():
        ctx, batch = bind_ledger(doc, path, lines)
        slots = fields(lines)
        d = read(work6 / (doc + ".pred"))

        def call(orders=batch, evidence=d, scope=SCOPE):
            r = process(doc, path, lines, evidence, orders, scope)
            assert not r["release"] and r["fixed"] <= r["masks"]
            return r

        good = call()
        assert not good["failed"] and not good["rejected"], (
            good.get("failed") or good["rejected"]
        )
        print(
            doc, sorted(kept(good)), [x["decision"].action for x in good["decisions"]]
        )
        none = call(())
        assert none["rejected"] == "MISSING" and not kept(none)
        for name, bad in attacks(batch):
            r = call(bad)
            assert (
                not r["failed"]
                and r["rejected"]
                and not kept(r)
                and (r["masks"], r["pending"]) == (none["masks"], none["pending"])
            ), name
            counts["invalidRejected"] += 1
        for target in slots:
            if target not in [o.target for o in batch if o.action == "KEEP"]:
                r = call((replace(batch[0], target=target),))
                assert r["rejected"] == "UNTRUSTED" and not kept(r)
                counts["retargetRejected"] += 1
        for r in [
            call(scope=("other", *SCOPE[1:])),
            call(evidence=dict(d, source="changed")),
            call(evidence=dict(d, layout="old")),
            call(evidence={}),
            *[
                call(evidence=dict(d, pred=p))
                for p in [
                    None,
                    [[-1, 1, "PERSON", 0.9]],
                    [[0, 1, "unknown", 0.9]],
                    [[0, 1, "PERSON", float("nan")]],
                ]
            ],
        ]:
            assert r["failed"] and not kept(r) and r["masks"] == good["fixed"]
            counts["blockedFaults"] += 1
        for x in good["decisions"]:
            if x["locked"]:
                assert x["conflict"] == "LOCKED" and x["decision"].action == "MASK"
        if doc == "A":
            h = replace(
                base_hits(doc, lines, False)[0],
                mandatory=True,
                bounding_box=slots[0].box,
            )
            r = decide(ctx, slots, batch, batch, [h], [], set(), [])
            assert (
                0 not in kept(r)
                and h.bounding_box in r["masks"]
                and r["decisions"][0]["decision"].mandatory
            )
            assert 0 in kept(good) and 1 not in kept(good)
            cross = (0.0, slots[0].box[1], 1.0, slots[0].box[3])
            assert (
                decide(ctx, slots, batch, batch, [], [], {cross}, [])["decisions"][0][
                    "conflict"
                ]
                == "CROSSING"
            )
        if doc == "B":
            assert 0 in kept(good) and not kept(good) & {1, 2, 3}
            assert [x["decision"].action for x in good["decisions"][1:3]] == [
                "MASK",
                "REVIEW",
            ]
            assert [0, 1, 3] in display_groups(slots) and [0, 3] in display_groups(
                slots, separate=(1,)
            )
        if doc == "C":
            assert [0, 1, 2] in display_groups(slots, DISPLAY[doc]) and 2 not in kept(
                good
            )
    print(counts)
    save(raw / "threats.json", counts)


if __name__ == "__main__":
    test()
