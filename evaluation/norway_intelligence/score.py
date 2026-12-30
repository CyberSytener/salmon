from choose import *
import io, numpy as np, pymupdf as pdf, server as s
from PIL import Image
from collections import Counter


def coverage(img, ink, box, paint):
    h, w = ink.shape
    x, y, u, v = box
    cut = np.s_[int(y * h) : int(np.ceil(v * h)), int(x * w) : int(np.ceil(u * w))]
    region = ink[cut]
    assert region.any()
    painted = ((img[cut] == 0).all(axis=2) & paint[cut])[region]
    return "full" if painted.all() else "partial" if painted.any() else "open"


def norm(s):
    return "".join(c for c in s.casefold() if c.isalnum())


def one(i, n, r, g, ink):
    row = read(lab / (i + "." + n))
    boxes = row.pop("boxes")
    row.pop("parse", None)
    row.pop("failed", None)
    used = match(g, boxes)
    valid = {j for j, v in enumerate(boxes) if not v[2]}
    fp = valid - set(used.values())
    text = norm(" ".join(x[0] for x in read(lab / (i + ".lines")).values()))
    base = read(lab / (i + ".N0"))
    data = dict(
        id=i,
        mode=n,
        lang=r["language"],
        family=r["family"],
        source=r["source"],
        scan=r["scan"],
        review=any(x[-1] for x in boxes),
        parse=base["parse"],
        failed=base["failed"],
        targets=len(g),
        fp=len(fp),
        tp=len(used),
        fn=len(g) - len(used),
        off=sum(not any(overlap(a, boxes[j][1]) > 0 for _, _, a, _ in g) for j in fp),
        **row
    )
    if ink is not None:
        v = read(lab / (i + "." + n + ".verify"))
        assert v["ok"] and v["masksVerified"] == len(valid)
        with pdf.open(lab / (i + "." + n + ".pdf")) as d:
            image = np.asarray(
                Image.open(
                    io.BytesIO(d.extract_image(d[0].get_images()[0][0])["image"])
                ).convert("RGB")
            )
        paint = np.zeros_like(ink)
        h, w = ink.shape
        with pdf.open(lab / "inputs" / (i + ".pdf")) as source:
            pad = max(
                2,
                int(np.ceil(max(w / source[0].rect.width, h / source[0].rect.height))),
            )
        for index in valid:
            x, y, u, vv = boxes[index][1]
            paint[
                max(0, int(y * h) - pad) : int(np.ceil(vv * h)) + pad + 1,
                max(0, int(x * w) - pad) : int(np.ceil(u * w)) + pad + 1,
            ] = True
        data.update(
            export=v["dt"],
            verify=v["verifyMs"],
            exportRam=v["ram"],
            total=base["parse"] + data["dt"] + v["dt"],
        )
    cats = {}
    for k in sorted({"name", "contact", "address"} | {a[0] for a in boxes}):
        sub = [j for j, v in enumerate(g) if v[0] == k]
        typed = sum(j in used and boxes[used[j]][0] == k for j in sub)
        cat = dict(
            tp=typed,
            fp=sum(boxes[j][0] == k for j in valid) - typed,
            fn=len(sub) - typed,
            localized=sum(j in used for j in sub),
            absent=sum(norm(g[j][1]) not in text for j in sub),
            targets=len(sub),
        )
        if ink is not None:
            cat.update(Counter(coverage(image, ink, g[j][2], paint) for j in sub))
        cats[k] = cat
    data["cats"] = cats
    data["personSlices"] = {}
    for label, pred in [
        ("bare", lambda x: not x[3]),
        ("nordic", lambda x: any(c in x[1].lower() for c in "æøå")),
        ("hyphen", lambda x: "-" in x[1]),
        (
            "foreign",
            lambda x: any(
                v in x[1]
                for v in ["Nguyen", "García", "Kowalski", "Haddad", "Ahmed", "Yu"]
            ),
        ),
    ]:
        sub = [j for j, x in enumerate(g) if x[0] == "name" and pred(x)]
        data["personSlices"][label] = [len(sub), sum(j in used for j in sub)]
    return data


def summary(rows, k=None):
    z = [v["cats"].get(k, {}) if k else v for v in rows]
    counts = {
        a: sum(v.get(a, 0) for v in z)
        for a in [
            "tp",
            "fp",
            "fn",
            "targets",
            "localized",
            "absent",
            "full",
            "partial",
            "open",
            "off",
        ]
    }
    if not k:
        for a in ["absent", "full", "partial", "open"]:
            counts[a] = sum(c.get(a, 0) for v in rows for c in v["cats"].values())
        counts["localized"] = counts["tp"]
    t, p, f = [counts[a] for a in ["tp", "fp", "fn"]]

    def div(a, b):
        return round(a / b, 5) if b else None

    docs = [v for v in z if not k or v.get("targets")]
    counts.update(
        precision=div(t, t + p),
        recall=div(t, t + f),
        f1=div(2 * t, 2 * t + p + f),
        docs=len(docs),
        zero=sum(not v["fn"] for v in docs),
        zeroRate=div(sum(not v["fn"] for v in docs), len(docs)),
        absentRate=div(counts["absent"], counts["targets"]),
    )
    if "total" in rows[0]:
        counts["strict"] = div(counts["full"], counts["targets"])
        counts["cleanExports"] = sum(
            (
                sum(c.get("full", 0) for c in v["cats"].values())
                if not k
                else v.get("full", 0)
            )
            == v["targets"]
            for v in docs
        )
    else:
        for a in ["full", "open", "partial"]:
            counts.pop(a)
    if not k:
        counts.update(
            reviewRate=div(sum(v["review"] for v in rows), len(rows)),
            failures=sum(v["failed"] for v in rows),
            negative=sum(not v["targets"] for v in rows),
            negativeFP=sum(v["fp"] for v in rows if not v["targets"]),
        )
        for a in ["dt", "parse", "export", "total"]:
            if a in rows[0]:
                counts[a] = (
                    np.percentile([v[a] for v in rows], [50, 95]).round(2).tolist()
                )
        for a in ["ram", "vram", "deviceMiB", "exportRam"]:
            if a in rows[0]:
                counts[a] = max(v[a] for v in rows)
    return counts


def report(rows):
    output = {}
    for n in sorted({v["mode"] for v in rows}):
        sub = [v for v in rows if v["mode"] == n]
        groups = {"all": sub}
        for v in sub:
            for key in [
                v["lang"],
                "scan" if v["scan"] else "native",
                "synthetic" if v["source"] == "synthetic" else "form",
            ]:
                groups.setdefault(key, []).append(v)
        output[n] = {
            key: {
                k or "all": summary(vals, k)
                for k in [None] + sorted(set().union(*(v["cats"] for v in vals)))
            }
            for key, vals in groups.items()
        }
    return output


if __name__ == "__main__":
    plan = read(here / "plan.json")
    test = check("test")
    modes = ["N0", "N1", "N2", "N4", "N5", "N6"]
    seal(test, modes, raw / "lock.json")
    paired = plan["paired"]
    seal(test, ["N3gpu"], raw / "4b-lock.json")
    cpu = [i for i in paired if (lab / (i + ".N3")).exists()]
    seal(cpu, ["N3"], raw / "cpu-lock.json")
    seal(
        test,
        ["lines"] + [n + ".pdf" for n in modes + ["N3gpu"]],
        raw / "exports-lock.json",
    )
    seal(cpu, ["N3.pdf"], raw / "cpu-pdf-lock.json")
    seal(paired[:4], ["gwlive", "gateway"], raw / "gateway-lock.json")
    gold = read(lab / "test.gold")
    reverse = dict(reversed(list(gold.items())))
    assert all(
        match(gold[i], read(lab / (i + "." + n))["boxes"])
        == match(reverse[i], read(lab / (i + "." + n))["boxes"])
        for n in modes + ["N3gpu"]
        for i in test
    )
    rows = []
    for i, r in test.items():
        with pdf.open(lab / "inputs" / (i + ".pdf")) as d:
            ink = np.asarray(s.page_image(d[0], 2400).convert("L")) < 150
        for n in modes + ["N3gpu"] + (["N3"] if i in cpu else []):
            rows.append(one(i, n, r, gold[i], ink))
    save(raw / "documents.json", rows)
    for label, sub in [
        ("paired", [v for v in rows if v["id"] in paired and v["mode"] != "N3"]),
        ("cpu", [v for v in rows if v["id"] in cpu and v["mode"] in ("N3gpu", "N3")]),
        ("test", [v for v in rows if v["mode"] != "N3"]),
    ]:
        stats = report(sub)
        save(raw / (label + ".json"), stats)
        for n, d in stats.items():
            a = d["all"]["all"]
            b = d["all"]["name"]
            print(
                label,
                n,
                a["tp"],
                a["fp"],
                a["fn"],
                a["zero"],
                b["localized"],
                b["targets"],
                a.get("full"),
                b.get("full"),
                a["dt"],
            )
    gw = []
    for f in sorted(lab.glob("*.gwlive")):
        q, p, decision, notes, done = read(f)
        assert "local_model_inspected" in notes and done
        vals = [v for _, v, _, _ in gold[f.stem] if v in q]
        other, p2, d2, notes2, sent2 = read(lab / (f.stem + ".gateway"))
        assert q == other

        def residual(payload):
            blob = json.dumps(payload, ensure_ascii=False)
            return sum(v in blob for v in vals)

        gw.append(
            dict(
                id=f.stem,
                gold=len(gold[f.stem]),
                targets=len(vals),
                residual=residual(p),
                decision=decision,
                mock=done,
                live=True,
                defaultLive="local_model_inspected" in notes2,
                defaultMock=sent2,
                defaultDecision=d2,
                defaultResidual=residual(p2),
            )
        )
    save(raw / "gateway.json", gw)
    print(gw)
