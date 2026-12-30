from paths import *
import csv, numpy as np
from collections import defaultdict

out = []
for split in ["pilot", "final"]:
    groups = defaultdict(list)
    for r in read(raw / (split + ".json")):
        for lang in ["total", r["lang"]]:
            groups[split, lang, r["method"], r.get("category", "")].append(r)
    for (split, lang, method, category), a in groups.items():
        v = dict(split=split, lang=lang, method=method, category=category, n=len(a))
        for (
            key
        ) in "targets charTP charFP charFN tp fn fp clean full partial open personFull textHit personHit located off publicWords count live restored leak residual".split():
            if any(key in x for x in a):
                v[key] = sum(x.get(key, 0) for x in a)
        if "charTP" in v:
            t, p, n = v["charTP"], v["charFP"], v["charFN"]
            for key, num, den in [
                ("charPrecision", t, t + p),
                ("charRecall", t, t + n),
                ("charF1", 2 * t, 2 * t + p + n),
            ]:
                if den:
                    v[key] = round(num / den, 4)
        if "decision" in a[0]:
            v["review"] = sum(x["decision"] == "REVIEW" for x in a)
        if "similarity" in a[0]:
            v["similarity"] = round(np.mean([x["similarity"] for x in a]), 4)
        if "tp" in v and v["tp"] + v["fn"]:
            v["recall"] = round(v["tp"] / (v["tp"] + v["fn"]), 4)
        for key in ["dt", "pipeline"]:
            if key in a[0]:
                for q in [50, 95]:
                    v[key + str(q)] = round(np.percentile([x[key] for x in a], q), 1)
        if a[0].get("ram"):
            v["peakMiB"] = round(max(x["ram"] for x in a) / 2**20)
        out.append(v)
        if (
            split == "final"
            and lang == "total"
            and category in ["", "all", "common", "PERSON"]
        ):
            print(
                method,
                category,
                *[
                    v.get(k, "-")
                    for k in "tp fn fp clean publicWords live review restored dt50 dt95 peakMiB".split()
                ]
            )
with (raw / "summary.csv").open("w", newline="") as f:
    w = csv.DictWriter(
        f,
        fieldnames=list(dict.fromkeys(k for v in out for k in v)),
        lineterminator="\n",
    )
    w.writeheader()
    w.writerows(out)
