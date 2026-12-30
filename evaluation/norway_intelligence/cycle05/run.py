from policy import *
import server as s

packs = s.salmon_packs.load_builtin_packs()
assert len(packs) == 3 and all(
    v["mode"] == "DISABLED" and not v["registered"]
    for v in s.saap_hooks.REGISTRY.status().values()
)


def base_hits(i, lines, scan):
    hits, _ = s.scan_page(0, lines, False, raster_text=scan, review_indirect=True)
    hits.extend(
        s.salmon_packs.scan_lines_with_packs(lines, packs, categories=s.TEXT_CATEGORIES)
    )
    return [ec.adapt_finding_auto(h, document_id=i, ocr_used=scan) for h in hits]


def evaluate(i, info):
    scan = info["scan"]
    pdf = work / (i + ".pdf")
    src = work / (i + ".lines")
    z = read(src)
    d = read(work / (i + ".pred"))
    assert digest(pdf) == info["sha"] and digest(src) == d["source"]
    lines = dict(z["lines"])
    text = "\n".join(l for l, sp in lines.values())
    start = ms()
    base = base_hits(i, lines, scan)
    fixed = {e.bounding_box for e in base if e.mandatory or not e.review_only}
    mandatory = {e.bounding_box for e in base if e.mandatory}
    common = dict(
        fixed=sorted(fixed),
        mandatory=sorted(mandatory),
        peak=d["ram"],
        extract=z["dt"],
        detect=d["dt"],
        release=False,
    )

    def fail(reason):
        return dict(
            **common, failed=reason, masks=sorted(fixed), pending=[], decisions=None
        )

    try:
        if z["failed"]:
            raise ValueError("OCR")
        ev, spaces = normalize(i, text, lines, d["pred"], scan)
    except Exception as ex:
        print("BLOCK", i, type(ex).__name__)
        return {a: fail("PROCESSING_FAILURE") for a in ("raw", "c04", "c05")}
    save(work / (i + ".whitespace"), spaces)
    dt = ms() - start + d["dt"]
    results = {}
    for arm in ("raw", "c04", "c05"):
        t = ms()
        try:
            if arm == "c05":
                masks, pending, conflicts = policy(i, lines, base, ev, scan)
            else:
                review = list(old.boundary_review(i, lines, ev)) if arm == "c04" else []
                masks, pending, conflicts, _ = old.plan(
                    base + review, ev, text, arm == "c04"
                )
            elapsed = dt + ms() - t
            assert fixed <= masks
            n = count_decisions(lines, base, pending)
            results[arm] = dict(
                **common,
                failed="",
                masks=sorted(masks),
                pending=[sorted(g) for g in pending],
                decisions=n,
                conflicts=conflicts,
                dt=elapsed,
                spaces=len(spaces)
            )
        except Exception as ex:
            print("BLOCK", i, arm, type(ex).__name__)
            results[arm] = fail("PROCESSING_FAILURE")
    # Share identical exports only within the same document, keyed by all coordinates.
    outputs = {}
    for arm, r in results.items():
        if r["failed"]:
            continue
        for stage in ("preview", "confirm"):
            b = set(map(tuple, r["masks"]))
            if stage == "confirm":
                b.update(tuple(x) for g in r["pending"] for x in g)
            assert fixed <= b
            key = tuple(sorted(b))
            if key not in outputs:
                try:
                    t = ms()
                    items = [dict(page=0, kind="other", box=list(x)) for x in key]
                    data = s.export_pdf(pdf.read_bytes(), items)
                    s.pdf_verify.verify_exported_pdf(data, 1, s.masks_by_page(items, 1))
                    dest = i + "." + str(len(outputs)) + ".out"
                    outputs[key] = dict(path=dest, boxes=key, export=ms() - t)
                    (work / dest).write_bytes(data)
                except Exception:
                    results[arm] = fail("EXPORT_FAILURE")
                    break
            r[stage] = outputs[key]
    return results


if __name__ == "__main__":
    check_pins()
    group = sys.argv[1]
    for i, info in read(here5 / (group + ".json"))["ids"].items():
        r = evaluate(i, info)
        save(work / (i + ".arms"), r)
        if group == "dev":
            print({a: (x["decisions"], len(x["pending"])) for a, x in r.items()})
    print("finished", group, peak())
