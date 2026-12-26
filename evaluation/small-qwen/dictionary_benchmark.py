"""Learn recipient spellings from first invoices, check later occurrences offline."""

import json, sys, time, hashlib
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from archive_cases import invoice_tests, pdf, truth
from archive_eval import inspect_export
from phrase_index import compile_dictionaries


def check(folder, extra):
    names = {}
    tests = []
    seen = set()
    for _, src, _ in invoice_tests(folder, extra):
        digest = hashlib.sha256(src).digest()
        assert digest not in seen
        seen.add(digest)
        with pdf.open(stream=src, filetype="pdf") as original:
            page = original[0]
            target = truth(page)[0]
            words = {tuple(w[:4]): w[4] for w in page.get_text("words")}
            name = " ".join(words[tuple(rect)] for rect in target)
            if name.casefold() in names:
                tests.append((src, target))
            else:
                names[name.casefold()] = name
    assert tests
    print("first", len(names), "repeat", len(tests), flush=True)
    modules = compile_dictionaries(
        {"name": {"terms": list(names.values()), "exceptions": []}},
        server.TEXT_CATEGORIES,
    )
    for mode in ("text", "jpeg"):
        stats = dict(pages=len(tests), missed=0, no_match=0, other_boxes=0)
        start = time.perf_counter()
        for source, target in tests:
            if mode == "jpeg":
                with pdf.open(
                    stream=source, filetype="pdf"
                ) as original, pdf.open() as scan:
                    page = original[0]
                    p = scan.new_page(width=page.rect.width, height=page.rect.height)
                    p.insert_image(
                        p.rect,
                        stream=page.get_pixmap(dpi=125).tobytes("jpeg", jpg_quality=65),
                        keep_proportion=False,
                    )
                    source = scan.tobytes()
            with pdf.open(stream=source, filetype="pdf") as doc:
                page = doc[0]
                lines, failed, opts = server.scan_text_inputs(page, {"name"})
                if failed:
                    raise RuntimeError("OCR failed")
                found, _ = server.scan_page(
                    0, lines, False, {"name"}, modules=modules, **opts
                )
                items = [f for f in found if f["source"] == "Словарь"]
                stats["no_match"] += not items
                for item in items:
                    a, b, c, d = item["box"]
                    if not any(
                        a <= (x + u) / 2 / page.rect.width <= c
                        and b <= (y + v) / 2 / page.rect.height <= d
                        for x, y, u, v in target
                    ):
                        stats["other_boxes"] += 1
                output = server.export_pdf(source, json.loads(json.dumps(items)))
                image = np.asarray(server.page_image(page, 2400).convert("L"))
                missed, _ = inspect_export(output, [target], image)
                stats["missed"] += bool(missed)
        stats["seconds"] = round(time.perf_counter() - start, 2)
        print(mode, stats, flush=True)
        assert stats["missed"] == stats["no_match"] == stats["other_boxes"] == 0, mode


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
