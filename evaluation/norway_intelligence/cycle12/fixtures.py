"""Print independent native holdout documents with ReportLab. Never imported by a method."""
import csv
import hashlib
import json
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas

ROOT=Path(__file__).resolve().parent
W,H=850,690
# Each press layout declares its own column sequence, horizontal extent and typography.
LAYOUTS={
 "bank-advice":("Times-Roman",40,760,"Konto Referanse Valuta Saldo Gebyr",52),
 "bank-register":("Courier",24,800,"Valuta Gebyr Saldo Referanse Konto",48),
 "bank-folio":("Courier",54,745,"Referanse Saldo Konto Gebyr Valuta",46),
 "bank-summary":("Times-Roman",32,786,"Saldo Konto Referanse Valuta Gebyr",56),
 "loan-coupon":("Times-Roman",27,792,"Forfall Avdrag Konto Referanse Rente Valuta",54),
 "loan-calendar":("Courier",38,770,"Valuta Forfall Rente Referanse Konto Avdrag",52),
 "loan-folio":("Times-Roman",20,811,"Konto Rente Valuta Avdrag Forfall Referanse",50),
 "loan-advice":("Courier",42,765,"Referanse Valuta Avdrag Forfall Konto Rente",46),
}
def dump(path,value):
    path.write_bytes(json.dumps(value,ensure_ascii=False,indent=2).encode())

def make(family,variant,index):
    font,left,width,header,step=LAYOUTS[family]
    cols=header.split()
    flow=family.split("-")[0]
    folder=ROOT/"panel"/"packs"/f"SYN-{index:02}"
    folder.mkdir(parents=True)
    yr=2024 if variant=="M" else 2027
    close=f"{yr}-12-31"
    cur="EUR" if variant=="M" else "NOK"
    ref="BK-614" if flow=="bank" else "LN-614"
    acct="1924" if flow=="bank" else "2287"
    entity=folder.name
    scope=dict(entity=entity,account=acct,ref=ref,currency=cur,close=close,start=f"{yr}-01-01",
               next_end=f"{yr+1}-12-31",workflow=flow)
    dump(folder/"scope.json",scope)
    amount=("13 920,75" if variant=="M" else "12 000,25") if flow=="bank" else ("9 500,50" if variant=="M" else "500,00")
    row={k:scope[k] for k in ("entity","account","currency","close","ref")}
    row.update(posted=close,amount=amount)
    with (folder/"trial.csv").open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,list(row),delimiter=";")
        writer.writeheader()
        writer.writerows([dict(row,account="1120"),row,dict(row,currency="USD")])
    annotations=[]
    def text(c,x,y,s,size=11):
        c.setFont(font,size)
        c.drawString(x,H-y,s)
    def label(c,period):
        text(c,left,40,family.upper(),15)
        text(c,left,70,"Føretak: "+entity)
        text(c,left,93,"Periode: "+period)
        if flow=="loan":
            text(c,left,116,"Plan: PL-73")
    if flow=="loan":
        c=Canvas(str(folder/"agreement.pdf"),pagesize=(W,H),invariant=1)
        label(c,close)
        for i,(k,v) in enumerate([("Instrument",ref),("Konto",acct),("Valuta",cur)]):
            text(c,left,143+i*20,k+": "+v)
        c.save()
    common=dict(Konto=acct,Referanse=ref,Valuta=cur)
    if flow=="bank":
        target=[dict(common,Saldo="13 920,75",Gebyr="115,00")]
    else:
        target=[dict(common,Forfall=f"{y}-03-12",Avdrag=a,Rente="115,00") for y,a in
                [(yr+1,"5 800,25"),(yr+2,"5 800,25")]]
        target.insert(1,dict(common,Forfall=f"{yr+1}-10-14",Avdrag="3 700,25",Rente="115,00"))
    distract=dict(target[0],Konto="1120",Referanse="XY-777")
    fault={"bank-advice":"currency","bank-register":"tie","bank-folio":"revision","bank-summary":"period",
           "loan-coupon":"tie","loan-calendar":"missing","loan-folio":"page-period","loan-advice":"revision"}[family] if variant=="U" else ""
    pages=family in ("bank-folio","loan-folio")
    wrap=family in ("bank-summary","loan-advice")
    merged=family in ("loan-calendar","bank-register")
    repeated=family in ("bank-folio","loan-folio","loan-advice")
    def print_table(name,revision=False):
        c=Canvas(str(folder/name),pagesize=(W,H),invariant=1)
        seq=[distract,*target]
        groups=[seq[:1],seq[1:]] if pages else [seq]
        for pg,records in enumerate(groups,1):
            label(c,"2020-12-31" if fault=="period" or (pg==2 and fault=="page-period") else close)
            y=149
            for part,block in enumerate(([records[:2],records[2:]] if repeated and len(records)>2 else [records])):
                if not block:
                    continue
                # Full vertical rules plus partial horizontal rules encode merged currency cells.
                xs=[left+i*width/len(cols) for i in range(len(cols)+1)]
                def line(x1,y1,x2,y2):
                    c.line(x1,H-y1,x2,H-y2)
                for j,k in enumerate(cols):
                    text(c,xs[j]+4,y,k)
                top=y+10
                for x in xs:
                    line(x,top-22,x,top+step*len(block))
                line(xs[0],top,xs[-1],top)
                for n,record in enumerate(block):
                    ordinal=seq.index(record)
                    for j,k in enumerate(cols):
                        if merged and k=="Valuta" and n>0:
                            continue
                        base=top+n*step+20
                        s=record[k]
                        if k=="Valuta" and fault=="currency":
                            s="USD"
                        if k=="Avdrag" and fault=="missing" and ordinal==2:
                            continue
                        money=k in ("Avdrag","Saldo")
                        if money and ordinal==1:
                            base+=int(step*0.47)
                            if revision:
                                s="7 654,32"
                        if fault=="tie" and money and n in (0,1):
                            base=top+step+(-3 if n==0 else 3)
                        if merged and k=="Valuta":
                            base=top+step*len(block)/2
                        chunks=[s]
                        if wrap and k=="Referanse":
                            chunks=[s[:3],s[3:]]
                        for ii,token in enumerate(chunks):
                            text(c,xs[j]+4,base+ii*13,token)
                        annotations.append(dict(file=name,page=pg,part=part,row=ordinal,field=k,raw=s,
                            x=xs[j]+4,y=base,selected=ordinal>0,used=money and ordinal in ([1] if flow=="bank" else [1,2])))
                    edge=top+(n+1)*step
                    for j,k in enumerate(cols):
                        if n+1<len(block) and ((merged and k=="Valuta") or (fault=="tie" and k in ("Avdrag","Saldo"))):
                            continue
                        line(xs[j],edge,xs[j+1],edge)
                y=top+step*len(block)+46
            c.showPage()
        c.save()
    print_table("statement.pdf" if flow=="bank" else "schedule.pdf")
    if fault=="revision":
        print_table("amended.pdf",True)
    return entity,annotations

if __name__=="__main__":
    if (ROOT/"panel").exists():
        raise SystemExit("frozen panel exists")
    ann={}
    for i,family in enumerate(LAYOUTS):
        for j,v in enumerate(("D","M","U")):
            entity,items=make(family,v,3*i+j+1)
            ann[entity]=items
    dump(ROOT/"annotations.json",ann)
    dump(ROOT/"freeze.json",{str(p.relative_to(ROOT).as_posix()):hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in sorted((ROOT/"panel").rglob("*")) if p.is_file()})
