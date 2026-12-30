from adapter import *
import server as s
from dataclasses import asdict

packs = s.salmon_packs.load_builtin_packs()
assert len(packs) == 3 and all(
    h["mode"] == "DISABLED" for h in s.saap_hooks.REGISTRY.status().values()
)


def baseline(i, lines):
    hits, _ = s.scan_page(0, lines, False, raster_text=False, review_indirect=True)
    hits.extend(
        s.salmon_packs.scan_lines_with_packs(lines, packs, categories=s.TEXT_CATEGORIES)
    )
    return [ec.adapt_finding_auto(x, document_id=i) for x in hits]


def safe(i, text, lines, base, spans):
    try:
        if spans is None:
            raise ValueError("unavailable")
        return project(i, text, lines, spans), None
    except Exception:
        return [], dict(
            ui="PROCESSING_FAILURE",
            blocked=True,
            masks={e.bounding_box for e in base if e.mandatory or not e.review_only},
        )


def run(g):
    check_pins()
    for i, text in inputs(g):

        def get(ext):
            return read(local / (i + "." + ext))

        lines = dict(get("lines"))
        pred = get("pred")
        t = ms()
        base = baseline(i, lines)
        ev, failure = safe(i, text, lines, base, pred["spans"])
        invalid_spaces = 0
        if failure:
            assert failure["blocked"] and failure["ui"] == "PROCESSING_FAILURE"
            # Offline diagnostic only. Never release or clear the original block.
            valid = []
            for x in pred["spans"]:
                a, b, tag, score = x
                if (
                    0 <= a < b <= len(text)
                    and text[a:b].isspace()
                    and tag in categories
                    and 0 <= score <= 1
                ):
                    invalid_spaces += 1
                else:
                    valid.append(x)
            if not invalid_spaces or "--diagnostic" not in sys.argv:
                raise RuntimeError("blocked detector output")
            ev = project(i, text, lines, valid)
        shared = ms() - t
        mandatory = {e.bounding_box for e in base if e.mandatory}
        fixed = {e.bounding_box for e in base if e.mandatory or not e.review_only}
        for invalid in [
            None,
            [[0, len(text) + 1, "ORG", 0.9]],
            [[0, 1, "DATE", float("nan")]],
        ]:
            _, fail = safe(i, text, lines, base, invalid)
            assert fail["blocked"] and fixed <= fail["masks"]
        save(local / (i + ".evidence"), [asdict(e) for e in ev])
        data = (local / (i + ".pdf")).read_bytes()
        for ctx in [False, True]:
            t = ms()
            review = list(boundary_review(i, lines, ev)) if ctx else []
            masks, pending, conflicts, exempt = plan(base + review, ev, text, ctx)
            dt = ms() - t + shared + pred["dt"]
            for arm in (["pending", "simulated"] if ctx else ["raw"]):
                boxes = masks.union(*pending) if arm == "simulated" else masks
                assert mandatory <= boxes and fixed <= boxes
                items = [dict(page=0, kind="other", box=list(b)) for b in sorted(boxes)]
                t = ms()
                out = s.export_pdf(data, items)
                s.pdf_verify.verify_exported_pdf(out, 1, s.masks_by_page(items, 1))
                (local / (i + "." + arm + ".out")).write_bytes(out)
                save(
                    local / (i + "." + arm + ".result"),
                    dict(
                        boxes=sorted(boxes),
                        pending=[sorted(b) for b in pending],
                        mandatory=sorted(mandatory),
                        blocked=int(bool(failure)),
                        invalidSpaces=invalid_spaces,
                        fixed=len(fixed),
                        conflicts=conflicts,
                        public=exempt,
                        groups=len(pending),
                        dt=dt,
                        export=ms() - t,
                        ram=pred["ram"],
                        detect=pred["dt"],
                    ),
                )
    print(g, "verified", peak())


if __name__ == "__main__":
    run(sys.argv[1])
