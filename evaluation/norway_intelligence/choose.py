from common import *


def overlap(a, b):
    x, y, u, v = a
    return (
        max(0, min(u, b[2]) - max(x, b[0]))
        * max(0, min(v, b[3]) - max(y, b[1]))
        / ((u - x) * (v - y))
    )


def match(g, boxes):
    edges = sorted(
        [
            (overlap(a, b), j, k)
            for j, (kind, _, a, _) in enumerate(g)
            for k, (pred, b, r) in enumerate(boxes)
            if not r
        ],
        reverse=True,
    )
    used = {}
    taken = set()
    for score, j, k in edges:
        if score < 0.5:
            break
        if k not in taken and j not in used:
            used[j] = k
            taken.add(k)
    return used


def check(split):
    assert [digest(here / (split + ".json")), digest(lab / (split + ".gold"))] == read(
        here / "seal.json"
    )[split]
    ids = read(here / (split + ".json"))
    assert all(
        digest(lab / "inputs" / (i + ".pdf")) == r["content"] for i, r in ids.items()
    )
    return ids


def seal(ids, modes, file):
    data = {i: {n: digest(lab / (i + "." + n)) for n in modes} for i in ids}
    if file.exists():
        assert read(file) == data
    else:
        save(file, data)


if __name__ == "__main__":
    ids = check("dev")
    modes = ["N1", "N2", "N5"]
    seal(ids, modes, raw / "dev-lock.json")
    gold = read(lab / "dev.gold")
    scores = {}
    for n in modes:
        miss = docs = extra = 0
        for i, g in gold.items():
            boxes = read(lab / (i + "." + n))["boxes"]
            used = match(g, boxes)
            miss += sum(k == "name" and j not in used for j, (k, *_) in enumerate(g))
            docs += len(used) < len(g)
            extra += len(boxes) - len(used)
        scores[n] = [miss, docs, extra]
    best = min(modes, key=scores.get)
    save(raw / "choice.json", dict(scores=scores, best=best))
    print(scores, best)
    for i in read(here / "plan.json")["order"]:
        assert (lab / (i + "." + best)).exists()
        x = read(lab / (i + ".N0"))
        y = read(lab / (i + "." + best))
        t = ms()
        boxes = [b for b in x["boxes"] if not b[-1]]
        for b in y["boxes"]:
            if not any(overlap(b[1], v[1]) >= 0.98 for v in boxes):
                boxes.append(b)
        boxes.extend(b for b in x["boxes"] if b[-1])
        save(
            lab / (i + ".N6"),
            dict(
                boxes=boxes,
                dt=x["dt"] + y["dt"] + ms() - t,
                ram=max(x["ram"], y["ram"]),
                vram=y.get("vram", 0),
            ),
        )
