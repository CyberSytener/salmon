from pathlib import Path
import pymupdf as pdf, sys, json, hashlib, re

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server

root = Path("cascade")
spec = {
    "fw9": [0, 14, 17],
    "f8822": [5, 11, 6],
    "f4506t": [0, 5, 6, 14],
    "f2848": [1, 2, 3, 6],
}
cases = []
for n, (form, indices) in enumerate(spec.items()):
    source = root / (form + ".pdf")
    orig = pdf.open(source)
    widgets = list(orig[0].widgets())
    rects = [w.rect for w in widgets]
    template = [list(w.rect) for w in widgets if w.field_type == 7]
    for j, style in enumerate(["text", "scan", "jpeg"]):
        key = form + "-" + style
        doc = pdf.open()
        page = doc.new_page(width=orig[0].rect.width, height=orig[0].rect.height)
        assert orig[0].rect == page.rect
        page.show_pdf_page(page.rect, orig, 0)
        values = [
            ["Alba", "Orin", "Mila"][j]
            + " "
            + ["Riverbell", "Northvale", "Frostbay", "Lakeford"][n],
            f"{41+n*10+j} Amber Ridge Lane",
            f"000-00-{8100+10*n+j}",
            f"202-555-01{10*n+j:02}",
        ]
        gold = []
        for idx, v in zip(indices, values):
            r = rects[idx]
            x = r.x0 + 2
            y = (r.y0 + r.y1) / 2 + 3
            assert pdf.get_text_length(v, fontsize=9) < r.width - 3
            page.insert_text((x, y), v, fontsize=9)
            gold.append([v, [x, y - 7, x + pdf.get_text_length(v, fontsize=9), y + 1]])
        if j:
            pix = page.get_pixmap(dpi=160 if j == 1 else 105)
            doc = pdf.open()
            page = doc.new_page(width=orig[0].rect.width, height=orig[0].rect.height)
            page.insert_image(
                page.rect,
                stream=(
                    pix.tobytes("png")
                    if j == 1
                    else pix.tobytes("jpeg", jpg_quality=60)
                ),
                keep_proportion=False,
            )
        doc.save(root / (key + ".pdf"), deflate=True)
        lines, failed = server.page_lines(page)
        assert not failed and lines
        rules = server.scan_page(0, lines, False)[0]
        fields = []
        boxes = []
        for i, (s, spans) in lines.items():
            for match in re.finditer(r"[^|]+", s):
                part = match[0].strip()
                v = part.split(":", 1)[-1].strip()
                if not v:
                    continue
                start = s.rfind(v, match.start(), match.end())
                b = [box for a, z, box in spans if a < start + len(v) and z > start]
                if not b:
                    continue
                box = [f(p[k] for p in b) for k, f in enumerate([min, min, max, max])]
                fields.append([i, part, v, any(list(m["box"]) == box for m in rules)])
                boxes.append(box)
        print(key, len(lines), len(rules), flush=True)
        cases.append(
            dict(
                key=key,
                gold=gold,
                fields=fields,
                boxes=boxes,
                rules=[m["box"] for m in rules],
                template=template,
                sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            )
        )
(root / "cases.json").write_text(json.dumps(cases))
