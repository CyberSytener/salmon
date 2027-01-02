"""Construct fictional source exports. Truth is maintained separately and never imported."""
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BIND=["entity","party","account","currency","period"]
BASE=dict(entity="",party="TEST-NORD",account="CTRL-1500",currency="NOK",period="2026-12")
DOC=["id","revision",*BIND,"issued","due","reference","opening"]
PAY=["id","revision",*BIND,"date","kind","memo","value"]
REM=["id","revision",*BIND,"event","date","mode","refs","parts"]

def invoice(i,amount,ref=None,**over):
    return dict(dict(id=i,revision="1",issued="2026-12-01",due="2026-12-22",reference=ref or "F-"+i,opening=amount),**over)

def event(i,value,memo="",**over):
    return dict(dict(id=i,revision="1",date="2026-12-21",kind="receipt",memo=memo,value=value),**over)

def advice(i,mode,refs,parts="",**over):
    return dict(dict(id="ADV-"+i,revision="1",event=i,date="2026-12-21",mode=mode,refs=refs,parts=parts),**over)

def cases():
    I,P,R=invoice,event,advice
    return [
      ([I("A","120.45")],[P("P","120.45","F-A")],[]),
      ([I("A","180.00")],[P("P","80.25","F-A")],[]),
      ([I("A","100.00")],[P("P","37.40","F-A"),P("Q","62.60","F-A",date="2026-12-26")],[]),
      ([I("A","30.10"),I("B","69.90")],[P("P","100.00")],[R("P","WHOLE","F-A|F-B")]),
      ([I("A","10.00"),I("B","21.00"),I("C","35.00")],[P("P","45.00")],[R("P","WHOLE","F-A|F-B|F-C")]),
      ([I("A","50.00"),I("B","50.00")],[P("P","50.00"),P("Q","50.00","F-A",date="2026-12-24")],[R("P","WHOLE","F-A|F-B")]),
      ([I("A","100.00")],[P("CN","-15.25","F-A",kind="credit"),P("P","84.75","F-A")],[]),
      ([I("A","40.00")],[P("CN","-45.00","F-A",kind="credit")],[]),
      ([I("A","54.75"),I("B","36.50")],[P("P","91.25")],[]),
      ([I("A","75.00"),I("B","75.00")],[P("P","75.00")],[]),
      ([I("A","40.00"),I("B","60.00"),I("C","100.00")],[P("P","100.00")],[R("P","WHOLE","F-A|F-B|F-C")]),
      ([I("A","52.00"),I("X","52.00","F-A",party="TEST-OTHER")],[P("P","52.00","F-A")],[]),
      ([I("A","60.00",currency="USD")],[P("P","60.00","F-A")],[]),
      ([I("A","70.00")],[P("P","70.00","F-A",period="2026-11")],[]),
      ([I("A","29.95")],[P("P","29.95","F-A")],[]),
      ([I("A","75.00"),I("A","77.00",revision="2")],[P("P","75.00","F-A")],[]),
      ([I("A","60.00")],[P("P","60.00","F-A"),P("Q","60.00","F-A")],[]),
      ([I("A","76.40"),I("B","27.00")],[P("P","43.30")],[R("P","FIXED","F-A|F-B","30.00|10.00")]),
      ([I("A","27.00"),I("B","27.00"),I("C","13.00")],[P("P","40.00"),P("Q","7.00","F-A",date="2026-12-25")],[R("P","WHOLE","F-A|F-B|F-C")]),
      ([I("A","81.00",issued="2026-12-24")],[P("P","81.00","F-A")],[]),
      ([I("A","90.00")],[P("P","95.50","F-A")],[]),
      ([I("A","37.00")],[P("P","37.00","F-A",account="CTRL-1900")],[]),
      ([I("A","44.00","RF-77"),I("B","44.00","RF-77")],[P("P","44.00","RF-77")],[]),
      ([I("A","25.00")],[P("CN","25.00","F-A",kind="credit")],[]),
    ]

def generate():
    if (ROOT/"packs").exists():
        raise SystemExit("frozen inputs exist")
    dev=[([invoice("X","3.00"),invoice("Y","4.00")],[event("D","7.00")],[advice("D","WHOLE","F-X|F-Y")]),
         ([invoice("X","9.00")],[event("D","7.00","F-X")],[]),
         ([invoice("X","5.00"),invoice("Y","5.00")],[event("D","5.00")],[advice("D","WHOLE","F-X|F-Y")])]
    for split,packets in (("dev",dev),("packs",cases())):
        for n,(docs,events,remit) in enumerate(packets,1):
            entity=f"TEST-{split.upper()}-{n:02}"
            folder=ROOT/split/entity
            folder.mkdir(parents=True)
            b=dict(BASE,entity=entity,currency="EUR" if n in (4,8,15,18) else "NOK")
            scope=dict(**b,start="2026-12-01",close="2026-12-31",events=[e["id"] for e in events])
            (folder/"scope.json").write_bytes(json.dumps(scope,indent=2).encode())
            def write(name,cols,rows):
                with (folder/name).open("w",encoding="utf8",newline="") as f:
                    writer=csv.DictWriter(f,cols,delimiter=";")
                    writer.writeheader()
                    writer.writerows([dict(b,**{}) | row for row in reversed(rows)])
            write("invoices.csv",DOC,docs)
            write("bank.csv",PAY,[e for e in events if e["kind"]!="credit"])
            write("credits.csv",PAY,[e for e in events if e["kind"]=="credit"])
            if remit:
                write("remittance.csv",REM,remit)
            if split=="packs" and n==15:
                (folder/"bank-copy.csv").write_bytes((folder/"bank.csv").read_bytes())
                (folder/"invoices-copy.csv").write_bytes((folder/"invoices.csv").read_bytes())
    hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for group in ("packs","dev") for p in sorted((ROOT/group).rglob("*")) if p.is_file()}
    (ROOT/"freeze.json").write_bytes(json.dumps(hashes,indent=2).encode())

if __name__=="__main__":
    generate()
