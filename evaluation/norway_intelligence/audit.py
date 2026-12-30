from choose import *
import re
from collections import Counter


def normalized(v):
    return "".join(ch for ch in v.casefold() if ch.isalnum())


def values(g):
    return {normalized(v) for entities in g.values() for _, v, _, _ in entities}


def main():
    dev, test = check("dev"), check("test")
    assert not set(dev) & set(test)
    assert not {r["family"] for r in dev.values()} & {
        r["family"] for r in test.values()
    }
    ids = {**dev, **test}
    assert len({r["content"] for r in ids.values()}) == len(ids)
    original = {r["original"] for r in ids.values() if r["original"]}
    assert len(original) == sum(r["original"] is not None for r in ids.values())
    old = {
        r["sha256"]
        for r in read(
            root / "norway/evaluation/algorithm_selection/cycle_03/originals.json"
        )
    }
    prev = read(Path("D:/Salmon-Norway-2026-12-12/dataset.json"))
    for k in ("train", "holdout"):
        old.update(prev[k]["source_hashes"].values())
    assert not old & original
    a = read(lab / "dev.gold")
    b = read(lab / "test.gold")
    assert not values(a) & values(b)
    prior = read(root / "small-qwen/data.json")["train"]
    seen = {
        normalized(x) for row in prior for i, s, v, c in row["fields"] for x in (s, v)
    }
    stats = {
        "priorHashes": len(old),
        "priorOverlap": len(old & original),
        "uniqueOriginals": len(original),
        "valueOverlap": len(values(a) & values(b)),
    }
    for split, rows, g in [("dev", dev, a), ("test", test, b)]:
        assert set(rows) == set(g)
        for i, r in rows.items():
            assert r["targets"] == len(g[i])
            for _, _, box, _ in g[i]:
                assert 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1
        stats[split] = dict(
            negative=sum(not x for x in g.values()),
            uniqueValues=len(values(g)),
            categories=Counter(k for x in g.values() for k, *_ in x),
            personCounts=Counter(sum(k == "name" for k, *_ in x) for x in g.values()),
            priorValueOverlap=len(values(g) & seen),
            sources=Counter(r["source"] for r in rows.values()),
            languages=Counter(r["language"] for r in rows.values()),
            scans=sum(r["scan"] for r in rows.values()),
            families=len({r["family"] for r in rows.values()}),
        )
    print(stats)
    save(raw / "audit.json", stats)


if __name__ == "__main__":
    main()
