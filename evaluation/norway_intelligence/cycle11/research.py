"""Single-process, per-case adapters for the frozen local experiment."""
import math
import sys
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pymupdf as pdf

ROOT=Path(__file__).resolve().parent
TEN=ROOT.parent/"cycle10"
sys.path.insert(0,str(TEN))
import adapter as old

NEW_ROOTS={ROOT/"panel"/split/form/"packs" for split in ("dev","holdout") for form in ("native","raster")}
ROOTS=old.ALLOWED | NEW_ROOTS
need=old.require


def midpoint(word):
    return (word[1]+word[3])/2


def anchored(path,page,rows,scope,refs):
    columns={"bank":"Konto Referanse Valuta Saldo Gebyr","loan":"Konto Referanse Valuta Forfall Avdrag Rente",
             "cutoff":"Konto Referanse Valuta Fakturadato Frå Til Sum"}[scope["workflow"]].split()
    headers=[i for i,row in enumerate(rows) if sorted(w[4] for w in row)==sorted(columns)]
    need(len(headers)==1,"unresolved column header")
    idx=headers[0]
    starts=rows[idx]
    by_col={key:[] for key in columns}
    for row in rows[idx+1:]:
        for w in row:
            eligible=[h for h in starts if h[0]<=w[0]+3]
            need(eligible,"outside column")
            h=eligible[-1]
            hi=starts.index(h)+1
            need(hi==len(starts) or w[2]<starts[hi][0]-2,"overlapping columns")
            by_col[h[4]].append(w)
    centers=sorted(midpoint(w) for w in by_col["Konto"])
    need(centers,"no row anchors")
    gaps=[b-a for a,b in zip(centers,centers[1:])]
    need(all(g>12 for g in gaps),"ambiguous account anchors")
    cells=[{} for _ in centers]
    for key,words in by_col.items():
        for w in words:
            distances=sorted((abs(midpoint(w)-y),i) for i,y in enumerate(centers))
            distance,i=distances[0]
            bound=min([40]+gaps)*0.43
            need(distance<=bound and (len(distances)==1 or distances[1][0]-distance>=3),"ambiguous row band")
            cells[i].setdefault(key,[]).append(w)
    hits=[]
    for row in cells:
        need(set(row)==set(columns),"missing bound cell")
        record={}
        for k,words in row.items():
            words.sort(key=lambda w:w[0])
            need(max(map(midpoint,words))-min(map(midpoint,words))<3,"multiple lines in one cell")
            need(all(b[0]>=a[2]-1 for a,b in zip(words,words[1:])),"overlapping values")
            record[k]=old.evidence(path,page,words,k)
        if all(record[k]["raw"]==scope[v] for k,v in (("Konto","account"),("Valuta","currency"),("Referanse","ref"))):
            hits.append(record)
            refs.extend(record.values())
    need(hits,"no scoped row")
    return hits


def visible_text(page):
    need(not page.rotation and not page.first_annot and not page.first_widget,"unsupported page features")
    traces=page.get_texttrace()
    need(traces and all(t["type"]==0 and t["opacity"]==1 and t["color"] in (0,(0,), (0,0,0))
                        for t in traces),"non-visible or unsupported text paint")
    fonts=page.get_fonts()
    need(all(f[2]=="Type1" and f[3] in ("Helvetica","Helvetica-Bold","Times-Roman","Courier") for f in fonts),
         "outside supported text profile")
    log=page.get_bboxlog()
    for t in traces:
        rect=pdf.Rect(t["bbox"])
        need(not any(kind in ("fill-path","fill-image","fill-shade","ignore-text") and rect.intersects(box)
                     for kind,box in log[t["seqno"]+1:]),"occluded native text")
    return page.get_text("words")


def original_words(folder,scope,source,page,links):
    name=scope.get("renditions",{}).get(source.name)
    need(name and Path(name).name==name and name.endswith(".origin"),"no bound native original")
    p=folder/name
    need(p.is_file() and p.resolve()==p,"missing or foreign original")
    log=page.get_bboxlog()
    imgs=page.get_images(full=True)
    need(len(log)==1 and log[0][0]=="fill-image" and len(imgs)==1 and imgs[0][1]==0 and
         not page.first_annot and not page.first_widget and not page.rotation,"unsupported scan composition")
    box=pdf.Rect(log[0][1])
    need(all(abs(a-b)<0.01 for a,b in zip(page.rect,box)),"incomplete raster coverage")
    width,height=imgs[0][2:4]
    scale=width/page.rect.width
    need(width*height<=8_000_000 and 1<=scale<=4 and math.isclose(height/page.rect.height,scale),"unsupported raster scale")
    with pdf.open(p) as doc:
        need(len(doc)==1 and doc[0].rect==page.rect,"original page mismatch")
        ref=doc[0]
        words=visible_text(ref)
        mat=pdf.Matrix(scale,scale)
        # Compare final painted pages, including all visible material.
        need(page.get_pixmap(matrix=mat).samples==ref.get_pixmap(matrix=mat).samples,"full-page pixels differ")
        links[source.name]=dict(file=name,sha256=old.revision(p),pixel_size=[width,height])
        return words


def predict(folder,method):
    need(folder.parent in ROOTS and folder.resolve()==folder,"workspace boundary")
    with patch.object(old,"ALLOWED",ROOTS):
        scope=old.validate(folder)
        if method=="B":
            result=old.run_case(folder,"B")
        else:
            scans=[]
            links={}
            def words(page):
                path=Path(page.parent.name)
                if page.get_text("words"):
                    return visible_text(page),False
                scans.append(path.name)
                need(method=="R","scan needs original evidence")
                return original_words(folder,scope,path,page,links),True
            with patch.object(old,"grid",anchored),patch.object(old,"read_words",words):
                result=old.run_case(folder,"B")
            result["scan"] |= bool(scans)
            result["witnesses"]=links
            for source in scans:
                if not any(e["file"]==source and "page" in e for e in result["regions"]):
                    with pdf.open(folder/source) as doc:
                        result["regions"].append(dict(file=source,sha256=old.revision(folder/source),page=1,box=list(doc[0].rect)))
            for ev in result["regions"]:
                if ev["file"] in links:
                    ev["native_origin"]=links[ev["file"]]
    delta=result["delta"]
    result["extraction"]="UNRESOLVED" if delta is None else "BOUND"
    result["candidate"]=None if delta is None else ("MATCH" if Decimal(delta)==0 else "DISCREPANCY")
    result["reviewer_confirmation"]=None
    result["queue"]=result["scan"] or result["candidate"]!="MATCH"
    return result
