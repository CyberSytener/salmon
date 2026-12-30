from paths import *
from collections import Counter
import csv, ast

for p in base.glob("*.py"):
    ast.parse(p.read_text(encoding="utf-8-sig"))
assert (
    digest(base / "lock.json")
    == "1959bb3dda4e659162e5ac12a4ff4b351722f1b51cba98e3f60de66f9e653956"
)
for k, (sha, size) in read(base / "versions.json")["files"].items():
    p = lab / k
    if k.startswith("nb_core"):
        p = root / "norway-lab/Lib/site-packages/nb_core_news_sm" / k
    if k.startswith("tessdata/"):
        p = repo / "work" / k
    assert p.stat().st_size == size and digest(p) == sha, k
seen = set()


def values(path):
    return {
        "".join(c for c in v[1].casefold() if c.isalnum())
        for g in read(path).values()
        for v in g
    }


for k in ["dev", "test"]:
    p = root / "no01-fixed" / (k + ".gold")
    if p.exists():
        seen.update(values(p))
print("prior distinct normalized", len(seen))
for split, n, modes in [
    ("pilot", 6, ["native", "O0", "O1", "O2", "O3"]),
    ("final", 24, ["native", "O0", "O3"]),
]:
    lock = read(base / "lock.json")[split]
    for f, h in read(raw / (split + "-predictions.json")).items():
        assert digest(local / f) == h
    p = local / (split + ".gold")
    assert digest(p) == lock["labels"]
    v = values(p)
    assert not v & seen
    seen.update(v)
    assert Counter(d["lang"] for i, d in inputs(split)) == dict.fromkeys(
        ["nb", "nn", "en"], n // 3
    )
    rows = read(raw / (split + ".json"))
    for m in ["stock", "adapted", "privaite", "pasteguard", "mini"]:
        a = [r for r in rows if r["method"] == m]
        assert len(a) == n and all(r["count"] == 1 for r in a)
    for m in modes:
        a = [r for r in rows if r["method"] == m]
        assert len(a) == n and all(
            sum(r.get(k, 0) for k in ("full", "partial", "open")) == r["targets"]
            for r in a
        )
    for m in ["rizzo", "gliner", "presidio", "N6", "opf"]:
        a = [r for r in rows if r["method"] == m and r["category"] == "common"]
        assert len(a) == n and sum(r["tp"] + r["fn"] for r in a) == (
            24 if split == "pilot" else 84
        )
    print(split, "OK")
