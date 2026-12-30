"""Local raster development probes. No text in persisted diagnostics."""

from error_overlap import HERE, ROOT, read, save, oid
import sys, json, re, importlib.util, psutil
from time import perf_counter as clock
from unittest.mock import patch
import pymupdf as pdf, numpy as np
from PIL import Image, ImageFilter
from collections import Counter

spec = importlib.util.spec_from_file_location(
    "forms_bench", HERE.parents[1] / "small-qwen/benchmark.py"
)
forms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(forms)
server = forms.server
root = ROOT / "cascade"
original = pdf.Page.get_textpage_ocr


def timed(page, dpi=None, lang=None, area=1):
    events = []

    def record(p, *a, **kw):
        if dpi:
            kw["dpi"] = min(dpi, int(3000 * 72 / max(p.rect.width, p.rect.height)))
        t = clock()
        z = original(p, *a, **kw)
        events.append(
            dict(
                ms=(clock() - t) * 1000,
                dpi=kw["dpi"],
                language=kw["language"],
                area=area,
                lines=len(set((w[5], w[6]) for w in z.extractWORDS())),
            )
        )
        return z

    return events, patch.object(pdf.Page, "get_textpage_ocr", record)


def scan(lines, opts=None):
    return server.scan_page(
        0, lines, False, **(opts or {"raster_text": True, "page_aspect": 792 / 612})
    )[0]


def verify(data, items, orig, gold):
    t = clock()
    out = server.export_pdf(data, json.loads(json.dumps(items)))
    u = clock()
    with pdf.open(stream=out, filetype="pdf") as doc:
        p = doc[0]
        assert not p.get_text() and not p.first_annot and not p.first_widget
        pix = pdf.Pixmap(doc, p.get_images()[0][0])
        black = (
            np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[
                :, :, :3
            ]
            == 0
        ).all(2)
        assert black.shape == orig.shape
        public = (orig < 145) & (orig > 0)
        hits = []
        touch = set()
        for _, rect in gold:
            x, y, u1, v = np.rint(np.array(rect) * 2.5).astype(int)
            sl = np.s_[y - 1 : v + 2, x - 1 : u1 + 2]
            marks = orig[sl] < 150
            assert marks.sum() > 35
            halo = (
                np.asarray(
                    Image.fromarray(marks.astype("uint8")).filter(
                        ImageFilter.MaxFilter(3)
                    )
                )
                > 0
            )
            hits.append(bool(black[sl][halo].all()))
            public[y - 5 : v + 6, x - 5 : u1 + 6] = False
            for j, m in enumerate(items):
                a, b, c, d = m["box"]
                if (
                    a * pix.width < u1
                    and c * pix.width > x
                    and b * pix.height < v
                    and d * pix.height > y
                ):
                    touch.add(j)
        lost = int((black & public).sum())
        return dict(
            hits=hits,
            extra=len(items) - len(touch),
            lost=lost,
            control=int(public.sum()),
            export_ms=(u - t) * 1000,
            verify_ms=(clock() - u) * 1000,
        )


def rois(lines):
    out = []
    for s, spans in lines.values():
        if not spans:
            continue
        if re.search(r"phone|telephone|tel\.|fax|\d\s*[-.]\s*\d", s, re.I):
            x = min(b[0] for _, _, b in spans)
            y = min(b[1] for _, _, b in spans)
            out.append(
                (
                    max(0, x - 0.03),
                    max(0, y - 0.015),
                    min(1, x + 0.31),
                    min(1, y + 0.057),
                )
            )
    return out[:3]


def crop_scan(p, box, dpi):
    x, y, u, v = box
    rect = pdf.Rect(
        x * p.rect.width, y * p.rect.height, u * p.rect.width, v * p.rect.height
    )
    pix = p.get_pixmap(clip=rect, dpi=dpi)
    with pdf.open() as doc:
        q = doc.new_page(width=pix.width * 72 / dpi, height=pix.height * 72 / dpi)
        q.insert_image(q.rect, stream=pix.tobytes("png"))
        events, ctx = timed(q, dpi, area=(u - x) * (v - y))
        with ctx:
            lines, failed = server.page_lines(q, language="eng")
        assert not failed and not p.rotation
        for s, spans in lines.values():
            for j, (a, b, r) in enumerate(spans):
                spans[j] = (
                    a,
                    b,
                    tuple(
                        (r[i] * (pix.width, pix.height)[i % 2] + (pix.x, pix.y)[i % 2])
                        * 72
                        / dpi
                        / (p.rect.width, p.rect.height)[i % 2]
                        for i in range(4)
                    ),
                )
        return scan(lines), events, lines


def merge(*groups):
    return list({tuple(m["box"]): m for group in groups for m in group}.values())


def geometry(im, templates):
    try:
        _, boxes = forms.identify(im, templates)
        return [dict(page=0, box=b) for b in boxes], False
    except ValueError:
        return [], True


def probe():
    templates, _ = forms.load_templates(root)
    out = []
    for idx, d in enumerate(read(root / "cases.json")):
        style = d["key"].split("-")[-1]
        if style == "text":
            continue
        data = (root / (d["key"] + ".pdf")).read_bytes()
        with pdf.open(stream=data, filetype="pdf") as doc:
            p = doc[0]
            orig = forms.gray(p)
            gold = d["gold"]
            runs = {}
            groups = {}

            def add(k, m, events, t, lines, dep=None, failed=False):
                ms = (clock() - t) * 1000
                z = verify(data, m, orig, gold)
                groups[k] = m
                runs[k] = dict(
                    z,
                    step_ms=ms,
                    events=events,
                    lines=len(lines),
                    failed=failed,
                    depends=dep,
                    exact=[any(v in s for s, _ in lines.values()) for v, b in gold],
                )

            t = clock()
            ev, ctx = timed(p)
            with ctx:
                lines, failed, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
            add("O0", scan(lines, opts), ev, t, lines, failed=failed)
            for key, drop in [("no_table", "table_lines"), ("no_extra", "ocr_emails")]:
                t = clock()
                add(
                    key,
                    scan(
                        lines, dict(opts, **{drop: None if key == "no_table" else ()})
                    ),
                    [],
                    t,
                    lines,
                    "O0",
                )
            for k, dpi in enumerate([120, 150, 180], 1):
                t = clock()
                ev, ctx = timed(p, dpi)
                with ctx:
                    l, failed = server.page_lines(p)
                add("O" + str(k), scan(l), ev, t, l, failed=failed)
                if k == 1:
                    primary = l
            for k, dpi in [("O4", 240), ("O5", 300)]:
                t = clock()
                m = []
                ev = []
                l = {}
                for box in rois(primary):
                    a, b, c = crop_scan(p, box, dpi)
                    m += a
                    ev += b
                    for val in c.values():
                        l[len(l)] = val
                add(k, merge(groups["O1"], m), ev, t, l, "O1")
            t = clock()
            ev, ctx = timed(p)
            with ctx:
                l, failed = server.table_ocr(Image.fromarray(orig))
            add("O6", merge(groups["O1"], scan(l)), ev, t, l, "O1", failed)
            t = clock()
            ev, ctx = timed(p, 180)
            text = " ".join(s for s, _ in primary.values()).lower()
            lang = "eng" if re.search(r"\b(the|name|form|address)\b", text) else "nor"
            with ctx:
                l, failed = server.page_lines(p, language=lang)
            add("O7", merge(groups["O1"], scan(l)), ev, t, l, "O1", failed)
            t = clock()
            m, failed = geometry(orig, templates)
            add("O8", merge(groups["O1"], m), [], t, {}, "O1", failed)
            t = clock()
            add("O9", merge(groups["O0"], m), [], t, {}, "O0+geometry", failed)
            out.append(
                dict(
                    id=oid("irs", idx),
                    family=oid("layout", idx // 3),
                    style=style,
                    runs=runs,
                )
            )
            save("passes.json", out)
            print(idx, [(k, sum(v["hits"])) for k, v in runs.items()], flush=True)


if __name__ == "__main__":
    probe()
