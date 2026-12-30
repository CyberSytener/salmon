"""Sealed offline tracks. No source locator, expected answers or split supplied to detectors."""

from build import (
    BASE,
    CACHE,
    json,
    sys,
    np,
    pdf,
    Counter,
    digest,
    validate,
    save,
    fingerprint,
)
from recovery import server, forms, recover, merge, timed
from address import proposals
from refine import refine
from time import perf_counter as clock, process_time
import psutil, hashlib
from sources import get


def load():
    records = json.loads((BASE / "originals.json").read_text())
    seal = json.loads((BASE / "seal.json").read_bytes())
    assert (
        digest((BASE / "originals.json").read_text().replace("\r\n", "\n").encode())
        == seal["records_sha256"]
    )
    m = validate(json.loads((CACHE / "annotations.json").read_bytes()), seal["digest"])
    assert seal["FINAL_HOLDOUT"] == [d["document_id"] for d in m["documents"]]
    counts = Counter()
    for d, r in zip(m["documents"], records, strict=True):
        assert d["document_id"] == r["id"]
        counts[d["source_id"]] += 1
        yield d, r, counts[d["source_id"]]


def score(payload, masks, orig, d):
    t = clock()
    result = server.export_pdf(payload, json.loads(json.dumps(masks)))
    u = clock()
    with pdf.open(stream=result, filetype="pdf") as doc:
        p = doc[0]
        assert not p.get_text() and not p.first_widget and not p.first_annot
        pix = pdf.Pixmap(doc, p.get_images()[0][0])
        black = (
            np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[
                :, :, :3
            ]
            == 0
        ).all(2)
    h, w = black.shape
    assert orig.shape == black.shape
    useful = (orig > 0) & (orig < 145)
    hits = []
    correct = []
    touch = set()
    ink = covered = 0
    for e in d["entities"]:
        x, y, a, b = e["bounding_box"]
        l, t0, r, z = int(x * w), int(y * h), int(np.ceil(a * w)), int(np.ceil(b * h))
        s = np.s_[t0:z, l:r]
        dark = orig[s] < 150
        ink += int(dark.sum())
        covered += int(black[s][dark].sum())
        ok = bool(dark.any() and black[s][dark].all())
        hits.append(ok)
        useful[max(0, t0 - 3) : z + 3, max(0, l - 3) : r + 3] = False
        kinds = []
        for j, m in enumerate(masks):
            xx, yy, aa, bb = m["box"]
            if xx < a and x < aa and yy < b and y < bb:
                kinds.append(m.get("kind"))
                touch.add(j)
        correct.append(
            ok
            and {
                "ADDRESS": "address",
                "PERSON": "name",
                "PHONE": "contact",
                "EMAIL": "contact",
            }[e["category"]]
            in kinds
        )
    return dict(
        hits=hits,
        correct=correct,
        ink=ink,
        covered=covered,
        extra=len(masks) - len(touch),
        lost=int((useful & black).sum()),
        control=int(useful.sum()),
        masks=len(masks),
        export_ms=(u - t) * 1000,
        verify_ms=(clock() - u) * 1000,
    )


def base_data(d):
    payload = (CACHE / (d["document_id"] + ".pdf")).read_bytes()
    assert digest(payload) == d["content_sha256"]
    return payload


def jpeg(payload):
    with pdf.open(stream=payload, filetype="pdf") as doc, pdf.open() as out:
        p = doc[0]
        q = out.new_page(width=p.rect.width, height=p.rect.height)
        q.insert_image(
            q.rect, stream=p.get_pixmap(dpi=105).tobytes("jpeg", jpg_quality=60)
        )
        return out.tobytes()


def baseline(p, raster):
    if raster:
        lines, failed, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
    else:
        lines, failed = server._page_lines(p, p.get_text("words"), None, False)
        opts = {}
    return (
        lines,
        failed,
        server.scan_page(0, lines, False, **opts)[0],
        bool(opts.get("projection")),
    )


def reference(r):
    path = CACHE / hashlib.sha256(r["url"].encode()).hexdigest()
    data = path.read_bytes()
    assert digest(data) == r["sha256"]
    with pdf.open(stream=data, filetype="pdf") as doc:
        p = doc[r["page_index"]]
        scale = min(2.5, 2400 / max(p.rect.width, p.rect.height))
        fields = [
            np.array(list(w.rect)) * scale for w in p.widgets() if w.field_type == 7
        ]
        blank = forms.gray(p)
        return blank, fields, forms.features(blank)


def registered(im, ref):
    try:
        forms.cv.setRNGSeed(42)
        _, boxes = forms.identify(im, {"blank": ref})
        return boxes, False
    except (ValueError, forms.cv.error):
        return [], True


def run(track):
    assert track in ("native", "raster", "geometry")
    output = BASE / (track + ".json")
    assert not output.exists(), "locked output"
    results = []
    start = clock()
    cpu = process_time()
    for d, r, rank in load():
        if track == "raster" and rank > 2 or track == "geometry" and rank > 4:
            continue
        payload = base_data(d)
        if track == "raster":
            payload = jpeg(payload)
        with pdf.open(stream=payload, filetype="pdf") as doc:
            p = doc[0]
            im = forms.gray(p)
            events, ctx = timed(p)
            t = clock()
            with ctx:
                lines, failed, m, projected = baseline(p, track == "raster")
            base_ms = (clock() - t) * 1000
            methods = {}

            def record(k, masks, begin, review=False, extra=None):
                assert {tuple(a["box"]) for a in m} <= {tuple(a["box"]) for a in masks}
                stage = (clock() - begin) * 1000
                v = score(payload, masks, im, d)
                methods[k] = dict(
                    v,
                    stage_ms=stage,
                    ms=base_ms + stage + v["export_ms"] + v["verify_ms"],
                    review=bool(failed or review),
                    events=extra or [],
                )

            if track != "geometry":
                record("P0", m, clock())
            if track == "native":
                t = clock()
                record("P3", merge(m, proposals(lines)), t)
            elif track == "raster":
                for dpi in (240, 300):
                    t = clock()
                    more, ev = (
                        recover(p, lines, m, dpi)
                        if not projected
                        else (m, [dict(reason="projection", review=True, ms=0)])
                    )
                    record("P2_" + str(dpi), more, t, any(a["review"] for a in ev), ev)
            else:
                ref = reference(r)
                t = clock()
                boxes, rejected = registered(im, ref)
                reg = clock() - t
                for k in (0, 6):
                    t = clock()
                    b, abstain = refine(im, ref[0], boxes, lines, k)
                    record(
                        "MG" + str(k),
                        merge(m, [dict(page=0, box=v) for v in b]),
                        t - reg,
                        rejected or abstain,
                    )
            results.append(
                dict(
                    id=r["id"],
                    family=d["family_id"],
                    source=d["source_id"],
                    categories=[e["category"] for e in d["entities"]],
                    common_ms=base_ms,
                    ocr=events,
                    methods=methods,
                )
            )
        if len(results) % 25 == 0:
            print(track, len(results), flush=True)
    save(
        output,
        dict(
            rows=results,
            seconds=clock() - start,
            cpu_seconds=process_time() - cpu,
            ram=psutil.Process().memory_info().peak_wset / 2**20,
        ),
    )


if __name__ == "__main__":
    run(sys.argv[1])
