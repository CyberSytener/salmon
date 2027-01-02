"""Fictional visual sources and positional annotations. Only build into an empty panel."""
import csv
import hashlib
import io
import json
from pathlib import Path

import pymupdf as pdf
from PIL import Image, ImageEnhance

ROOT = Path(__file__).resolve().parent
PANEL = ROOT / "panel"


def save(path, data):
    path.write_bytes(json.dumps(data, indent=2, ensure_ascii=False).encode("utf8"))


def render(folder, name, title, meta, headers, rows, style, raster, degradation):
    doc = pdf.open()
    page = doc.new_page(width=880, height=420)
    page.insert_text((34, 33), title, fontsize=18)
    for i, (label, value) in enumerate(meta):
        page.insert_text((38, 65+i*22), f"{label}: {value}", fontsize=12)
    y = 170 if style == "register" else 205
    width = 810 / len(headers) if headers else 1
    anchors = []
    for i, col in enumerate(headers):
        x = 30 + i*width
        page.insert_text((x, y), col, fontsize=12)
        for j, row in enumerate(rows):
            value = row[col]
            base = y+34+j*31
            if degradation == "stagger" and j == 1 and col == "Avdrag":
                base += 12
            if value:
                page.insert_text((x, base), value, fontsize=11)
                anchors.append(dict(row=j+1, field=col, raw=value,
                                    box=[x-2, base-14, x+width-3, base+4]))
    if headers:
        page.draw_line((29,y+7),(846,y+7),color=(0.5,0.5,0.5))
    if raster:
        pix = page.get_pixmap(matrix=pdf.Matrix(2,2))
        im = Image.frombytes("RGB", (pix.width,pix.height), pix.samples)
        if degradation == "rotate":
            im = im.rotate(1.0, Image.Resampling.BICUBIC, fillcolor="white")
        if degradation == "faint":
            im = ImageEnhance.Contrast(im).enhance(0.21)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=22 if degradation=="jpeg" else 85)
        doc = pdf.open()
        doc.new_page(width=880,height=420).insert_image(page.rect,stream=buf.getvalue())
    doc.save(folder / name, no_new_id=True, deflate=True)
    return anchors


def build(index, split, flow, fault, negative, raster):
    entity = f"FIRM-{index:02}"
    cur = "EUR" if negative else "NOK"
    year = 2025 if negative else 2026
    end = f"{year}-12-31"
    nxt = str(year+1)
    acct, ref = {"bank":("1920","BK-21"),"loan":("2291","LN-34"),"cutoff":("6790","FA-56")}[flow]
    folder = PANEL / split / ("raster" if raster else "native") / "packs" / entity
    folder.mkdir(parents=True)
    scope=dict(entity=entity,account=acct,ref=ref,close=end,start=f"{year}-01-01",
               next_end=nxt+"-12-31",currency=cur,workflow=flow)
    save(folder/"scope.json",scope)
    amount = {"bank":"19 100,00" if negative else "18 000,25",
              "loan":"12 100,00" if negative else "100,00","cutoff":"8 234,50"}[flow]
    posted=nxt+"-01-21" if flow=="cutoff" and not negative else end
    cols=["entity","account","currency","close","ref","posted","amount"]
    with (folder/("ledger.csv" if flow=="cutoff" else "trial.csv")).open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f,delimiter=";")
        w.writerow(cols)
        target=[entity,acct,cur,end,ref,posted,amount]
        for pos,wrong in [(1,"1111"),(2,"USD"),(3,f"{year-1}-12-31")]:
            row=target.copy()
            row[pos]=wrong
            w.writerow(row)
        w.writerow(target)
    style="register" if split=="holdout" else "list"
    meta=[("Føretak" if split=="holdout" else "Foretak",entity),("Periode",end)]
    aux={}
    if flow=="bank":
        head=["Konto","Referanse","Valuta","Saldo","Gebyr"]
        vals=[[acct,ref,cur,"19.100,00","100,00"]]
        if fault=="glyph":
            vals[0][3]="19.1O0,00"
        title="Kontoutdrag ved årsslutt" if split=="holdout" else "Bankoversikt"
    elif flow=="loan":
        head=["Konto","Referanse","Valuta","Forfall","Avdrag","Rente"]
        vals=[[acct,ref,cur,nxt+"-02-01","7 000,25","91,00"],
              [acct,ref,cur,nxt+"-09-01","5.099,75","88,00"],
              [acct,ref,cur,str(year+2)+"-01-01","4 000,00","66,00"]]
        title="Terminliste" if split=="holdout" else "Nedbetalingsoversikt"
        aux["agreement.pdf"]=render(folder,"agreement.pdf","Avtale om nedbetaling",
            meta+[("Instrument",ref),("Plan","P-42"),("Konto",acct),("Valuta",cur)],[],[],style,raster,fault)
        meta.append(("Plan","P-42"))
    else:
        head=["Konto","Referanse","Valuta","Fakturadato","Frå","Til","Sum"]
        vals=[[acct,ref,cur,nxt+"-01-15",f"{year}-12-01",
               "" if fault=="missing" else f"{year}-12-20","8 234,50"]]
        title="Rekning for tenester" if split=="holdout" else "Leverandørfaktura"
    rows=[dict(zip(head,r)) for r in vals]
    distract=dict(rows[0],Konto="1911",Referanse="XX-77",Valuta="USD")
    rows.insert(0,distract)
    if split=="holdout":
        head=head[2:]+head[:2]
    aux["source.pdf"]=render(folder,"source.pdf",title,meta,head,rows,style,raster,fault)
    return folder,aux


if __name__=="__main__":
    if PANEL.exists():
        raise SystemExit("panel already exists")
    annotations={}
    cases=[("dev",f,"clean",False) for f in ("bank","loan","cutoff")]
    cases += [("holdout",f,d,n) for f,d,n in [
        ("bank","rotate",False),("bank","faint",True),("bank","glyph",False),
        ("loan","jpeg",False),("loan","clean",True),("loan","stagger",False),
        ("cutoff","clean",False),("cutoff","rotate",True),("cutoff","missing",False)]]
    for idx,case in enumerate(cases,1):
        for raster in (False,True):
            folder,boxes=build(idx,*case,raster)
            annotations[folder.relative_to(ROOT).as_posix()]=boxes
    save(ROOT/"annotations.json",annotations)
    save(ROOT/"freeze.json",{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted(PANEL.rglob("*")) if p.is_file()})

