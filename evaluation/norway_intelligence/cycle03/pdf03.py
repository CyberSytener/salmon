from ctx import *
from score import coverage, overlap, s, pdf, np, Image, io
from collections import Counter
import csv, re

models = ["n6", "rizzo", "gliner"]


def projected(kind, s):
    if kind == "name":
        return "PERSON"
    if kind == "contact" and "@" in s:
        return "EMAIL"
    if kind == "identifier":
        return "NO_ID"
    if kind == "financial":
        if re.search(r"\d+,\d\d", s):
            return "PRIVATE_AMOUNT"
        return "ACCOUNT"
    if kind == "other" and re.search(r"\d\d\.\d\d\.\d{4}", s):
        return "PRIVATE_DATE"
    return "OTHER"


def evaluate(i, model, meta, targets, ink, tokens):
    data = read(work / (i + "." + model + ".pred"))
    boxes = data.pop("boxes")
    with pdf.open(work / (i + "." + model + ".out"), filetype="pdf") as out:
        img = np.asarray(
            Image.open(
                io.BytesIO(out.extract_image(out[0].get_images()[0][0])["image"])
            ).convert("RGB")
        )
    h, w = ink.shape
    assert img.shape[:2] == ink.shape
    pad = max(2, int(np.ceil(max(w / 520, h / 410))))
    paint = np.zeros_like(ink)
    candidates = []
    c = Counter()
    for kind, (x, y, u, v), _ in boxes:
        b = [x, y, u, v]
        paint[
            max(0, int(y * h) - pad) : int(np.ceil(v * h)) + pad + 1,
            max(0, int(x * w) - pad) : int(np.ceil(u * w)) + pad + 1,
        ] = True
        words = [j for j, (word, r) in enumerate(tokens) if overlap(r, b) > 0.5]
        label = projected(kind, " ".join(tokens[j][0] for j in words))
        candidates.append((label, set(words)))
        c[label + "_pred"] += 1
        c["pred"] += 1
        c["off"] += int(
            not any(
                overlap(r, b) > 0
                for k, a, val, r in targets
                if not k.startswith("PUBLIC")
            )
        )
    taken = set()
    private = set()
    for k, a, val, r in targets:
        state = coverage(img, ink, r, paint)
        if k.startswith("PUBLIC"):
            c[k + "_lost"] += int(state != "open")
            continue
        words = {j for j, (text, b) in enumerate(tokens) if overlap(b, r) > 0.5}
        assert words
        private.update(words)
        c["gold"] += 1
        c[k + "_gold"] += 1
        c[state] += 1
        c[k + "_" + state] += 1
        for j, (label, covered) in enumerate(candidates):
            if j not in taken and label == k and words == covered:
                taken.add(j)
                c["tp"] += 1
                c[k + "_tp"] += 1
                break
    c["publicWords"] = sum(
        n not in private for n in set().union(*(v for k, v in candidates))
    )
    c["clean"] = int(c["gold"] == c["full"])
    c["negative"] = int(not private)
    c["changedControl"] = int(not private and bool(boxes))
    c["utilityClean"] = int(
        c["clean"]
        and not c["publicWords"]
        and not c["PUBLIC_AMOUNT_lost"]
        and not c["PUBLIC_DATE_lost"]
    )
    return dict(
        id=i,
        split=group,
        lang=meta["lang"],
        family=meta["family"],
        method=model,
        peakMiB=round(read(work / (group + "." + model + ".peak")) / 2**20),
        **{k: round(v, 3) for k, v in data.items()},
        **c
    )


rows = []
for group in sys.argv[1:]:
    lock = read(here / (group + ".json"))
    ids = lock["ids"]
    seal = {
        i + "." + m + "." + ext: digest(work / (i + "." + m + "." + ext))
        for i in ids
        for m in models
        for ext in ["pred", "out"]
    }
    save(raw / (group + "-doc-seal.json"), seal)
    p = work / (group + ".gold")
    assert digest(p) == lock["labels"]
    gold = read(p)
    for i, meta in ids.items():
        with pdf.open(work / (i + ".pdf")) as src:
            ink = np.asarray(s.page_image(src[0], 2400).convert("L")) < 150
        tokens = [
            (l[a:b], r)
            for l, sp in read(work / (i + ".native"))["lines"].values()
            for a, b, r in sp
        ]
        common = None
        for m in models:
            pred = read(work / (i + "." + m + ".pred"))
            shared = pred["boxes"][: pred["base"]]
            if common is not None:
                assert shared == common
            common = shared
            rows.append(evaluate(i, m, meta, gold[i]["doc"], ink, tokens))
    for m in models:
        print(
            group,
            m,
            {
                k: sum(
                    r.get(k, 0)
                    for r in rows
                    if r["method"] == m and r["split"] == group
                )
                for k in [
                    "gold",
                    "full",
                    "partial",
                    "tp",
                    "pred",
                    "clean",
                    "off",
                    "publicWords",
                    "utilityClean",
                ]
            },
        )
with (raw / "documents.csv").open("w", newline="") as f:
    w = csv.DictWriter(
        f,
        fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
        restval=0,
        lineterminator="\n",
    )
    w.writeheader()
    w.writerows(rows)
