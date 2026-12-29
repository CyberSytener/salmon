"""Local CPU benchmark. Never print document content or store unredacted output."""

import json, sys, time
from pathlib import Path
from statistics import median
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from archive_cases import invoice_tests, truth, pdf
from archive_eval import inspect_export
import numpy as np


def check(folder, extra):
    # Pre-existing single-page invoices, excluding the five layout training pages.
    samples = [
        (src, group)
        for group, src, _ in invoice_tests(folder, extra)
        if group in ("holdout", "blind-holdout", "additional")
    ]
    assert len(samples) == 37
    summary = {}
    for mode in ("text", "jpeg"):
        run = []
        hits = missed = extra_masks = 0
        for index, (source, group) in enumerate(samples):
            with pdf.open(stream=source, filetype="pdf") as original:
                page = original[0]
                target = truth(page)[2]
                if mode == "jpeg":
                    with pdf.open() as scan:
                        p = scan.new_page(
                            width=page.rect.width, height=page.rect.height
                        )
                        p.insert_image(
                            p.rect,
                            stream=page.get_pixmap(dpi=125).tobytes(
                                "jpeg", jpg_quality=65
                            ),
                            keep_proportion=False,
                        )
                        source = scan.tobytes()
            start = time.perf_counter()
            with pdf.open(stream=source, filetype="pdf") as doc:
                page = doc[0]
                lines, failed, options = server.scan_text_inputs(page, {"identifier"})
                if failed:
                    raise RuntimeError("OCR unavailable")
                found, _ = server.scan_page(0, lines, False, {"identifier"}, **options)
                boxes = [list(m["box"]) for m in found]
                image = np.asarray(server.page_image(page, 2400).convert("L"))
                x, y, u, v = target[0]
                cx, cy = (x + u) / 2 / page.rect.width, (y + v) / 2 / page.rect.height
                hits += any(a <= cx <= c and b <= cy <= d for a, b, c, d in boxes)
                extra_masks += sum(
                    not (a <= cx <= c and b <= cy <= d) for a, b, c, d in boxes
                )
                # Round-trip through JSON as in the editor, retaining projected polygons.
                output = server.export_pdf(source, json.loads(json.dumps(found)))
                errors, _ = inspect_export(output, [target], image)
                elapsed = time.perf_counter() - start
                if index == 0:
                    # A structurally clean PDF without the target mask must fail.
                    control = server.export_pdf(source, [])
                    assert inspect_export(control, [target], image)[0] == [0]
                missed += bool(errors)
            run.append(elapsed)
        summary[mode] = dict(
            pages=len(run),
            located=hits,
            missed=missed,
            other_boxes=extra_masks,
            seconds=round(sum(run), 2),
            median_ms=round(1000 * median(run)),
        )
        print(mode, summary[mode], flush=True)
    summary["peak_working_set_MiB"] = round(
        psutil.Process().memory_info().peak_wset / 2**20
    )
    print(summary["peak_working_set_MiB"], flush=True)
    Path("archive26/spatial.json").write_text(json.dumps(summary, indent=2))
    for mode in ("text", "jpeg"):
        assert summary[mode]["missed"] == summary[mode]["other_boxes"] == 0, mode


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
