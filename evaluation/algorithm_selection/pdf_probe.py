"""Time fresh editor CPU processing separately from archived export evidence."""

from portfolio import read, Path, sys, json
from features import page, document
from time import perf_counter as clock
import numpy as np, psutil, pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from unittest.mock import patch

original_ocr = pdf.Page.get_textpage_ocr
ocr_times = []


def timed_ocr(*args, **kwargs):
    t = clock()
    try:
        return original_ocr(*args, **kwargs)
    finally:
        ocr_times.append((clock() - t) * 1000)


@patch.object(pdf.Page, "get_textpage_ocr", timed_ocr)
def probe(root):
    history = read(root / "exports.json")
    delta = read(root / "delta.json")
    rows = []
    for d in read(root / "cases.json"):
        key = d["key"]
        style = key.split("-")[-1]
        if style not in ("scan", "jpeg", "text"):
            raise ValueError
        saved = history[key]
        misses = {k: set(v["missed"]) for k, v in saved.items()}
        common = misses["small"] & misses["medium"]
        data = (root / (key + ".pdf")).read_bytes()
        ocr_times.clear()
        start = clock()
        with pdf.open(stream=data, filetype="pdf") as doc:
            p = doc[0]
            t = clock()
            lines, failed, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
            u = clock()
            boxes = [b for _, spans in lines.values() for _, _, b in spans]
            fp = document(
                [page([s for s, _ in lines.values()], boxes, not opts["raster_text"])]
            )
            v = clock()
            found, _ = server.scan_page(0, lines, False, **opts)
            try:
                out = server.export_pdf(data, json.loads(json.dumps(found)))
            except ValueError:
                out = None
            elapsed = clock() - start
            if out:
                with pdf.open(stream=out, filetype="pdf") as result:
                    assert (
                        not result[0].get_text()
                        and not result[0].first_widget
                        and not result[0].first_annot
                    )
            rows.append(
                (
                    style,
                    dict(
                        ocr_ms=sum(ocr_times),
                        ocr_calls=len(ocr_times),
                        input_ms=(u - t) * 1000,
                        features_ms=(v - u) * 1000,
                        total_ms=elapsed * 1000 if out else None,
                        blocked=int(out is None),
                        ocr_failed=int(failed),
                        targets=len(d["gold"]),
                        both_missed=len(common),
                        shared_with_cascade=len(common & misses["cascade"]),
                        delta_missed=len(delta[key]["missed"]),
                        **{k + "_missed": len(m) for k, m in misses.items()},
                        lost=saved["cascade"]["lost"],
                        control=saved["cascade"]["control"]
                    ),
                )
            )
    summary = {}
    for style in ("text", "scan", "jpeg"):
        group = [r for s, r in rows if s == style]
        summary[style] = {
            k: (
                np.percentile(
                    [r[k] for r in group if r[k] is not None],
                    [50, 95],
                )
                .round(4)
                .tolist()
                if k.endswith("_ms") and any(r[k] is not None for r in group)
                else None if k.endswith("_ms") else sum(r[k] for r in group)
            )
            for k in group[0]
        }
    summary["peak_MiB"] = round(psutil.Process().memory_info().peak_wset / 2**20, 1)
    return summary


if __name__ == "__main__":
    Path("pdf.json").write_text(
        json.dumps(probe(Path(sys.argv[1]) / "cascade"), indent=2)
    )
