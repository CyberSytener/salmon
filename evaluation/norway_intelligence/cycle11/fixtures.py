"""Deterministic fictional source material. Never consumed by the adapter."""
import csv
import hashlib
import json
from pathlib import Path
import pymupdf as pdf

ROOT=Path(__file__).resolve().parent
def save(path,data):
    path.write_bytes(json.dumps(data,indent=2,ensure_ascii=False).encode())

def write_case(split,index,flow,mode,control,form):
    entity=f"DEMO-{index:02d}"
    folder=ROOT/"panel"/split/form/"packs"/entity
    folder.mkdir(parents=True)
    account,ref={"bank":("1932","BK-36"),"loan":("2284","LN-14"),"cutoff":("6712","FA-28")}[flow]
    year=2024 if control else 2027
    currency="EUR" if control else "NOK"
    end=f"{year}-12-31"
    nextyear=str(year+1)
    binding=dict(entity=entity,account=account,ref=ref,currency=currency,close=end)
    scope=dict(**binding,workflow=flow,start=f"{year}-01-01",next_end=nextyear+"-12-31",renditions={})
    fields=["entity","account","ref","currency","close","posted","amount"]
    booked={"bank":"23 400,80" if control else "22 399,75",
            "loan":"16.000,50" if control else "500,00","cutoff":"6 251,55"}[flow]
    posted=nextyear+"-01-14" if flow=="cutoff" and not control else end
    record=dict(**binding,posted=posted,amount=booked)
    with (folder/("ledger.csv" if flow=="cutoff" else "trial.csv")).open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fields,delimiter=";")
        writer.writeheader()
        for row in (dict(record,currency="USD"),dict(record,account="1090"),record,dict(record,close="2020-12-31")):
            writer.writerow(row)
    meta=[("Føretak",entity),("Periode",end)]
    common=dict(Konto=account,Referanse=ref,Valuta=currency)
    annotations=[]
    def render(name,title,metadata,columns,rows):
        doc=pdf.open()
        pg=doc.new_page(width=820,height=460)
        pg.insert_text((39,39),title if split=="holdout" else "Prøveskjema",fontsize=17,fontname="hebo")
        for i,(k,v) in enumerate(metadata):
            pos=(40,72+i*22)
            if split=="holdout" and flow=="cutoff":
                pos=(390 if i==0 else 48,85+i*26)
            pg.insert_text(pos,f"{k}: {v}",fontsize=12)
        xs=[34+int(756*i/len(columns)) for i in range(len(columns))]
        top={"bank":154,"loan":208,"cutoff":192}[flow] if split=="holdout" else 175
        if split=="holdout" and columns:
            pg.draw_line((29,top+7),(792,top+7),color=(0.4,0.4,0.4))
            if flow=="loan":
                for j in range(len(rows)):
                    pg.draw_line((29,top+55+j*38),(792,top+55+j*38),color=(0.8,0.8,0.8))
            if flow=="bank":
                pg.draw_rect(pdf.Rect(27,top-16,791,top+50+38*(len(rows)-1)),color=(0.4,0.4,0.4))
        for x,key in zip(xs,columns):
            pg.insert_text((x,top),key,fontsize=12,fontname="hebo")
        for j,row in enumerate(rows):
            base=top+34+j*38
            for x,key in zip(xs,columns):
                y=base
                if key=="Avdrag" and j==1:
                    y+= {"shift":13,"midpoint":19}.get(mode,0)
                raw=row[key]
                if raw:
                    pg.insert_text((x,y),raw,fontsize=12)
                    annotations.append(dict(file=name,row=j+1,field=key,raw=raw,
                         box=[x-2,y-16,x+pdf.get_text_length(raw,fontsize=12)+2,y+4]))
        content=doc.tobytes(no_new_id=True,deflate=True)
        if form=="native":
            (folder/name).write_bytes(content)
            return
        pix=pg.get_pixmap(matrix=pdf.Matrix(2,2))
        scan=pdf.open()
        page=scan.new_page(width=820,height=460)
        if mode=="lossy":
            page.insert_image(page.rect,stream=pix.tobytes("jpeg",jpg_quality=37))
        else:
            page.insert_image(page.rect,pixmap=pix)
        scan.save(folder/name,no_new_id=True,deflate=True)
        if mode!="alone":
            original=Path(name).stem+".origin"
            if mode=="stale" and name=="source.pdf":
                pg.insert_text((550,40),"Tidlegare versjon",fontsize=15)
                content=doc.tobytes(no_new_id=True,deflate=True)
            if mode=="hidden" and name=="source.pdf":
                pg.insert_text((42,410),"Saldo: 99 999,00",fontsize=12,render_mode=3)
                content=doc.tobytes(no_new_id=True,deflate=True)
            (folder/original).write_bytes(content)
            scope["renditions"][name]=original
    if flow=="bank":
        columns=["Gebyr","Valuta","Konto","Saldo","Referanse"]
        rows=[dict(**common,Gebyr="74,18",Saldo="23.4O0,80" if mode=="glyph" else "23.400,80")]
        title="Årsbrev frå banken"
    elif flow=="loan":
        columns=["Rente","Referanse","Konto","Avdrag","Valuta","Forfall"]
        meta.append(("Plan","NT-8"))
        render("agreement.pdf","Vilkår for lånet",meta+[("Instrument",ref),("Konto",account),("Valuta",currency)],[],[])
        rows=[dict(**common,Avdrag=a,Rente=r,Forfall=d) for a,r,d in [
            ("9 700,75","106,50",nextyear+"-04-01"),("6.299,75","54,15",nextyear+"-10-07"),
            ("4 444,44","35,00",str(year+2)+"-03-04")]]
        title="Terminvarsel med årsoversikt"
    else:
        columns=["Frå","Konto","Sum","Fakturadato","Valuta","Til","Referanse"]
        rows=[dict(**common,Sum="6 251,55",Fakturadato=nextyear+"-01-12",Frå=f"{year}-12-04",
                   Til="" if mode=="missing" else f"{year}-12-22")]
        title="Oppgåve over leverte tenester"
    if split=="dev":
        columns=columns[::-1]
    rows.insert(0,dict(rows[0],Konto="1090",Referanse="XX-78",Valuta="USD"))
    render("source.pdf",title,meta,columns,rows)
    save(folder/"scope.json",scope)
    return folder,annotations

if __name__=="__main__":
    if (ROOT/"panel").exists():
        raise SystemExit("panel already frozen")
    dev=[("bank","clean",False),("loan","shift",True),("cutoff","alone",False)]
    hold=[("bank","clean",False),("bank","clean",True),("bank","glyph",False),("bank","lossy",False),
          ("loan","shift",False),("loan","shift",True),("loan","midpoint",False),("loan","alone",False),
          ("cutoff","clean",False),("cutoff","clean",True),("cutoff","missing",False),("cutoff","stale",False),
          ("bank","hidden",True)]
    annotations={}
    for split,cases in (("dev",dev),("holdout",hold)):
        for i,(flow,mode,control) in enumerate(cases,1 if split=="holdout" else 81):
            for form in ("native","raster"):
                p,ann=write_case(split,i,flow,mode,control,form)
                annotations[p.relative_to(ROOT).as_posix()]=ann
    save(ROOT/"annotations.json",annotations)
    save(ROOT/"freeze.json",{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted((ROOT/"panel").rglob("*")) if p.is_file()})
