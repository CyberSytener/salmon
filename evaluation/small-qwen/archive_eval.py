import hashlib, json
from archive_cases import root, server, pdf
from archive_router import fit, masks
import numpy as np
from collections import Counter, defaultdict


def evaluate(source, boxes, targets, image):
    cleaned = server.export_pdf(source, [dict(page=0, box=b) for b in boxes])
    return inspect_export(cleaned, targets, image)


def inspect_export(cleaned, targets, image):
    with pdf.open(stream=cleaned, filetype="pdf") as doc:
        page = doc[0]
        assert (
            len(doc) == 1
            and not page.get_text()
            and not page.first_widget
            and not page.first_annot
        )
        images = page.get_images()
        assert len(images) == 1
        pix = pdf.Pixmap(doc, images[0][0])
        black = (
            np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[
                :, :, :3
            ]
            == 0
        ).all(axis=2)
        assert black.shape == image.shape
        h, w = image.shape
        outside = np.ones_like(black)
        missed = []
        for i, words in enumerate(targets):
            covered = True
            for a, b, u, v in words:
                x, y = int(a * w / page.rect.width), int(b * h / page.rect.height)
                z, t = round(u * w / page.rect.width), round(v * h / page.rect.height)
                crop = np.s_[y:t, x:z]
                ink = image[crop] < 145
                assert ink.sum() > 0
                if not black[crop][ink].all():
                    covered = False
                outside[crop] = False
            if not covered:
                missed.append(i)
        return missed, float((black & outside & (image > 0)).mean())


def main():
    raw = (root / "cases.json").read_bytes()
    docs = json.loads(raw)
    pred = json.loads((root / "pred.json").read_bytes())
    assert pred["sha"] == hashlib.sha256(raw).hexdigest()
    profile = fit([(d["fields"], d["targets"]) for d in docs if d["group"] == "train"])
    stats = defaultdict(Counter)
    for i, d in enumerate(docs):
        group = d["group"]
        if group == "train":
            continue
        source = (root / f"{i}.pdf").read_bytes()
        assert hashlib.sha256(source).hexdigest() == d["scan_sha"]
        with pdf.open(stream=source, filetype="pdf") as doc:
            page = doc[0]
            image = np.asarray(server.page_image(page, 2400).convert("L"))
            for auto in [False, True]:
                mode, boxes = masks(
                    d["fields"],
                    d["rules"],
                    profile,
                    page.rect.width,
                    page.rect.height,
                    pred,
                    auto,
                )
                row = stats[group + ("-auto" if auto else "-base")]
                row[mode] += 1
                if group == "control":
                    continue
                missed, area = evaluate(source, boxes, d["targets"], image)
                row.update(
                    dict(
                        pages=1,
                        targets=len(d["targets"]),
                        missed=len(missed),
                        leaky=int(bool(missed)),
                        area=area,
                    )
                )
                if auto and missed:
                    print(i, mode, missed, flush=True)
    for k, v in stats.items():
        if v["pages"]:
            v["area"] = round(v["area"] / v["pages"], 6)
        print(k, dict(v))
    (root / "summary.json").write_text(json.dumps(stats, indent=2))
    for group, count in (
        ("holdout", 16),
        ("blind-holdout", 11),
        ("additional", 10),
        ("registry", 8),
    ):
        row = stats[group + "-auto"]
        assert row["pages"] == count and row["missed"] == 0, group
        assert row["registry" if group == "registry" else "invoice"] == count
        assert row["area"] < 0.05, group
    assert stats["control-auto"]["default"] == 2


if __name__ == "__main__":
    main()
