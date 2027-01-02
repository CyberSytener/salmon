"""Render local, directly inspectable crops from immutable PDFs after scoring."""
import argparse
import base64
import csv
import html
import io
import json
from pathlib import Path
from PIL import Image,ImageDraw
from adapter import ROOT,pdf,revision

esc=html.escape


def draw(path,number,refs):
    with pdf.open(path) as d:
        pg=d[number-1]
        rect=pdf.Rect(refs[0]["box"])
        for ev in refs[1:]:
            rect |= pdf.Rect(ev["box"])
        rect=(rect+(-42,-15,16,15)) & pg.rect
        pix=pg.get_pixmap(clip=rect,matrix=pdf.Matrix(1.55,1.55))
        img=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
        pen=ImageDraw.Draw(img)
        for ev in refs:
            if ev.get("field"):
                x,y,u,v=ev["box"]
                pen.rectangle((1.55*x-pix.x,1.55*y-pix.y,1.55*u-pix.x,1.55*v-pix.y),outline="#25687e",width=1)
        buf=io.BytesIO()
        img.save(buf,format="PNG",optimize=True)
        return base64.b64encode(buf.getvalue()).decode()


def render(dest):
    parts=["<!doctype html><meta charset=utf-8><title>Cycle 10 source regions</title>",
           "<style>body{font:16px system-ui;max-width:72rem;margin:2rem auto;padding:1rem}img{max-width:100%;height:auto}code{overflow-wrap:anywhere}section{border-top:1px solid #999}figure{margin:1rem 0}</style>",
           "<h1>Cycle 10 source regions</h1><p>Fictional sources. Box outlines locate the original evidence. Each amount is a signed difference in source currency. Held candidates require visual review. The raster FIRM-06 bank difference is a known false alert.</p>"]
    for split in ("history","dev","holdout"):
        runs={m:json.loads((dest/f"{split}-{m}.json").read_bytes())["cases"] for m in "ABC"}
        for index,case in enumerate(runs["B"]):
            folder=ROOT.parent/case["workspace"]
            s=case["finding"]["scope"]
            parts.append("<section><h2>"+esc(case["workspace"])+"</h2><p>"+esc(" · ".join(s[k] for k in ("workflow","account","ref","currency","close")))+"</p>")
            refs={}
            for m in "ABC":
                f=runs[m][index]["finding"]
                parts.append("<p><b>"+m+"</b> "+esc(" · ".join(str(v) for v in (f["status"],f["delta"] or "—",f["currency"] or "",f["reason"])))+"</p>")
                for ev in f["regions"]:
                    key=(ev["file"],ev.get("page"),ev.get("row"),ev.get("field"))
                    refs.setdefault(key,[])
                    if ev not in refs[key]:
                        refs[key].append(ev)
            for name in sorted({k[0] for k in refs}):
                p=folder/name
                items=[ev for k,ls in refs.items() if k[0]==name for ev in ls]
                parts.append("<p><strong>"+esc(name)+"</strong> <code>"+revision(p)+"</code></p>")
                if p.suffix==".pdf":
                    for page in sorted({e["page"] for e in items}):
                        region=[e for e in items if e.get("field") and e["page"]==page] or [e for e in items if e["page"]==page]
                        data=draw(p,page,region)
                        parts.append(f'<figure><figcaption>Page {page}</figcaption><img alt="Original source region" src="data:image/png;base64,{data}"></figure>')
                        parts.append("<p>"+esc(" · ".join(e["field"]+" "+e["raw"]+
                            (" → "+e["normalized"] if "normalized" in e else "") for e in region if "field" in e))+"</p>")
                elif p.suffix==".csv":
                    with p.open(encoding="utf8",newline="") as stream:
                        rows=list(csv.reader(stream,delimiter=";"))
                    for n in sorted({e["row"] for e in items}):
                        parts.append("<p>Row "+str(n)+" · "+esc(" | ".join(rows[n-1]))+"</p>")
            parts.append("</section>")
    (dest/"regions.html").write_text("\n".join(parts),encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    render(p.parse_args().out)

