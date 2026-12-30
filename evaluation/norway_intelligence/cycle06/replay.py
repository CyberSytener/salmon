"""Out-of-schema pages have no selectable grant targets. Replay without exemptions."""

from compare import *
from boundary import work, here5
from common04 import inputs as prior, local


def unchanged(doc, path, lines, scan, pred):
    base = base_hits(doc, lines, scan)
    ev, _ = normalize(doc, "\n".join(l for l, _ in lines.values()), lines, pred, scan)
    masks, q, _ = policy(doc, lines, base, ev, scan)
    ctx = snapshot(doc, path, lines, fingerprint(read(here / "anchors.json")))
    r = decide(ctx, [], (), (), base, ev, masks, q)
    assert not r["release"] and r["rejected"] == "MISSING"
    assert r["masks"] == masks and r["pending"] == set().union(*q)
    fixed = {h.bounding_box for h in base if h.mandatory or not h.review_only}
    assert fixed <= r["masks"]
    return (
        [r["masks"], r["masks"] | r["pending"]],
        fixed,
        {h.bounding_box for h in base if h.mandatory},
    )


def replay():
    stats = Counter()
    lock = read(here5 / "test.json")
    cases = {}
    for i, info in lock["ids"].items():
        path = work / (i + ".pdf")
        assert digest(path) == info["sha"]
        src = work / (i + ".lines")
        lines = dict(read(src)["lines"])
        d = read(work / (i + ".pred"))
        assert digest(src) == d["source"]
        sets, fixed, _ = unchanged(i, path, lines, info["scan"], d["pred"])
        old = read(work / (i + ".arms"))["c05"]
        for boxes, stage in zip(sets, ["preview", "confirm"]):
            assert boxes == set(map(tuple, old[stage]["boxes"]))
        cases[i] = (path, sets)
        stats.update(c05Pages=1, c05Fixed=len(fixed))
    assert digest(work / "test.gold") == lock["gold"]
    for i, items in read(work / "test.gold").items():
        amounts = [b for k, b in items if k == "privateAmount"]
        if len(amounts) != 2:
            continue
        path, sets = cases[i]
        before, after = render(path, sets)
        assert all(after(b) == "full" for b in amounts)
        stats.update(
            bonusConfirmed=1, bonusPreviewFull=int(before(amounts[-1]) == "full")
        )
    for i, text in prior("test"):
        path = local / (i + ".pdf")
        lines = dict(read(local / (i + ".lines")))
        sets, fixed, mandatory = unchanged(
            i, path, lines, False, read(local / (i + ".pred"))["spans"]
        )
        stats.update(c04Pages=1, c04Fixed=len(fixed), mandatory=len(mandatory))
        if mandatory:
            for check in render(path, sets):
                assert all(check(b) == "full" for b in mandatory)
            stats.update(mandatoryBothFull=len(mandatory))
    assert stats["mandatoryBothFull"] == 45 and stats["bonusConfirmed"] == 9
    save(raw / "history.json", stats)
    print(stats)


if __name__ == "__main__":
    replay()
