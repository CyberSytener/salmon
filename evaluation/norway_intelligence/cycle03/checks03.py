from ctx import *
import csv, ast
from collections import Counter

for p in here.glob("*.py"):
    ast.parse(p.read_text(encoding="utf-8-sig"))
for split, n, sha in [
    ("dev", 6, "eb2f9d9fa7cfa426436e9f8346df9d7bd7727837668ef5849e6da24a871eeb61"),
    ("test", 72, "95b9ac049d2b77465484e4585e5753c5ee625dfabdc385cf860655dda4f52f0d"),
]:
    p = here / (split + ".json")
    assert digest(p) == sha
    ids = read(p)["ids"]
    assert len(ids) == n
    for i, d in ids.items():
        for k in ["pdf", "doc", "wire"]:
            assert digest(work / (i + "." + k)) == d[k]
    for name, track, count in [("doc", "documents", 6), ("wire", "wire", 3)]:
        hashes = read(raw / (split + "-" + name + "-seal.json"))
        assert len(hashes) == count * n
        for f, h in hashes.items():
            assert digest(work / f) == h
        rows = [
            r
            for r in csv.DictReader((raw / (track + ".csv")).open())
            if r["split"] == split
        ]
        assert len(rows) == 3 * n
        assert len({(r["id"], r["method"]) for r in rows}) == 3 * n
        for m in set(r["method"] for r in rows):
            a = [r for r in rows if r["method"] == m]
            assert {r["id"] for r in a} == set(ids)
            assert sum(int(r["negative"]) for r in a) == (2 if split == "dev" else 12)
            for r in a:
                keys = (
                    ["whole", "partial", "absent"]
                    if name == "wire"
                    else ["full", "partial", "open"]
                )
                assert sum(int(r.get(k, 0)) for k in keys) == 7 * (
                    1 - int(r["negative"])
                )
    print(split, "hashes, controls, joins and counts OK")
for p in raw.iterdir():
    assert p.suffix in [".csv", ".json"]
    assert not any(
        x in p.read_text()
        for x in [
            "@",
            "example.invalid",
            "NOK ",
            "packets",
            "messages",
            "content",
            "payload",
            "Users",
            "Født",
        ]
    )
print("raw marker checks OK")
