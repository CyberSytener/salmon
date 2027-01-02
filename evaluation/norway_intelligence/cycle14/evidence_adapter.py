"""Compare explicit mappings and validated XML without rewriting source material."""
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from extract import ROOT,NS,sha,paths,xml_document,manual_documents,CUSTOM,PROFILE
from validation import Hold,need,E,CACHE

sys.path.insert(0,str(ROOT.parent/"cycle13"))
import allocate
sys.path.insert(0,str(ROOT.parent/"cycle08"))
import financial

@dataclass(frozen=True)
class Money:
    value: Decimal
    citation: str
    uncertain: bool=False

def amount(v):
    return allocate.cash(v)

def in_period(v,s):
    return date.fromisoformat(s["start"])<=date.fromisoformat(v)<=date.fromisoformat(s["close"])

def reconcile(records,s,p):
    need(p["entity"]==s["entity"] and p["party"]==s["party"] and p["control"]==s["control"] and
         p["reference"]==s["reference"] and p["currency"]==s["currency"] and in_period(p["date"],s),"peer scope or period")
    for kind,row in records:
        need(set(row)==set(paths(kind)),"missing, extra or unsupported mapped field")
        need(row["entity"]==s["entity"] and row["currency"]==s["currency"],"entity or currency conflict")
    if s["family"]=="S":
        need(len(records)==1 and records[0][0]=="ledger" and p["kind"]=="statement" and p["id"]==s["bank"] and
             p["date"]==s["close"],"ledger/statement mapping")
        r=records[0][1]
        need(r["version"]=="1.30" and r["country"]=="NO","unsupported SAF-T header")
        need((r["start"],r["close"])==(s["start"],s["close"]) and in_period(r["date"],s) and in_period(r["posting"],s)
             and r["month"]==str(date.fromisoformat(r["posting"]).month) and r["year"]==r["posting"][:4],"accounting period mismatch")
        need(r["reference"]==r["other_reference"]==s["reference"] and r["master"]==r["account"]==s["control"]
             and r["other_master"]==r["contra"]!=r["account"] and r["record"]!=r["other_record"],"unbound account or occurrence")
        need(r["count"]=="1" and amount(r["amount"])==amount(r["total_debit"])==amount(r["contra_amount"])==amount(r["total_credit"])
             and amount(r["amount"])>0,"journal controls")
        for before,move,after in (("opening","amount","closing"),("other_open","contra_amount","other_close")):
            target=Money(amount(r[after]),after)
            derived=financial.derive(target,[Money(amount(r[k]),k) for k in (before,move)],"sum",[before,move])
            need(derived.status=="consistent","master roll-forward")
        delta=amount(r["closing"])-amount(p["amount"])
        return delta,[],{}
    docs={}
    events={}
    def invoice(id,reference,issued,due,opening):
        need(id not in docs and reference==s["reference"] and in_period(issued,s) and
             date.fromisoformat(due)>=date.fromisoformat(issued) and amount(opening)>0,"invoice scope")
        docs[id]={"row":dict(reference=reference,issued=issued,due=due,opening=opening)}
    def event(id,reference,posted,value,kind):
        need(id not in events and in_period(posted,s) and [id,reference] in s["direct_authorizations"],"missing direct mandate or period")
        events[id]={"row":dict(memo=reference,date=posted,value=value,kind=kind)}
    need(s["opening_basis"]=="complete_unapplied_at_issue","unsupported opening balance basis")
    if s["family"]=="E":
        need(p["kind"]=="receipt" and amount(p["amount"])>0,"incompatible peer")
        event(p["id"],p["reference"],p["date"],p["amount"],"receipt")
        for kind,r in records:
            need(kind in ("invoice","credit") and r["customization"]==CUSTOM and r["profile"]==PROFILE,"unsupported billing profile")
            need(r["party"]==s["party"] and r["amount_currency"]==s["currency"] and amount(r["amount"])>0,"billing binding")
            if kind=="invoice":
                need(r["type"]=="380","invoice type")
                invoice(r["id"],r["id"],r["date"],r["due"],r["amount"])
            else:
                need(r["type"]=="381","credit type")
                event(r["id"],r["reference"],r["date"],str(-amount(r["amount"])),"credit")
    else:
        need(s["family"]=="C" and p["kind"]=="open_invoice","incompatible bank packet")
        invoice(p["id"],p["reference"],p["date"],p["due"],p["amount"])
        for kind,r in records:
            need(kind=="receipt" and r["status"]=="BOOK" and r["direction"]==r["tx_direction"]=="CRDT" and r["type"]=="CINV","unsupported transaction/remittance")
            need(r["account"]==s["bank"] and r["account_currency"]==r["tx_currency"]==s["currency"] and
                 r["party"]==s["party"] and amount(r["amount"])==amount(r["tx_amount"])>0,"bank binding or transaction amount")
            event(r["id"],r["reference"],r["date"],r["amount"],"receipt")
    need(len(docs)==1 and events,"incomplete receivable packet")
    plan=allocate.solve(docs,events,{},"B",{"steps":0})
    residual={i:amount(d["row"]["opening"]) for i,d in docs.items()}
    edges=[]
    for e,options in sorted(plan.items()):
        avail=abs(amount(events[e]["row"]["value"]))
        for i,v in options.items():
            need(0<v<=residual[i] and v<=avail,"over-allocation")
            residual[i]-=v
            avail-=v
            edges.append([e,i,allocate.fmt(v),s["currency"]])
        need(avail==0,"unapplied event outside profile")
    return sum(residual.values(),Decimal(0)),edges,{k:allocate.fmt(v) for k,v in residual.items()}

def predict(folder,arm,shapes):
    need(folder.resolve()==folder and folder.parent in (ROOT/"dev",ROOT/"packs"),"foreign workspace")
    need(all(p.resolve()==p and p.is_file() for p in folder.iterdir()),"foreign source")
    out=dict(status="HOLD",reason="",value=None,currency=None,edges=[],residuals={},fields={},validation={},duplicates=[],confirmed=None)
    try:
        s=json.loads((folder/"scope.json").read_bytes())
        with (folder/"peer.csv").open(encoding="utf8",newline="") as stream:
            peers=list(csv.DictReader(stream))
        need(len(peers)==1,"peer cardinality")
        out["context"]={name:dict(sha256=sha((folder/name).read_bytes()),location=loc,fields=fields)
                        for name,loc,fields in (("scope.json","JSON fields",s),("peer.csv","row 2",peers[0]))}
        if arm=="xml":
            docs={}
            for path in sorted(folder.glob("*.xml")):
                log=out["validation"][path.name]={"xsd":False}
                ev=out["fields"][path.name]={}
                docs[path.name]=xml_document(path,shapes,log,ev)
        else:
            docs=manual_documents(folder/"manual.csv",out["fields"])
        distinct={}
        for name,(kind,row) in docs.items():
            ident=kind,row["id"]
            key=sha((folder/name).read_bytes()) if arm=="xml" else tuple(sorted(row.items()))
            if ident in distinct:
                need(distinct[ident][0]==key,"conflicting source revisions")
                out["duplicates"].append(name)
            else:
                distinct[ident]=(key,(kind,row))
        value,edges,balances=reconcile([item for _,item in distinct.values()],s,peers[0])
        out.update(value=allocate.fmt(value),status="GAP" if value else "MATCH",currency=s["currency"],edges=edges,residuals=balances)
    except (ValueError,KeyError,E.XMLSyntaxError,E.DocumentInvalid,UnicodeError) as exc:
        out["reason"]=str(exc).split(", line ")[0][:220]
    return out
