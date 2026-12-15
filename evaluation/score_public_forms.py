"""Check each annotated occurrence on original PDF coordinates and exported pixels."""
import json
from pathlib import Path
import sys
from public_forms_bench import pymupdf,server,save
from PIL import Image
import io

BILLS = {
    "4-156":("INV0000099614","00024"), "4-157":("INV0000099731","00770"),
    "4-158":("INV0000099772","00024"), "4-159":("INV0000099796","00024"),
    "4-160":("INV0000100252","00024"), "12-119":("INV0000100547","00770"),
    "12-120":("INV0000100576","00024"),"12-121":("INV0000100638","00024"),
    "12-122":("INV0000100692","00024"),
}
CHECKS = {
    "4-124":[357,346,350,348,347,354,355,360,359,351,358,352,356],
    "4-125":[352,353],"4-154":[380,378,372,379,381,383,373,385,374,386,386,375,376],
    "12-118":[387,391,393,394,388,395,390,392]
}


def references(page,key):
    words = page.get_text("words")
    if key in BILLS or key in CHECKS:
        expected = BILLS[key] if key in BILLS else [str(100000+n) for n in CHECKS[key]]
        hits = [[i] for i,w in enumerate(words) if w[4] in expected]
        assert [words[i][4] for i, in hits]==list(expected),key
        return words,hits
    hits = [list(range(i,i+2)) for i,w in enumerate(words) if w[4]=="Neil" and words[i+1][4].startswith("Combee")]
    hits += [list(range(i,i+7)) for i,w in enumerate(words) if w[4]=="255" and words[i+6][4].startswith("33830")]
    assert len(hits)==4,key
    return words,hits


def measure(root,mode):
    records = json.loads((root/(mode+".json")).read_bytes())
    totals = dict(documents=len(records),pages=0,seconds=0,cpu=0,calls=0,fields=0,found=0,
                  outside=0,masked=0,partial=0,extra_words=0,template_pages=0)
    copies = root/mode
    copies.mkdir(exist_ok=True)
    by_page = {}
    for row in records:
        path = root/row["file"]
        for k in ("seconds","cpu","calls"):
            totals[k]+=row[k]
        masks = [item for pg in row["pages"] for item in pg["found"]]
        out = server.export_pdf(path.read_bytes(),masks)
        (copies/path.name).write_bytes(out)
        with pymupdf.open(path) as d,pymupdf.open(stream=out,filetype="pdf") as result:
            for page,pg in zip(d,row["pages"],strict=True):
                number,first = path.stem.split("-")
                key = number+"-"+str(int(first)+page.number)
                words,expected = references(page,key)
                truth = {i for group in expected for i in group}
                selected = set()
                outside = 0
                for item in pg["found"]:
                    a,b,c,e = item["box"]
                    ids = {i for i,w in enumerate(words) if a<=(w[0]+w[2])/2/page.rect.width<=c
                           and b<=(w[1]+w[3])/2/page.rect.height<=e}
                    outside += not ids.intersection(truth)
                    selected.update(ids)
                hits = sum(set(group)<=selected for group in expected)
                target = result[page.number]
                image = Image.open(io.BytesIO(result.extract_image(target.get_images()[0][0])["image"])).convert("L")
                def black(i):
                    word = words[i]
                    box = [round(v*image.size[j%2]/page.rect[j%2+2]) for j,v in enumerate(word[:4])]
                    return image.crop(box).getextrema()==(0,0)
                masked = sum(all(black(i) for i in group) for group in expected)
                stats = dict(pages=1,fields=len(expected),found=hits,outside=outside,masked=masked,
                             extra_words=len(selected-truth),partial=int(pg["status"]=="partial"),
                             template_pages=int(pg["status"]=="template"))
                by_page[key]=stats
                for k,v in stats.items():
                    totals[k]+=v
    print(mode,totals,flush=True)
    return dict(totals=totals,pages=by_page)


if __name__=="__main__":
    root = Path(sys.argv[1])
    save(root/"score.json",{k:measure(root,k) for k in ("baseline","fast","newbaseline","newfast","newcombined")})
