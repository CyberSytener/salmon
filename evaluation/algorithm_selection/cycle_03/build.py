"""Select by document properties only. Never call a detector during admission."""

from sources import BASE, CACHE, get, hashlib, json, Counter, Path, re
import sys, unicodedata

sys.path.insert(0, str(BASE.parents[2]))
from evaluation.salmon_benchmark.core import digest, validate, fingerprint, inspect
import pymupdf as pdf, numpy as np, cv2

pdf.TOOLS.mupdf_display_errors(False)
pdf.TOOLS.mupdf_display_warnings(False)


def norm(s):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", s).casefold()))


def save(p, x):
    p.write_text(
        json.dumps(x, indent=2, ensure_ascii=True, allow_nan=False), encoding="utf8"
    )


def image(p, scale=2):
    pix = p.get_pixmap(
        matrix=pdf.Matrix(scale, scale), colorspace=pdf.csGRAY, annots=False
    )
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)


def visual(im):
    v = cv2.resize(im, (33, 32), interpolation=cv2.INTER_AREA)
    return int.from_bytes(np.packbits(v[:, 1:] > v[:, :-1]).tobytes(), "big")


def widgets(p):
    if (
        p.rotation
        or not 320 <= p.rect.width <= 1000
        or not 320 <= p.rect.height <= 1200
    ):
        return []
    items = []
    for w in p.widgets():
        b = w.rect
        if (
            w.field_type == 7
            and not (w.field_value or "").strip()
            and b in p.rect
            and 58 < b.width
            and 10 <= b.height <= 160
        ):
            if not any(b.intersects(other) for other in items):
                items.append(b)
    return sorted(items, key=lambda b: -b.width)


def values(seed):
    n = int(seed[:8], 16)
    return [
        ("ADDRESS", f"{n%980+10} Birch Road"),
        ("EMAIL", f"x{seed[:4]}@t.invalid"),
        ("PHONE", f"{[202,212,415,617,312][n%5]}-555-01{n%100:02}"),
        ("PERSON", "Test " + "".join(chr(65 + int(c, 16)) for c in seed[:6])),
        ("ADDRESS", f"PO Box {n%99999}"),
    ]


def page_for(doc):
    candidates = []
    for j in range(min(8, len(doc))):
        w = widgets(doc[j])
        if len(w) >= 5:
            candidates.append((len(w), j, w))
    if not candidates:
        return None
    for _, j, w in sorted(candidates, reverse=True):
        p = doc[j]
        text = p.get_text()
        if (
            re.search(r"copyright|©|all rights reserved", text, re.I)
            and "Crown copyright" not in text
        ):
            continue
        if not re.search(r"\b(the|name|address|your|date|and|form)\b", text, re.I):
            continue
        im = image(p)
        clean = []
        for b in w:
            x, y, u, v = map(round, [b.x0 * 2, b.y0 * 2, b.x1 * 2, b.y1 * 2])
            if (im[y + 4 : v - 4, x + 4 : u - 4] < 155).mean() < 0.002:
                clean.append(b)
        if len(clean) >= 5:
            return j, clean, im, text
    return None


def render(p, rects, seed):
    doc = pdf.open()
    q = doc.new_page(width=p.rect.width, height=p.rect.height)
    q.show_pdf_page(q.rect, p.parent, p.number)
    blank = image(q)
    entities = []
    regions = []
    for j, ((cat, s), b) in enumerate(zip(values(seed), rects)):
        size = min(
            11, (b.width - 6) / pdf.get_text_length(s, fontsize=1), b.height * 0.68
        )
        if size < 6.7:
            return None
        x = b.x0 + 3
        y = (b.y0 + b.y1) / 2 + size * 0.34
        q.insert_text((x, y), s, fontsize=size)
        regions.append(
            [
                b.x0 / q.rect.width,
                b.y0 / q.rect.height,
                b.x1 / q.rect.width,
                b.y1 / q.rect.height,
            ]
        )
    payload = doc.tobytes(garbage=4, deflate=True, no_new_id=True)
    with pdf.open(stream=payload, filetype="pdf") as check:
        im = image(check[0])
        delta = (blank > 180) & (im < 145)
        h, w = im.shape
        for j, ((cat, s), box) in enumerate(zip(values(seed), regions)):
            a, b, c, d = [round(v * t) for v, t in zip(box, [w, h, w, h])]
            yy, xx = np.nonzero(delta[b:d, a:c])
            if len(xx) < 50 or not check[0].search_for(s):
                return None
            target = [
                (a + int(xx.min())) / w,
                (b + int(yy.min())) / h,
                (a + int(xx.max()) + 1) / w,
                (b + int(yy.max()) + 1) / h,
            ]
            entities.append(
                dict(
                    entity_id=f"e{j}",
                    category=cat,
                    subcategory="test_insert",
                    page=0,
                    bounding_box=target,
                    polygon=None,
                    text_span=None,
                    sensitivity="test",
                    required_action="MASK",
                    annotation_confidence=1,
                    provenance="render_and_difference",
                )
            )
    return payload, entities, regions


def provenance(src, url):
    name = url.split("/")[-1].lower()
    if src == "opm":
        return "personnel_" + re.sub("[^a-z]", "", name.split(".")[0])[:3]
    if src == "dol":
        return "labor_" + name.split("-")[0][:2]
    if src == "uscis":
        return "immigration_" + name[0]
    if src == "courts":
        return "court_" + re.sub("[^a-z]", "", name.split(".")[0])[:2]
    return "tribunal_" + re.sub("[^a-z]", "", name.split(".")[0])[:2]


def build():
    prior = BASE.parents[3] / "small-qwen"
    seen = set()
    texts = set()
    layouts = set()
    visuals = []
    failures = Counter()
    docs = []
    records = []

    def index(p):
        seen.add(digest(p.read_bytes()))
        with pdf.open(p) as doc:
            texts.add(norm(doc[0].get_text()))
            visuals.append(visual(image(doc[0], 0.5)))

    for folder in ("cascade", "archive26"):
        for path in (prior / folder).glob("*.pdf"):
            index(path)
    indexes = [
        CACHE / (s + ".json") for s in ["opm", "dol", "courts", "uscis", "hmcts"]
    ]
    assert all(f.exists() for f in indexes)
    for row in sorted(
        [r for f in indexes for r in json.loads(f.read_bytes())],
        key=lambda r: r["sha256"],
    ):
        src = row["source"]
        key = row["sha256"]
        if key in seen:
            failures["sha"] += 1
            continue
        raw = get(row["url"])
        assert digest(raw) == key
        try:
            with pdf.open(stream=raw, filetype="pdf") as doc:
                if doc.needs_pass or doc.embfile_count():
                    failures["locked_or_embedded"] += 1
                    continue
                entry = page_for(doc)
                if not entry:
                    failures["no_eligible_page"] += 1
                    continue
                j, boxes, blank, text = entry
                t = norm(text)
                sig = visual(blank)
                layout = tuple(tuple(round(a / 5) for a in b) for b in boxes[:8])
                if t in texts or not t:
                    failures["text"] += 1
                    continue
                if layout in layouts:
                    failures["geometry"] += 1
                    continue
                if any((sig ^ v).bit_count() <= 70 for v in visuals):
                    failures["visual"] += 1
                    continue
                p = doc[j]
                got = render(p, boxes, key)
                if not got:
                    failures["pixel_or_fit"] += 1
                    continue
                payload, entities, regions = got
                ident = key[:16]
                uk = src == "hmcts"
                d = dict(
                    document_id=ident,
                    source_id=src,
                    family_id=provenance(src, row["url"]),
                    supplier_id=src,
                    original_id=ident,
                    language="en",
                    country="GB" if uk else "US",
                    document_type="public_blank_stress",
                    modality="native_pdf",
                    license=(
                        "OGL-3.0-local" if uk else "US-federal-form-local-research-only"
                    ),
                    source_reference=row["url"],
                    content_sha256=digest(payload),
                    split="FINAL_HOLDOUT",
                    annotation_version="1.0",
                    annotation_method="programmatic",
                    annotation_quality="pixel_checked",
                    pages=[dict(width=p.rect.width, height=p.rect.height)],
                    entities=entities,
                    protected_regions=[
                        dict(page=0, bounding_box=e["bounding_box"]) for e in entities
                    ],
                    public_regions=[],
                )
                docs.append(d)
                records.append(dict(**row, page_index=j, slots=regions, id=ident))
                (CACHE / (ident + ".pdf")).write_bytes(payload)
                seen.add(key)
                texts.add(t)
                layouts.add(layout)
                visuals.append(sig)
        except (ValueError, RuntimeError, TypeError, OverflowError):
            failures["parse"] += 1
    manifest = dict(version="1.0", tier="SEALED_HOLDOUT", documents=docs)
    validate(manifest, fingerprint(manifest))
    save(CACHE / "annotations.json", manifest)
    summary = dict(
        inspect(manifest),
        rejected=failures,
        by_source=Counter(d["source_id"] for d in docs),
        groups=Counter(d["family_id"] for d in docs),
    )
    print(summary)
    save(BASE / "inventory.json", summary)
    save(BASE / "originals.json", records)


if __name__ == "__main__":
    build()
