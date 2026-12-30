from ctx import *
import csv, numpy as np
from collections import Counter


def out(name, rows):
    with (raw / name).open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
            lineterminator="\n",
        )
        w.writeheader()
        w.writerows(rows)


def ratio(x, y):
    return round(x / y, 5) if y else ""


cats = ["PERSON", "EMAIL", "ACCOUNT", "NO_ID", "PRIVATE_AMOUNT", "PRIVATE_DATE"]
for track in sys.argv[1:]:
    wire = track == "wire"
    table = list(csv.DictReader((raw / (track + ".csv")).open()))
    result = []
    details = []
    for split in ["dev", "test"]:
        for method in sorted(set(r["method"] for r in table)):
            for group in ["all", "nb", "nn", "mixed"] + (
                ["derived", "free"] if wire else []
            ):
                rows = [
                    r
                    for r in table
                    if r["method"] == method
                    and r["split"] == split
                    and group in ["all", r["lang"], r.get("surface")]
                ]
                if not rows:
                    continue

                def total(key):
                    return sum(int(r.get(key, 0)) for r in rows)

                meta = dict(split=split, method=method, group=group, n=len(rows))
                d = dict(**meta, peakMiB=rows[0]["peakMiB"])
                for k in (
                    ["ms"] if wire else ["dt", "model", "export", "extract", "end"]
                ):
                    a = [
                        (
                            float(r[k])
                            if k != "end"
                            else sum(float(r[x]) for x in ["dt", "export", "extract"])
                        )
                        for r in rows
                    ]
                    for q in [50, 95]:
                        d[k + str(q)] = round(np.percentile(a, q), 2)
                keys = [
                    "negative",
                    "changedControl",
                    "PUBLIC_AMOUNT_lost",
                    "PUBLIC_DATE_lost",
                ]
                if wire:
                    keys += [
                        "leak",
                        "identifierLeak",
                        "whole",
                        "partial",
                        "absent",
                        "targets",
                        "exactPrivate",
                    ]
                    d["echoOK"] = (
                        sum(r["echo"] == "True" for r in rows) if method != "4b" else ""
                    )
                    d["review"] = (
                        sum(r["decision"] == "REVIEW" for r in rows)
                        if method == "4b"
                        else ""
                    )
                else:
                    keys += [
                        "clean",
                        "utilityClean",
                        "off",
                        "publicWords",
                        "full",
                        "partial",
                        "open",
                        "gold",
                        "pred",
                        "tp",
                    ]
                for k in keys:
                    d[k] = total(k)
                result.append(d)
                for cat in cats + ["all"]:
                    prefix = cat + "_" if cat != "all" else ""
                    c = dict(**meta, category=cat)
                    if wire:
                        for k in ["whole", "partial", "absent"]:
                            c[k] = total(prefix + k)
                        c["targets"] = sum(c[k] for k in ["whole", "partial", "absent"])
                    else:
                        t, p, n = [total(prefix + k) for k in ["tp", "pred", "gold"]]
                        c.update(
                            tp=t,
                            fp=p - t,
                            fn=n - t,
                            precision=ratio(t, p),
                            recall=ratio(t, n),
                            f1=ratio(2 * t, p + n),
                            full=total(prefix + "full"),
                            partial=total(prefix + "partial"),
                            open=total(prefix + "open"),
                        )
                        assert c["full"] + c["partial"] + c["open"] == n
                    details.append(c)
                if group == "all" and split == "test":
                    print(d)
    out(track + "-summary.csv", result)
    out(track + "-categories.csv", details)
