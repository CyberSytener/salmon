from boundary import *
from score import coverage, np, Image, s, pdf, io
from collections import Counter
import csv


def raster(filepath, ink, boxes):
    with pdf.open(filepath, filetype="pdf") as doc:
        img = np.asarray(
            Image.open(
                io.BytesIO(doc.extract_image(doc[0].get_images()[0][0])["image"])
            ).convert("RGB")
        )
    assert img.shape[:2] == ink.shape
    h, w = ink.shape
    pad = max(2, int(np.ceil(max(w / 520, h / 410))))
    paint = np.zeros_like(ink)
    for x, y, u, v in boxes:
        paint[
            max(0, int(y * h) - pad) : int(np.ceil(v * h)) + pad + 1,
            max(0, int(x * w) - pad) : int(np.ceil(u * w)) + pad + 1,
        ] = True
    return lambda b: coverage(img, ink, b, paint)


def savecsv(name, rows):
    with (raw5 / name).open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
            lineterminator="\n",
            restval=0,
        )
        w.writeheader()
        w.writerows(rows)


def evaluate(group):
    lock = read(here5 / (group + ".json"))
    seal = {}
    for i in lock["ids"]:
        for ext in ["lines", "pred", "arms"]:
            f = work / (i + "." + ext)
            seal[f.name] = digest(f)
        for f in work.glob(i + ".*.out"):
            seal[f.name] = digest(f)
    save(raw5 / (group + "-seal.json"), seal)
    p = work / (group + ".gold")
    assert digest(p) == lock["gold"]
    rows = []
    for i, fields in read(p).items():
        info = lock["ids"][i]
        source = work / (i + ".pdf")
        assert digest(source) == info["sha"]
        with pdf.open(source) as d:
            ink = np.asarray(s.page_image(d[0], 2400).convert("L")) < 150
        cache = {}
        for arm, r in read(work / (i + ".arms")).items():
            assert not r["release"]
            ok = not r["failed"]
            for stage in ["confirm", "preview"]:
                c = Counter(partial=0, open=0, unverified=0, noCover=0)
                c["failed"] = int(not ok)
                c["groups"] = len(r["pending"])
                c["decisions"] = r["decisions"] or 0
                c["pendingDecisions"] = c["decisions"] if stage == "preview" else 0
                c["needsReview"] = int(c["groups"] > 0)
                c["dropped"] = r.get("spaces", 0)
                c["legacyInvalid"] = int(c["dropped"] > 0)
                c["mandatory"] = len(r["mandatory"])
                c["fixed"] = len(r["fixed"])
                if ok:
                    dest = r[stage]["path"]
                    if dest not in cache:
                        check = raster(work / dest, ink, r[stage]["boxes"])
                        cache[dest] = (
                            [check(b) for k, b in fields],
                            sum(check(b) == "full" for b in r["mandatory"]),
                        )
                    states, mand = cache[dest]
                    c["mandatoryFull"] = mand
                    assert mand == c["mandatory"]
                    assert all(b in r[stage]["boxes"] for b in r["fixed"])
                else:
                    states = ["unverified"] * len(fields)
                for j, (cat, b) in enumerate(fields):
                    state = states[j]
                    if cat.startswith("public"):
                        c[cat] += 1
                        c[cat + "Kept"] += int(state == "open")
                    else:
                        c["private"] += 1
                        c[state] += 1
                        if cat == "name":
                            c["names"] += 1
                            c["nameFull"] += int(state == "full")
                        # Confirmation is exactly preview paint plus the union of queued regions.
                        if state != "full" and (
                            not ok or cache[r["confirm"]["path"]][0][j] != "full"
                        ):
                            c["noCover"] += 1
                            c[cat + "Gap"] += 1
                c["negative"] = int(not c["private"])
                c["modified"] = int(
                    ok and not c["private"] and len(r[stage]["boxes"]) > 0
                )
                c["incompleteDoc"] = int(not ok or c["full"] != c["private"])
                c["blocked"] = int(not ok or (stage == "preview" and c["needsReview"]))
                rows.append(
                    dict(
                        split=group,
                        id=i,
                        family=info["family"],
                        lang=info["lang"],
                        track="scan" if info["scan"] else "native",
                        arm=arm,
                        stage=stage,
                        **c,
                        dt=r.get("dt"),
                        extract=r["extract"],
                        model=r["detect"],
                        export=r[stage]["export"] if ok else None,
                        peak=r["peak"]
                    )
                )
    return rows


def summarize(rows):
    summary = []
    for split in sorted({r["split"] for r in rows}):
        for track in ["all", "native", "scan"]:
            for stage in ["preview", "confirm"]:
                for arm in ["raw", "c04", "c05"]:
                    a = [
                        r
                        for r in rows
                        if r["split"] == split
                        and r["track"]
                        in ([track] if track != "all" else ["native", "scan"])
                        and r["stage"] == stage
                        and r["arm"] == arm
                    ]
                    if not a:
                        continue
                    z = Counter()
                    for r in a:
                        z.update({k: v for k, v in r.items() if type(v) == int})
                    for key in [
                        "groups",
                        "decisions",
                        "dt",
                        "extract",
                        "model",
                        "export",
                    ]:
                        vals = [r[key] for r in a if not r["failed"]]
                        for q in [50, 95]:
                            z[key + str(q)] = (
                                round(np.percentile(vals, q), 2) if vals else ""
                            )
                        if key in ["groups", "decisions"]:
                            z[key + "Mean"] = round(np.mean(vals), 3) if vals else ""
                    z["peakMiB"] = max(r["peak"] for r in a)
                    summary.append(
                        dict(
                            split=split,
                            track=track,
                            stage=stage,
                            arm=arm,
                            n=len(a),
                            **z
                        )
                    )
                    if track == "all":
                        print(
                            split,
                            stage,
                            arm,
                            *[
                                z[k]
                                for k in "failed full partial open noCover decisions groups publicFeeKept publicDueKept".split()
                            ]
                        )
    return summary


if __name__ == "__main__":
    rows = [r for g in sys.argv[1:] for r in evaluate(g)]
    savecsv("pages.csv", rows)
    savecsv("summary.csv", summarize(rows))
