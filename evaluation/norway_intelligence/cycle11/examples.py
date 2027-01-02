"""Render two reported evidence examples from original files after scoring."""
import argparse
import json
from pathlib import Path

from research import ROOT,old,pdf

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,default=ROOT/"raw")
    dest=ap.parse_args().out
    cases=json.loads((dest/"holdout-R.json").read_bytes())["cases"]
    for case in cases:
        folder=ROOT.parent/case["workspace"]
        if folder.parent.parent.name!="raster" or folder.name not in ("DEMO-03","DEMO-05"):
            continue
        refs=[e for e in case["finding"]["regions"] if e["file"]=="source.pdf" and e.get("field") in ("Avdrag","Saldo")]
        path=folder/"source.pdf"
        with pdf.open(path) as doc:
            pg=doc[0]
            for e in refs:
                assert old.revision(path)==e["sha256"]
                pg.draw_rect(pdf.Rect(e["box"])+(-1,-1,1,1),color=(0.1,.4,.6),width=.8)
            clip=pdf.Rect(pg.rect.x0+20,min(e["box"][1] for e in refs)-62,pg.rect.x1-20,
                          max(e["box"][3] for e in refs)+10)
            pg.get_pixmap(matrix=pdf.Matrix(1.7,1.7),clip=clip).save(dest/(folder.name+".png"))
