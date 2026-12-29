import hashlib, json, sys
from pathlib import Path
import cv2 as cv
import numpy as np
import pymupdf as pdf
from register import features, identify

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server

tests = {"f843": [18, 22, 19, 23], "f56": [0, 3, 9, 10], "f9465": [2, 8, 4, 6]}
values = ["Lena Testvale", "47 Example Street", "000-00-8451", "202-555-0143"]


def gray(page):
    return np.asarray(server.page_image(page, 2400).convert("L"))


def sample(page, indices, style):
    blank = gray(page)
    rects = [w.rect for w in page.widgets()]
    layer = pdf.open()
    target = layer.new_page(width=page.rect.width, height=page.rect.height)
    for index, value in zip(indices, values):
        r = rects[index]
        assert pdf.get_text_length(value, fontsize=9) < r.width - 5
        target.insert_text((r.x0 + 3, (r.y0 + r.y1) / 2 + 3), value, fontsize=9)
    truth = gray(target)
    h, w = truth.shape
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dest = {
        "flat": corners,
        "tilt": corners + [[55, 9], [-9, 47], [-55, -9], [9, -47]],
        "perspective": corners + [[88, 65], [-90, 5], [-5, -65], [10, -10]],
    }[style]
    mat = cv.getPerspectiveTransform(corners, np.float32(dest))

    def warp(img):
        return cv.warpPerspective(img, mat, (w, h), borderValue=255)

    image = warp(np.minimum(blank, truth))
    if style != "flat":
        image = cv.resize(image, None, fx=0.6, fy=0.6, interpolation=cv.INTER_AREA)
        image = cv.imdecode(
            cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, 55])[1], 0
        )
        image = cv.resize(image, (w, h))
    doc = pdf.open()
    doc.new_page(width=page.rect.width, height=page.rect.height).insert_image(
        page.rect, stream=cv.imencode(".png", image)[1].tobytes(), keep_proportion=False
    )
    # Separate ground truth for each inserted value, independent of the estimated transform.
    masks = []
    for index in indices:
        x, y, u, v = np.rint(np.array(list(rects[index])) * 2.5).astype(int)
        mask = np.full_like(truth, 255)
        mask[y:v, x:u] = truth[y:v, x:u]
        masks.append(cv.erode(warp(mask), np.ones((3, 3), np.uint8)) < 150)
        assert masks[-1].sum() > 35
    return doc, masks


def evaluate(doc, masks, boxes):
    data = server.export_pdf(doc.tobytes(), [dict(page=0, box=b) for b in boxes])
    with pdf.open(stream=data, filetype="pdf") as result:
        assert (
            len(result) == 1 and not result[0].get_text() and not result[0].first_widget
        )
        pix = pdf.Pixmap(result, result[0].get_images()[0][0])
        black = (
            np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[
                :, :, :3
            ]
            == 0
        ).all(axis=2)
        return dict(
            missed=sum(not black[m].all() for m in masks),
            boxes=len(boxes),
            added_black=round(float((black & (gray(doc[0]) > 0)).mean()), 6),
        )


def load_templates(root):
    cv.setRNGSeed(42)
    templates = {}
    report = dict(sources={}, cases={}, rejected=[])
    for name in ["fw9", "f8822", "f4506t", "f2848", *tests]:
        path = root / (name + ".pdf")
        report["sources"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with pdf.open(path) as doc:
            blank = gray(doc[0])
            fields = [
                np.array(list(w.rect)) * 2.5
                for w in doc[0].widgets()
                if w.field_type == 7
            ]
            templates[name] = (blank, fields, features(blank))
    return templates, report


def main(root):
    templates, report = load_templates(root)
    for name, indices in tests.items():
        with pdf.open(root / (name + ".pdf")) as ref:
            for style in ["flat", "tilt", "perspective"]:
                doc, masks = sample(ref[0], indices, style)
                image = gray(doc[0])
                key = name + "-" + style
                try:
                    identify(image, {k: v for k, v in templates.items() if k != name})
                except ValueError:
                    report["rejected"].append(key)
                else:
                    raise AssertionError("False match: " + key)
                found, boxes = identify(image, templates)
                assert found == name
                row = evaluate(doc, masks, boxes)
                report["cases"][key] = row
                print(key, row, flush=True)
                doc.close()
    Path("results.json").write_text(json.dumps(report, indent=2) + "\n")
    assert not any(r["missed"] for r in report["cases"].values())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
