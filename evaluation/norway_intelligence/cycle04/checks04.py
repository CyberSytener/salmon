from run04 import *
import csv
from collections import Counter

check_pins()
rows = list(csv.DictReader((raw / "documents.csv").open()))
for group, n, sha in [
    ("dev", 6, "b4dc8ddc18f7fac8113e6fe961f90473302cf8bcabf4e6b03b8b91f2eb3d56d1"),
    ("test", 54, "6da595b2968f73f8604b8c24550af9e790802d908873354ebad195e2a690e388"),
]:
    lock = here / (group + ".json")
    assert digest(lock) == sha
    seal = read(raw / (group + "-seal.json"))
    assert all(digest(local / k) == v for k, v in seal.items())
    assert len(seal) == n * 8
    assert len(read(lock)["ids"]) == n
    assert len([r for r in rows if r["split"] == group]) == n * 3
    for i, text in inputs(group):
        lines = dict(read(local / (i + ".lines")))
        ev = read(local / (i + ".evidence"))
        hits = baseline(i, lines)
        fixed = {e.bounding_box for e in hits if e.mandatory or not e.review_only}
        for e in ev:
            a, b = e["text_span"]
            left, right = e["provenance"]["rawSpan"]
            assert text[a:b] == text[left:right].strip() and text[a:b]
            assert (
                e["dependency_group"] == "pdf_text_layer"
                and e["document_id"] == i
                and e["page"] == 0
            )
            assert (
                e["provenance"]["git"] == gitsha and e["provenance"]["revision"] == rev
            )
            assert e["confidence_calibrated"] is None and 0 <= e["confidence"] <= 1
        _, failure = safe(i, text, lines, hits, read(local / (i + ".pred"))["spans"])
        if failure:
            assert failure["blocked"] and fixed <= failure["masks"]
        for arm in ["raw", "pending", "simulated"]:
            z = read(local / (i + "." + arm + ".result"))
            assert fixed <= set(map(tuple, z["boxes"]))
            assert bool(z["blocked"]) == bool(failure)
            assert len(ev) + z["invalidSpaces"] == len(
                read(local / (i + ".pred"))["spans"]
            )
            (r,) = [r for r in rows if r["id"] == i and r["arm"] == arm]
            assert int(r["private"]) == sum(
                int(r.get(k, 0)) for k in ["full", "partial", "open"]
            )
            assert r["mandatory"] == r["mandatoryFull"]
            assert int(r["blocked"]) == z["blocked"]
    print(group, "OK")


def families(g):
    return {x["family"] for x in read(here / (g + ".json"))["ids"].values()}


assert families("dev").isdisjoint(families("test"))
for p in raw.iterdir():
    assert p.suffix in [".json", ".csv"] and not any(
        k in p.read_text(encoding="utf8")
        for k in [
            "@",
            "NOK ",
            "Users",
            "rawSpan",
            "candidate_id",
            "text_span",
            "bounding_box",
        ]
    )
print("checks OK")
