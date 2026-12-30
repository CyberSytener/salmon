from ctx import *
import server as s
from fields import rect
from choose import overlap

g, *models = sys.argv[1:]
packs = s.salmon_packs.load_builtin_packs()
assert len(packs) == 3 and all(
    x["mode"] == "DISABLED" for x in s.saap_hooks.REGISTRY.status().values()
)


def project(pred):
    result = []
    off = 0
    for text, sp in lines.values():
        for a, b, kind in pred:
            if a >= off + len(text) or b <= off:
                continue
            box = rect(sp, a - off, b - off)
            if not box:
                continue
            tag = {
                "FULLNAME": "name",
                "PERSON": "name",
                "EMAIL": "contact",
                "TELEPHONENUM": "contact",
                "PHONE NUMBER": "contact",
                "ADDRESS": "address",
                "STREET": "address",
                "IBAN": "financial",
                "AMOUNT": "financial",
                "ID_DOC": "identifier",
            }.get(kind.upper(), "other")
            result.append([tag, box, False])
        off += len(text) + 1
    return result


for i, item in inputs(g + "-doc"):

    def get(k):
        return read(work / (i + "." + k))

    z = get("native")
    lines = {int(k): z["lines"][k] for k in sorted(z["lines"], key=int)}
    assert "\n".join(a for a, b in lines.values()) == item["text"]
    t = ms()
    hits, _ = s.scan_page(0, lines, False, raster_text=False, review_indirect=True)
    hits.extend(
        s.salmon_packs.scan_lines_with_packs(lines, packs, categories=s.TEXT_CATEGORIES)
    )
    common = []
    for h in hits:
        b = [h["kind"], list(h["box"]), False]
        if not h.get("reviewOnly") and b not in common:
            common.append(b)
    shared = ms() - t
    for m in models:
        p = get("native.small" if m == "n6" else m)
        t = ms()
        boxes = common.copy()
        extra = p["boxes"] if m == "n6" else project(p["pred"])
        for b in extra:
            if not any(overlap(b[1], v[1]) >= 0.98 for v in boxes):
                boxes.append(b)
        dt = ms() - t + p["dt"] + shared
        masks = [dict(page=0, kind=k, box=b) for k, b, _ in boxes]
        t = ms()
        data = s.export_pdf((work / (i + ".pdf")).read_bytes(), masks)
        s.pdf_verify.verify_exported_pdf(data, 1, s.masks_by_page(masks, 1))
        (work / (i + "." + m + ".out")).write_bytes(data)
        save(
            work / (i + "." + m + ".pred"),
            dict(
                boxes=boxes,
                dt=dt,
                model=p["dt"],
                shared=shared,
                export=ms() - t,
                extract=z["dt"],
                base=len(common),
            ),
        )
print("verified", g, models, peak())
