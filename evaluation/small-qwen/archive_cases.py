import json, sys, hashlib, re
from pathlib import Path
from zipfile import ZipFile
import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server

root = Path("archive26")
root.mkdir(exist_ok=True)


def annotated(page, fields):
    # Use the training archive's labels, independently of test-page coordinates.
    name = page.search_for(fields["name"])
    client = page.search_for(fields["client"])
    assert len(name) == len(client) == 1
    address = [r for r in page.search_for(fields["address"][0]) if r.y0 > name[0].y0]
    assert address
    return [[list(r) for r in group] for group in (name, address, client)]


def sources(folder, additional):
    with ZipFile(folder / "invoices.zip") as z:
        for row in json.loads(z.read("index.json")):
            if row["split"] == "train" or not row["fields"]:
                source = z.read(row["file"])
                with pdf.open(stream=source, filetype="pdf") as doc:
                    if row["fields"]:
                        yield "train", source, annotated(doc[0], row["fields"])
                    else:
                        yield "control", source, []
    yield from invoice_tests(folder, additional)
    yield from registry_examples()


def invoice_tests(folder, additional):
    for group in ("holdout", "blind-holdout"):
        with ZipFile(folder / (group + ".zip")) as z:
            for name in sorted(z.namelist()):
                yield group, z.read(name), []
    for name in (
        "12-119",
        "12-120",
        "12-121",
        "12-122",
        "4-145",
        "4-156",
        "4-157",
        "4-158",
        "4-159",
        "4-160",
    ):
        yield "additional", (additional / (name + ".pdf")).read_bytes(), []


def registry_examples():
    data = json.loads(Path("registry26/dataset.json").read_bytes())
    for row in data["blind"][:8]:
        doc = pdf.open()
        page = doc.new_page(width=612, height=792)
        targets = []
        for i, s, v, _ in row["fields"]:
            y = 70 + 40 * i
            assert pdf.get_text_length(s, fontsize=10) < 550
            page.insert_text((30, y), s, fontsize=10)
            if i <= 4:
                hits = page.search_for(v)
                assert len(hits) == 1
                targets.append([list(hits[0])])
        yield "registry", doc.tobytes(), targets


def truth(page):
    groups = [[], [], []]
    for x, y, u, v, s, *_ in page.get_text("words"):
        if 140 < (y + v) / 2 < 220 and x < 300:
            groups[int((y + v) / 2 > 161)].append([x, y, u, v])
        if x > 500 and 240 < (y + v) / 2 < 255 and re.fullmatch(r"\d{5}", s):
            groups[2].append([x, y, u, v])
    if not all(groups):
        raise ValueError([len(g) for g in groups])
    return groups


def prepare(folder, additional):
    docs = []
    seen = set()
    for num, (group, source, targets) in enumerate(sources(folder, additional)):
        with pdf.open(stream=source, filetype="pdf") as doc:
            page = doc[0]
            if group not in ("control", "registry"):
                ids = re.findall(r"INV\d+", page.get_text())
                assert len(ids) == 1 and ids[0] not in seen
                seen.add(ids[0])
                if group != "train":
                    targets = truth(page)
            scan = pdf.open()
            p = scan.new_page(width=page.rect.width, height=page.rect.height)
            pix = page.get_pixmap(dpi=125)
            p.insert_image(
                p.rect,
                stream=pix.tobytes("jpeg", jpg_quality=65),
                keep_proportion=False,
            )
            assert not p.get_text()
            path = root / f"{num}.pdf"
            scan.save(path)
            lines, failed = server.page_lines(p)
            if failed or not lines:
                raise ValueError("OCR failed")
            rules = [m["box"] for m in server.scan_page(0, lines, False)[0]]
            fields = []
            for text, spans in lines.values():
                boxes = [b for a, z, b in spans]
                box = [
                    f(b[k] for b in boxes) for k, f in enumerate((min, min, max, max))
                ]
                fields.append([text, box])
            docs.append(
                dict(
                    group=group,
                    targets=targets,
                    fields=fields,
                    rules=rules,
                    sha=hashlib.sha256(source).hexdigest(),
                    scan_sha=hashlib.sha256(path.read_bytes()).hexdigest(),
                    width=p.rect.width,
                    height=p.rect.height,
                )
            )
            print(num, group, len(fields), [len(x) for x in targets], flush=True)
            scan.close()
    (root / "cases.json").write_text(json.dumps(docs))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
