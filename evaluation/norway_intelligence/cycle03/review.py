from ctx import *
import re, pymupdf

group = sys.argv[1]
lock = read(here / (group + ".json"))
p = work / (group + ".gold")
assert digest(p) == lock["labels"]
gold = read(p)
# Separate parser based on field syntax and semantic context, no generator import.
names = "Leif Aud Ylva Georg Signe Trygve Odd Dag Liv Stein Rose Linn Anne-Mai Tor-Erik Øyvind Åse Bård Jørgen Mei Amina Jean-Luc Alva Håkon Rønnaug"
patterns = {
    "PERSON": r"\b(?:" + "|".join(names.split()) + r") [A-ZÆØÅ][a-zæøå]+",
    "EMAIL": r"\w+@example\.invalid",
    "NO_ID": r"\b\d{11}\b",
    "ACCOUNT": r"\d{4}\.\d\d\.\d{5}",
    "AMOUNT": r"\d{5},\d\d",
    "DATE": r"\b\d\d\.\d\d\.\d{4}\b",
}
for track in ["doc", "wire"]:
    for i, d in inputs(group + "-" + track):
        s = d["text"]
        expected = set()
        for k, pattern in patterns.items():
            for m in re.finditer(pattern, s):
                a = m.start()
                if k in ("AMOUNT", "DATE"):
                    ctx = s[max(0, a - 22) : a].lower()
                    kind = (
                        "PUBLIC_"
                        if ctx.endswith(
                            ("fee nok ", "gebyr nok ", "frist ", "deadline ")
                        )
                        else "PRIVATE_"
                    ) + k
                else:
                    kind = k
                expected.add((kind, a, m[0]))
        actual = gold[i][track]
        assert expected == {(k, a, v) for k, a, v, b in actual}, (
            i,
            track,
            len(expected),
            len(actual),
        )
        assert len(expected) == len(actual) in [2, 9]
        if track == "doc":
            with pymupdf.open(work / (i + ".pdf")) as doc:
                for k, a, v, (x, y, u, w) in actual:
                    boxes = doc[0].search_for(v)
                    assert (
                        len(boxes) == 1
                        and abs(boxes[0].x0 - x * 520) < 0.1
                        and abs(boxes[0].x1 - u * 520) < 0.1
                        and abs(boxes[0].y0 - y * 410) < 0.2
                    )
if group == "test":
    assert not {x["family"] for x in lock["ids"].values()} & {
        x["family"] for x in read(here / "dev.json")["ids"].values()
    }

    def values(p):
        return {v for x in read(p).values() for k, a, v, b in x["doc"]}

    assert not values(p) & values(work / "dev.gold")
    prior = {
        v[1]
        for split in ["dev", "test"]
        for row in read(root / ("no01-fixed/" + split + ".gold")).values()
        for v in row
    }
    prior.update(
        v[1]
        for split in ["pilot", "final"]
        for row in read(lab / ("run/" + split + ".gold")).values()
        for v in row
    )
    prior.update(v for row in read(lab / "run/free.gold").values() for v in row)
    print("prior exact overlaps", len(values(p) & prior))
print("review OK", group)
