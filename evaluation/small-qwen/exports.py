from compare import *
import sys, pymupdf as pdf, numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from PIL import ImageFilter, Image


def check(d, preds):
    key = d["key"]
    source = (root / (key + ".pdf")).read_bytes()
    doc = pdf.open(stream=source, filetype="pdf")
    page = doc[0]
    w, h = page.rect.width, page.rect.height
    img = server.page_image(page, 2400).convert("L")
    orig = np.asarray(img)
    public = orig < 145
    crops = []
    for v, r in d["gold"]:
        a, b, c, z = [round(x * 2.5) for x in r]
        crop = np.s_[b - 1 : z + 2, a - 1 : c + 2]
        marks = orig[crop] < 150
        assert marks.sum() > 35
        halo = (
            np.asarray(
                Image.fromarray(marks.astype("uint8")).filter(ImageFilter.MaxFilter(3))
            )
            > 0
        )
        crops.append((crop, halo))
        public[b - 5 : z + 6, a - 5 : c + 6] = False
    results = {}
    for mode, p in preds.items():
        boxes = list(d["rules"])
        if mode == "template":
            boxes.extend([[a / w, b / h, c / w, z / h] for a, b, c, z in d["template"]])
        else:
            boxes.extend(
                box
                for (_, s, v, covered), box in zip(d["fields"], d["boxes"])
                if not covered and p.get(s)
            )
        items = [dict(page=0, box=box) for box in boxes]
        out = server.export_pdf(source, items)
        with pdf.open(stream=out, filetype="pdf") as cleaned:
            assert not cleaned[0].get_text() and not cleaned[0].first_widget
            pix = pdf.Pixmap(cleaned, cleaned[0].get_images()[0][0])
            raster = np.frombuffer(pix.samples, dtype="uint8").reshape(
                pix.height, pix.width, pix.n
            )
            black = np.all(raster[:, :, :3] == 0, axis=2)
            assert black.shape == orig.shape
            missed = [
                i for i, (crop, halo) in enumerate(crops) if not black[crop][halo].all()
            ]
            results[mode] = dict(
                missed=missed,
                masks=len(items),
                lost=int(np.sum(public & black & (orig > 0))),
                control=int(np.sum(public & (orig > 0))),
                black=float(np.mean(black & (orig > 0))),
            )
        if mode in ("template", "cascade", "delta"):
            (root / (key + "-" + mode + ".pdf")).write_bytes(out)
    return results


if __name__ == "__main__":
    docs = read("cases")
    preds = predictions("forms")
    preds["template"] = {}
    out = {}
    for d in docs:
        out[d["key"]] = check(d, preds)
        print(d["key"], [len(x["missed"]) for x in out[d["key"]].values()], flush=True)
    (root / "exports.json").write_text(json.dumps(out, indent=2))
    for mode in preds:
        rows = [x[mode] for x in out.values()]
        print(
            mode,
            sum(len(r["missed"]) for r in rows),
            sum(bool(r["missed"]) for r in rows),
            sum(r["lost"] for r in rows) / sum(r["control"] for r in rows),
            sum(r["black"] for r in rows) / len(rows),
        )
