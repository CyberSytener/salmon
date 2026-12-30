from common04 import *
import numpy as np, csv, io
from score import coverage, pdf, Image, s, overlap
from collections import Counter

arms = ["raw", "pending", "simulated"]


def pixels(i, m, boxes, ink):
    with pdf.open(workfile(i, m + ".out"), filetype="pdf") as out:
        image = np.asarray(
            Image.open(
                io.BytesIO(out.extract_image(out[0].get_images()[0][0])["image"])
            ).convert("RGB")
        )
    assert image.shape[:2] == ink.shape
    paint = np.zeros_like(ink)
    h, w = ink.shape
    pad = max(2, int(np.ceil(max(w / 520, h / 410))))
    for x, y, u, v in boxes:
        paint[
            max(0, int(y * h) - pad) : int(np.ceil(v * h)) + pad + 1,
            max(0, int(x * w) - pad) : int(np.ceil(u * w)) + pad + 1,
        ] = True
    return lambda box: coverage(image, ink, box, paint)


def workfile(i, suffix):
    return local / (i + "." + suffix)


rows = []
for group in sys.argv[1:]:
    manifest = read(here / (group + ".json"))
    ids = manifest["ids"]
    exts = ["pred", "evidence"] + [
        m + "." + ext for m in arms for ext in ["out", "result"]
    ]
    save(
        raw / (group + "-seal.json"),
        {i + "." + k: digest(workfile(i, k)) for i in ids for k in exts},
    )
    p = local / (group + ".gold")
    assert digest(p) == manifest["labels"]
    for i, gold in read(p).items():
        meta = ids[i]
        ev = read(workfile(i, "evidence"))

        def typed(e):
            return {
                "FULLNAME": "PERSON",
                "ID_DOC": "ID",
                "IBAN": "ACCOUNT",
                "PIVA": "REG",
                "ORG": "ORG",
                "AMOUNT": "AMOUNT",
                "DATE": "DATE",
            }.get(e["provenance"]["label"], "OTHER")

        spans = {(typed(e), *e["text_span"]) for e in ev}
        chars = set().union(*(set(range(*e["text_span"])) for e in ev))
        common = Counter(
            pred=len(read(workfile(i, "pred"))["spans"]), entities=len(gold)
        )
        for k, a, v, b in gold:
            private = not k.startswith("PUBLIC")
            hit = set(range(a, a + len(v))) <= chars
            exact = (k.removeprefix("PUBLIC_"), a, a + len(v)) in spans
            common["exact"] += int(exact)
            common["privateExact"] += int(private and exact)
            common["privateDetected"] += int(private and hit)
            common["private"] += int(private)
            common[k + "_detected"] += int(hit)
        with pdf.open(workfile(i, "pdf")) as src:
            ink = np.asarray(s.page_image(src[0], 2400).convert("L")) < 150
        for m in arms:
            z = read(workfile(i, m + ".result"))
            boxes = z.pop("boxes")
            review = z.pop("pending")
            mand = z.pop("mandatory")
            outcome = pixels(i, m, boxes, ink)
            c = common.copy()
            c["mandatory"] = len(mand)
            c["mandatoryFull"] = sum(outcome(b) == "full" for b in mand)
            assert c["mandatory"] == c["mandatoryFull"]
            c["unresolved"] = z["groups"] if m != "simulated" else 0
            c["simulatedGroups"] = z["groups"] if m == "simulated" else 0
            c["masked"] = len(boxes)
            for k, a, v, b in gold:
                result = outcome(b)
                c[k + "_" + result] += 1
                if k.startswith("PUBLIC"):
                    c["publicTouched"] += int(result != "open")
                else:
                    c[result] += 1
                    queued = any(overlap(b, r) >= 0.99 for item in review for r in item)
                    if result != "full" and not (m == "pending" and queued):
                        c["unprotected"] += 1
            c["control"] = int(not c["private"])
            c["changedControl"] = int(c["control"] and bool(boxes))
            c["cleanPositive"] = int(c["private"] > 0 and c["full"] == c["private"])
            c["needsReview"] = int(c["unresolved"] > 0)
            rows.append(
                dict(
                    split=group,
                    id=i,
                    family=meta["family"],
                    lang=meta["lang"],
                    arm=m,
                    **c,
                    **z
                )
            )


def write(name, rs):
    with (raw / name).open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in rs for k in r)),
            restval=0,
            lineterminator="\n",
        )
        w.writeheader()
        w.writerows(rs)


write("documents.csv", rows)
stats = []
for group in sys.argv[1:]:
    for m in arms:
        for lang in ["all", "valid", "blocked", "nb", "nn", "mixed"]:
            a = [
                r
                for r in rows
                if r["split"] == group
                and r["arm"] == m
                and lang in ["all", r["lang"], "blocked" if r["blocked"] else "valid"]
            ]
            if not a:
                continue
            z = Counter()
            for r in a:
                z.update({k: v for k, v in r.items() if isinstance(v, int)})
            z["exactPrecision"] = round(z["exact"] / z["pred"], 4)
            z["exactRecall"] = round(z["exact"] / z["entities"], 4)
            z["peakMiB"] = max(r["ram"] for r in a)
            for key in ["dt", "detect", "export"]:
                for q in [50, 95]:
                    z[key + str(q)] = round(np.percentile([r[key] for r in a], q), 2)
            stats.append(dict(split=group, arm=m, lang=lang, pages=len(a), **z))
            if lang == "all":
                print(
                    group,
                    m,
                    {
                        k: z[k]
                        for k in "private privateDetected full partial open unprotected PUBLIC_AMOUNT_open PUBLIC_DATE_open groups mandatory".split()
                    },
                )
write("matrix.csv", stats)
