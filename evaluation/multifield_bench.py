"""First-page form tests. References taken from native invoice text order, independent of learned coordinates."""
from pathlib import Path
from itertools import combinations
import json, sys, io, re, zipfile
from PIL import Image
import pymupdf
import discovery, form_learning as fl, layout_modules as lm, server


def extract(data):
    with pymupdf.open(stream=data,filetype="pdf") as pdf:
        lines,failed = server.page_lines(pdf[0])
        assert not failed
        return lines


def invoice(data):
    with pymupdf.open(stream=data,filetype="pdf") as pdf:
        raw = pdf[0].get_text()
    rows = [" ".join(s.split()) for s in raw.splitlines()]
    assert rows[0]=="Client Number" and rows[3].startswith("INV")
    address = []
    for row in rows[11:16]:
        address.append(row)
        if re.search(r"FL \d{5}$",row):
            break
    # The native text layer lists the subtotal and total above their captions.
    # Time-sheet annotations may follow the captions in the extraction order.
    before,caption,after = raw.partition("Subtotal")
    assert caption and after.strip().startswith("Total")
    total = before.strip().splitlines()[-1].strip()
    assert re.fullmatch(r"\$[\d,.]+",total)
    return rows[3],dict(name=rows[4],date=rows[5],address=[" ".join(address),1],
                        amount=[total,-1],
                        client=re.findall(r"(?m)^\d{5}$",raw)[0])


def build(root,prior):
    rows = []
    used = set()
    with zipfile.ZipFile(root/"invoices.zip","w",zipfile.ZIP_DEFLATED) as archive:
        for name in ("A1-153","A1-154","A13-55","B4-128","B4-129",
                     "A2-60","A2-61","A13-65","A15-11","uk00","us101"):
            filename = name+".pdf"
            is_bill = name[0] in "AB"
            path = (root if is_bill else prior)/filename
            fields = {}
            if is_bill:
                key,fields = invoice(path.read_bytes())
                assert key not in used
                used.add(key)
            rows.append(dict(file=filename,fields=fields,split="train" if len(rows)<5 else "check"))
            archive.write(path,filename)
        archive.writestr("index.json",json.dumps(rows,indent=2))
    pack = discovery.read_pack((root/"invoices.zip").read_bytes(),extract)
    result = discovery.discover(pack,server.TEXT_CATEGORIES)
    print(result["reports"],flush=True)
    return result,used


def test(root,prior,blind=False):
    prefix = "blind-" if blind else ""
    result,used = build(root,prior)
    previous = json.loads((prior/"layouts-8.json").read_bytes())["layouts"]
    layouts = result["layouts"]
    (root/"invoice-layouts.json").write_text(json.dumps(dict(version=2,layouts=layouts),indent=2))
    pages,refs,names = [],[],[]
    details = []
    copies = root/(prefix+"copies")
    copies.mkdir(exist_ok=True)
    with zipfile.ZipFile(root/(prefix+"holdout.zip"),"w",zipfile.ZIP_DEFLATED) as holdout:
        for f in sorted(root.glob("C*-*.pdf")):
            if (int(f.stem[1:].split("-")[0])>=8)!=blind:
                continue
            if f.stem.startswith("C6-"):  # Re-publication of B12
                continue
            data = f.read_bytes()
            key,fields = invoice(data)
            assert key not in used
            used.add(key)
            holdout.write(f,f.name)
            lines = extract(data)
            pages.append(lines)
            names.append(f.name)
            refs.append(fields)
            words = lm.words(lines)
            hits,_,fast = lm.route(lines,layouts,server.TEXT_CATEGORIES,0,server.LABELS)
            assert not fast
            combined,_,skip = lm.route(lines,previous+layouts,server.TEXT_CATEGORIES,0,server.LABELS)
            assert not skip and {tuple(x["box"]) for x in hits} <= {tuple(x["box"]) for x in combined}
            exported = server.export_pdf(data,hits)
            (copies/f.name).write_bytes(exported)
            with pymupdf.open(stream=exported,filetype="pdf") as pdf:
                img = Image.open(io.BytesIO(pdf.extract_image(pdf[0].get_images()[0][0])["image"])).convert("L")
            def black(i):
                return img.crop([round(v*img.size[j%2]) for j,v in enumerate(words[i].box)]).getextrema()==(0,0)
            expected = {k:set(fl.locate(words,v)) for k,v in fields.items()}
            assert all(expected.values()),(f.name,fields,expected)
            found = {item["rules"][0]["field"]:{i for h in hits if h["layoutId"]==item["id"]
                      for i,w in enumerate(words) if h["box"][0]<=w.x<=h["box"][2] and h["box"][1]<=w.y<=h["box"][3]}
                     for item in layouts}
            correct = {field:ids==found.get(field,set()) and all(black(i) for i in ids)
                       for field,ids in expected.items()}
            others = set(range(len(words)))-set.union(*expected.values())
            extra = len(set().union(*found.values()) & others)
            details.append(dict(file=f.name,correct=correct,extra=extra))
    links = fl.relationships(pages,layouts)
    truth = {(i,j) for i,j in combinations(range(len(refs)),2)
             if refs[i]["name"].casefold()==refs[j]["name"].casefold()}
    pred = {(r["left"],r["right"]) for r in links}
    result.update(documents=details,links=links,summary=dict(pages=len(names),
          scores={k:sum(d["correct"][k] for d in details) for k in refs[0]},
          extra=sum(d["extra"] for d in details),tp=len(truth&pred),fp=len(pred-truth),
          fn=len(truth-pred),review=sum(r["review"] for r in links)))
    (root/(prefix+"metrics.json")).write_text(json.dumps(result,indent=2))
    print(result["summary"])
    print([r for r in details if not all(r["correct"].values())][:2])


if __name__=="__main__":
    test(Path(sys.argv[1]),Path(sys.argv[2]),"--blind" in sys.argv)
