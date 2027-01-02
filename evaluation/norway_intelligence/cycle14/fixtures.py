"""Fictional exports and separate manual field transcriptions. No predictor imports."""
import csv
import hashlib
import json
from pathlib import Path
import documents as d

ROOT=Path(__file__).resolve().parent
CASES={"S":["match","delta","copy","revision","version","xsd","period","master"],
       "E":["partial","credit","copy","revision","profile","rule","currency","unlinked","authority"],
       "C":["full","partial","copy","free","namespace","account","malformed","doctype","period","conflict"]}
def write(folder,family,case):
    folder.mkdir(parents=True)
    ref="INV-"+folder.name
    scope=dict(family=family,entity="990000018",party="990000026",currency="NOK",control="1500",
               bank="TEST-BANK",start="2026-12-01",close="2026-12-31",reference=ref,
               opening_basis="complete_unapplied_at_issue",direct_authorizations=[["PAY-"+ref,ref],["CN-"+ref,ref]])
    if case=="authority":
        scope["direct_authorizations"]=[]
    documents=[]
    if family=="S":
        xml=d.saft(ref)
        fields=dict(version="1.30",country="NO",entity=scope["entity"],currency="NOK",start=scope["start"],close=scope["close"],
              id="TX-"+ref,journal="GL",date="2026-12-03",posting="2026-12-03",month="12",year="2026",count="1",
              total_debit="125.00",total_credit="125.00",master="1500",other_master="3000",opening="0.00",closing="125.00",
              other_open="0.00",other_close="125.00",record="1",other_record="2",account="1500",contra="3000",
              reference=ref,other_reference=ref,amount="125.00",contra_amount="125.00")
        if case=="version":
            xml=xml.replace(">1.30<",">1.99<");fields["version"]="1.99"
        if case=="xsd":
            xml=xml.replace("<JournalID>GL</JournalID>","")
        if case=="period":
            xml=xml.replace("2026-12-31</SelectionEndDate>","2026-12-30</SelectionEndDate>");fields["close"]="2026-12-30"
        if case=="master":
            xml=xml.replace("<RecordID>1</RecordID><AccountID>1500","<RecordID>1</RecordID><AccountID>1777");fields["account"]="1777"
        documents.append(("ledger",xml,fields))
        if case=="revision":
            documents.append(("ledger",xml.replace("<JournalID>GL","<JournalID>ALT"),dict(fields,journal="ALT")))
    elif family=="E":
        for credit in ([False,True] if case in ("credit","unlinked") else [False]):
            kind="credit" if credit else "invoice"
            xml=d.billing(ref,credit)
            fields=dict(id="CN-"+ref if credit else ref,date="2026-12-03",currency="NOK",amount_currency="NOK",
                  entity=scope["entity"],party=scope["party"],amount="25.00" if credit else "125.00",
                  customization=d.CUSTOM,profile=d.PROFILE,type="381" if credit else "380")
            if credit:
                fields["reference"]=ref
            else:
                fields["due"]="2026-12-15"
            if case=="profile":
                xml=xml.replace(d.PROFILE,"urn:test:unsupported");fields["profile"]="urn:test:unsupported"
            if case=="rule":
                xml=xml.replace("<b:BuyerReference>TEST-ORDER</b:BuyerReference>","")
            if case=="currency":
                xml=xml.replace("NOK","EUR");fields.update(currency="EUR",amount_currency="EUR")
            if credit and case=="unlinked":
                xml=xml.replace(f"<b:ID>{ref}</b:ID>","<b:ID>OTHER</b:ID>");fields["reference"]="OTHER"
            documents.append((kind,xml,fields))
            if case=="revision":
                documents.append((kind,xml.replace("2026-12-15","2026-12-17"),dict(fields,due="2026-12-17")))
    else:
        amount="70.00" if case=="partial" else "125.00"
        xml=d.camt(ref,amount)
        fields=dict(msg="MSG-"+ref,statement="ST-"+ref,id="PAY-"+ref,account="TEST-BANK",account_currency="NOK",
                    entity=scope["entity"],party=scope["party"],date="2026-12-22",amount=amount,currency="NOK",
                    tx_amount=amount,tx_currency="NOK",direction="CRDT",tx_direction="CRDT",status="BOOK",
                    reference=ref,type="CINV")
        if case=="free":
            lo,hi=xml.index("<Strd>"),xml.index("</Strd>")+7
            xml=xml[:lo]+"<Ustrd>"+ref+"</Ustrd>"+xml[hi:]
            del fields["reference"],fields["type"]
        if case=="namespace":
            xml=xml.replace(d.CAM,d.CAM[:-2]+"09")
        if case=="account":
            xml=xml.replace("TEST-BANK","OTHER-BANK");fields["account"]="OTHER-BANK"
        if case=="malformed":
            xml=xml[:-1]
        if case=="doctype":
            xml='<!DOCTYPE Document [<!ENTITY placeholder SYSTEM "urn:fictional:unused">]>'+xml
        if case=="period":
            xml=xml.replace("2026-12-22","2026-11-22");fields["date"]="2026-11-22"
        if case=="conflict":
            xml=xml.replace("<TxDtls><Amt Ccy=\"NOK\">125.00","<TxDtls><Amt Ccy=\"NOK\">124.00");fields["tx_amount"]="124.00"
        documents.append(("receipt",xml,fields))
    if case=="copy":
        documents.append(documents[0])
    (folder/"scope.json").write_text(json.dumps(scope,indent=2),encoding="utf8")
    with (folder/"manual.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["document","kind","field","value"])
        for n,(kind,xml,fields) in enumerate(documents,1):
            name=f"source-{n}.xml"
            (folder/name).write_bytes(xml.encode())
            for k,v in fields.items():
                w.writerow([name,kind,k,v])
    other={"S":("statement","TEST-BANK","2026-12-31","120.00" if case=="delta" else "125.00"),
           "E":("receipt","PAY-"+ref,"2026-12-22","70.00" if case=="partial" else "100.00" if case in ("credit","unlinked") else "125.00"),
           "C":("open_invoice",ref,"2026-12-03","125.00")}[family]
    with (folder/"peer.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["kind","id","date","amount","currency","reference","entity","party","control","due"])
        w.writerow([*other,"NOK",ref,scope["entity"],scope["party"],scope["control"],"2026-12-15" if family=="C" else ""])
if __name__=="__main__":
    for prefix in ("dev","packs"):
        if (ROOT/prefix).exists():
            raise SystemExit("existing frozen panel")
        for family,modes in CASES.items():
            for n,case in enumerate(modes if prefix=="packs" else [{"S":"match","E":"credit","C":"full"}[family]],1):
                write(ROOT/prefix/f"{family}{n:02d}",family,case)
    paths=[p for side in ("dev","packs") for p in (ROOT/side).rglob("*") if p.is_file()]
    (ROOT/"freeze.json").write_bytes(json.dumps({p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in sorted(paths)},indent=2).encode())
