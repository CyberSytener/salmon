"""Fixed split by source order. No test pages in the candidate archive."""
import json, sys, zipfile, re
from pathlib import Path
from PIL import Image
import io
import pymupdf
import discovery
import layout_modules as lm
import server


def extract(data):
    with pymupdf.open(stream=data,filetype="pdf") as pdf:
        lines,failed = server.page_lines(pdf[0])
        assert not failed
        return lines


# Secondary references transcribed from the headers, separate from primary registry IDs.
ADDITIONAL = {
    "uk11.pdf":"3305113/2024", "uk15.pdf":"6026206/2025",
    "uk22.pdf":"3306360/2024 6031291/2025", "uk25.pdf":"8000024/2026",
    "uk28.pdf":"3305180/2025 6022217/2025", "uk29.pdf":"3300460/2026 3300461/2026 3300462/2026",
    "uk40.pdf":"8002940/2025 8002941/2025", "uk58.pdf":"3201137/2020",
    "uk63.pdf":"6027365/2025", "uk64.pdf":"2412906/2023 1600648/2024",
    "uk66.pdf":"3303685/2025", "uk71.pdf":"2404951/2024", "uk92.pdf":"3315289/2023"
}


def evaluate(root):
    rows = json.loads((root/"sources.json").read_text())
    index,tests = [],[]
    with zipfile.ZipFile(root/"discovery.zip","w",zipfile.ZIP_DEFLATED) as z:
        for row in rows:
            f = row["file"]
            n = int(f[2:-4]) - (100 if f.startswith("us") else 0)
            if n>=18:
                tests.append(row)
                continue
            index.append(dict(file=f,reference=(row["reference"]+" "+ADDITIONAL.get(f,"")).strip(),split="train" if n<10 else "check"))
            z.write(root/f,f)
        z.writestr("index.json",json.dumps(index,indent=2))
    samples = discovery.read_pack((root/"discovery.zip").read_bytes(),extract)
    result = discovery.discover(samples,server.TEXT_CATEGORIES)
    layouts = result["layouts"]
    print(result["reports"],flush=True)
    (root/"approved.json").write_text(json.dumps(dict(version=2,layouts=layouts),indent=2))
    old = json.loads((root/"previous.json").read_bytes())["layouts"]
    copies = root/"copies"
    copies.mkdir(exist_ok=True)
    records = []
    for row in tests:
        name = row["file"]
        ref = row["reference"]
        data = (root/name).read_bytes()
        lines = extract(data)
        page = lm.words(lines)
        # Independent registry match including two-digit year and punctuation variants.
        variants = {ref,ref.replace("/","."),*ADDITIONAL.get(name,"").split()}
        if "/" in ref:
            variants.update([ref[:-4]+ref[-2:],ref[:-4].replace("/",".")+ref[-2:]])
        expected = {i for i,w in enumerate(page) if w.text.rsplit(":",1)[-1].strip("().,:;") in variants}
        if not expected: print("Review reference",name,flush=True)
        def apply(items):
            hits,_,fast = lm.route(lines,items,server.TEXT_CATEGORIES,0,server.LABELS)
            selected = {i for i,w in enumerate(page) for h in hits for a,b,c,d in [h["box"]]
                        if a<=w.x<=c and b<=w.y<=d}
            return hits,selected,fast
        _,before,_ = apply(old)
        hits,selected,fast = apply(old+layouts)
        assert not fast
        out = server.export_pdf(data,hits)
        (copies/name).write_bytes(out)
        with pymupdf.open(stream=out,filetype="pdf") as doc:
            image = Image.open(io.BytesIO(doc.extract_image(doc[0].get_images()[0][0])["image"])).convert("L")
            def black(i):
                return image.crop([round(v*image.size[j%2]) for j,v in enumerate(page[i].box)]).getextrema()==(0,0)
            masked = sum(black(i) for i in expected)
        records.append(dict(file=name,unknown=discovery.unfamiliar(lines,old),expected=len(expected),
                            before=len(before&expected),found=len(expected&selected),extra=len(selected-expected),
                            other=[page[i].text for i in sorted(selected-expected)],masked=masked,complete=bool(expected) and masked==len(expected),fresh=name.startswith("uk") and int(name[2:-4])>=100))
    assert len(tests)==len({r["reference"] for r in tests}) and not ({r["reference"] for r in tests}&{r["reference"] for r in index})
    result["tests"] = records
    (root/"score.json").write_text(json.dumps(result,indent=2))
    for prefix in ("uk","us",""):
        print(prefix,{k:sum(r[k] for r in records if r["file"].startswith(prefix)) for k in records[0] if k not in ("file","other")})
    print([r["file"] for r in records if not r["complete"] or r["extra"]])


if __name__=="__main__":
    evaluate(Path(sys.argv[1]))
