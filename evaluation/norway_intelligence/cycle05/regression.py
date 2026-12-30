from boundary import *
from common04 import inputs, local
import run04, csv
from dataclasses import asdict
from collections import Counter


def regression():
    check_pins()
    rows = list(csv.DictReader((prev4 / "raw/documents.csv").open()))
    expected = {r["id"] for r in rows if r["split"] == "test" and r["blocked"] == "1"}
    failed = set()
    stats = Counter()
    seal = read(prev4 / "raw/test-seal.json")
    for i, t in inputs("test"):

        def get(k):
            f = local / (i + "." + k)
            if k != "lines":
                assert digest(f) == seal[f.name]
            return read(f)

        lines = dict(get("lines"))
        pred = get("pred")["spans"]
        hits = run04.baseline(i, lines)
        ev, err = run04.safe(i, t, lines, hits, pred)
        if err:
            assert err["blocked"]
            failed.add(i)
        fixed = {x.bounding_box for x in hits if x.mandatory or not x.review_only}
        evidence, dropped = normalize(i, t, lines, pred)
        assert [asdict(x) for x in evidence] and len(evidence) + len(dropped) == len(
            pred
        )
        # JSON round trip normalizes tuples, with no loss of offsets or metadata.
        import json

        assert json.loads(json.dumps([asdict(x) for x in evidence])) == get("evidence")
        assert all(t[a:b] == " " for x in dropped for a, b in [x["rawSpan"]])
        masks, pending, *_ = old.plan(
            hits + list(old.boundary_review(i, lines, evidence)), evidence, t, True
        )
        assert fixed <= masks and masks == set(
            map(tuple, get("pending.result")["boxes"])
        )
        stats.update(
            pages=1,
            removed=len(dropped),
            unchanged=len(evidence),
            fixed=len(fixed),
            mandatory=sum(x.mandatory for x in hits),
        )
        if not any(
            x["arm"] == "raw" and x["id"] == i and int(x["private"]) for x in rows
        ):
            assert (
                len(hits) == 1
                and hits[0].detector_id == "pack:no-accounting"
                and hits[0].category == "identifier"
            )
            assert "Org.nr" in t and not hits[0].mandatory and not hits[0].review_only
            stats["controlPackHits"] += 1
    assert expected == failed and len(failed) == 5 and stats["removed"] == 6
    stats["originalFailures"] = len(failed)
    return stats


def invalid_tests():
    t = " A"
    lines = {0: (t, [(1, 2, (0, 0, 1, 1))])}

    def predict(a, b, tag="FULLNAME", score=0.98):
        return [[a, b, tag, score]]

    for pred in [
        None,
        {},
        predict(-1, 1),
        predict(0, 0),
        predict(0, 3),
        predict(0, 1, "UNKNOWN"),
        predict(0, 1, score=float("nan")),
        predict(0, 1, score=float("inf")),
        predict(0, 1, score=1.1),
        predict(0.0, 1),
    ]:
        try:
            normalize("x", t, lines, pred)
        except ValueError:
            continue
        raise AssertionError("invalid accepted")
    for broken in [{}, {0: (t, [])}, {0: (t, [(1, 2, (0, 0, 0, 1))])}]:
        try:
            normalize("x", t, broken, predict(0, 2))
        except ValueError:
            continue
        raise AssertionError("geometry accepted")
    ev, log = normalize("x", t, lines, predict(0, 2))
    assert (
        not log and ev[0].provenance["rawSpan"] == [0, 2] and ev[0].text_span == (1, 2)
    )
    for ch in ["\t", "\u00a0", "\u2003", "\n"]:
        lines = {0: (ch + "A", [(1, 2, (0, 0, 1, 1))])}
        assert len(normalize("x", ch + "A", lines, predict(0, 1))[1]) == 1
    for ch in ["\u200b", "\u200d", "\ufeff", "7", "ø", "."]:
        lines = {0: (ch, [(0, 1, (0, 0, 1, 1))])}
        assert len(normalize("x", ch, lines, predict(0, 1))[0]) == 1


if __name__ == "__main__":
    invalid_tests()
    stats = regression()
    save(raw5 / "regression.json", stats)
    print(stats)
