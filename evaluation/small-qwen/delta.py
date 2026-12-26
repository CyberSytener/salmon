from exports import *


def changed(d):
    form = d["key"].split("-")[0]
    with pdf.open(root / (form + ".pdf")) as ref, pdf.open(
        root / (d["key"] + ".pdf")
    ) as filled:
        blank = server.page_image(ref[0], 2400).convert("L")
        image = server.page_image(filled[0], 2400).convert("L")
        assert blank.size == image.size
        w, h = blank.size
        bw = np.asarray(blank)
        ink = np.asarray(image) < 130
        diff = ink & (np.asarray(blank.filter(ImageFilter.MinFilter(5))) > 190)
        if (ink & ~diff).sum() < 0.70 * (bw < 130).sum():
            raise ValueError("unaligned template")
        boxes = []
        for a, b, c, z in d["template"]:
            x, y, u, v = [round(t * 2.5) for t in (a, b, c, z)]
            rows, cols = np.nonzero(diff[y:v, x:u])
            if len(rows) < 12:
                continue
            boxes.append(
                [
                    max(0, (x + int(cols.min()) - 4) / w),
                    max(0, (y + int(rows.min()) - 4) / h),
                    min(1, (x + int(cols.max()) + 5) / w),
                    min(1, (y + int(rows.max()) + 5) / h),
                ]
            )
        return boxes


out = {}
for d in read("cases"):
    d["rules"] = d["rules"] + changed(d)
    r = check(d, {"delta": {}})["delta"]
    out[d["key"]] = r
    print(d["key"], r["missed"], r["masks"], flush=True)
(root / "delta.json").write_text(json.dumps(out, indent=2))
print(
    sum(r["lost"] for r in out.values()) / sum(r["control"] for r in out.values()),
    sum(r["black"] for r in out.values()) / len(out),
)
