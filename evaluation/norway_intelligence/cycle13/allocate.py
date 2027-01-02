"""Local synthetic settlement proposals. No journal or reviewer write path."""
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from itertools import combinations
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"cycle10"))
from adapter import revision

KEYS=("entity","party","account","currency","period")
ZERO=Decimal("0.00")
LIMIT=4096

class Hold(ValueError):
    pass

def require(ok,message):
    if not ok:
        raise Hold(message)

def cash(raw):
    require(re.fullmatch(r"-?\d{1,12}\.\d{2}",raw),"invalid monetary scale")
    return Decimal(raw)

def fmt(value):
    return format(value if value else ZERO,".2f")

def same_scope(row,scope):
    return all(row[k]==scope[k] and row[k] for k in KEYS)

def validate(folder):
    require(folder.parent in (ROOT/"packs",ROOT/"dev") and folder.resolve()==folder,"foreign workspace")
    for p in folder.iterdir():
        require(p.resolve()==p and p.is_file() and not p.is_symlink(),"foreign record")

def ingest(folder,result):
    scope_path=folder/"scope.json"
    s=json.loads(scope_path.read_bytes())
    require(s["entity"]==folder.name and all(s[k] for k in KEYS),"invalid workspace scope")
    start,end=map(date.fromisoformat,(s["start"],s["close"]))
    require(start<=end and start.strftime("%Y-%m")==end.strftime("%Y-%m")==s["period"],"period mismatch")
    evidence=result["evidence"]
    evidence["scope.json"]=dict(file="scope.json",sha256=revision(scope_path),fields=s)
    books={k:{} for k in ("invoice","event","advice")}
    for path in sorted(folder.glob("*.csv")):
        prefix=path.stem.split("-")[0]
        kind={"invoices":"invoice","bank":"event","credits":"event","remittance":"advice"}.get(prefix)
        require(kind,"unexpected source")
        digest=revision(path)
        with path.open(encoding="utf8",newline="") as stream:
            for n,r in enumerate(csv.DictReader(stream,delimiter=";"),2):
                key=path.name+"@"+str(n)
                evidence[key]=dict(file=path.name,sha256=digest,row=n,fields=r)
                require(r["id"] and r["revision"],"missing source identity")
                item=books[kind].get(r["id"])
                if item:
                    require(item["row"]==r,"competing revisions or values")
                    item["refs"].append(key)
                else:
                    books[kind][r["id"]]=dict(row=r,refs=[key])
                if kind=="event":
                    require(r["kind"]==("credit" if prefix=="credits" else "receipt"),"event/source kind conflict")
    docs={k:v for k,v in books["invoice"].items() if same_scope(v["row"],s)}
    events=books["event"]
    require(len(set(s["events"]))==len(s["events"]) and set(events)==set(s["events"]) and events,"incomplete event manifest")
    require(len(events)<=16 and len(docs)<=32,"packet size limit")
    for v in docs.values():
        r=v["row"]
        issue,due=map(date.fromisoformat,(r["issued"],r["due"]))
        require(issue<=due and issue<=end and cash(r["opening"])>0 and r["reference"],"invalid invoice evidence")
    adv={}
    for v in books["advice"].values():
        r=v["row"]
        require(r["event"] in events and r["event"] not in adv,"unlinked or competing advice")
        require(same_scope(r,s) and start<=date.fromisoformat(r["date"])<=end,"incompatible advice")
        adv[r["event"]]=v
    for v in events.values():
        r=v["row"]
        require(same_scope(r,s) and start<=date.fromisoformat(r["date"])<=end,"incompatible settlement scope or date")
        require((cash(r["value"])<0 if r["kind"]=="credit" else cash(r["value"])>0),"invalid event sign")
    return s,docs,events,adv

def choices(event,advice,docs,method,remaining,budget):
    row=event["row"]
    limit=abs(cash(row["value"]))
    if advice:
        a=advice["row"]
        require(not row["memo"] and a["mode"] in ("WHOLE","FIXED"),"conflicting or unknown instruction")
        mode=a["mode"]
        refs=a["refs"].split("|")
    else:
        require(row["memo"],"missing documentary reference")
        mode="DIRECT"
        refs=[row["memo"]]
    require(len(refs)<=12 and len(set(refs))==len(refs) and all(refs),"ambiguous instruction list")
    ids=[]
    for ref in refs:
        hits=[i for i,v in docs.items() if v["row"]["reference"]==ref and
              date.fromisoformat(v["row"]["issued"])<=date.fromisoformat(row["date"])]
        require(len(hits)==1,"missing or nonunique scoped invoice reference")
        ids.append(hits[0])
    face={i:cash(docs[i]["row"]["opening"]) for i in ids}
    if mode=="DIRECT":
        return [{ids[0]:min(limit,face[ids[0]])}]
    if mode=="FIXED":
        parts=[cash(x) for x in a["parts"].split("|")]
        require(len(parts)==len(ids) and min(parts)>0 and sum(parts,ZERO)<=limit,"invalid explicit split")
        return [dict(zip(ids,parts))]
    require(not a["parts"],"inconsistent whole-invoice advice")
    eligible=[i for i in ids if face[i]<=limit and (method=="B" or face[i]<=remaining[i])]
    if method=="A":
        if eligible and sum((face[i] for i in eligible),ZERO)==limit:
            return [{i:face[i] for i in eligible}]
        raise Hold("greedy group requires an unsupported choice")
    options=[]
    for size in range(1,len(eligible)+1):
        for subset in combinations(eligible,size):
            budget()
            if sum((face[i] for i in subset),ZERO)==limit:
                options.append({i:face[i] for i in subset})
    return options

def solve(docs,events,adv,method,stats):
    capacity={i:cash(v["row"]["opening"]) for i,v in docs.items()}
    order=sorted(events,key=lambda e:(events[e]["row"]["date"],e))
    def step():
        stats["steps"]+=1
        require(stats["steps"]<=LIMIT,"search limit")
    def fits(option,remaining):
        return all(0<val<=remaining[i] for i,val in option.items())
    if method=="A":
        remaining=capacity.copy()
        plan={}
        for e in order:
            option,=choices(events[e],adv.get(e),docs,method,remaining,step)
            require(fits(option,remaining),"invoice capacity conflict")
            plan[e]=option
            for i,v in option.items():
                remaining[i]-=v
        return plan
    opts={e:choices(events[e],adv.get(e),docs,method,capacity,step) for e in order}
    order.sort(key=lambda e:len(opts[e]))
    solutions=[]
    def walk(idx,remaining,plan):
        step()
        if idx==len(order):
            solutions.append(plan.copy())
            return
        e=order[idx]
        for option in opts[e]:
            if fits(option,remaining):
                nxt=remaining.copy()
                for i,v in option.items():
                    nxt[i]-=v
                plan[e]=option
                walk(idx+1,nxt,plan)
                if len(solutions)==2:
                    return
    walk(0,capacity,{})
    stats["feasible_up_to_two"]=len(solutions)
    require(len(solutions)==1,"competing feasible allocations" if solutions else "no feasible allocation")
    return solutions[0]

def propose(folder,method):
    validate(folder)
    require(method in ("A","B"),"unknown method")
    out=dict(status="HOLD",reason="",edges=[],invoice_residuals=None,event_residuals=None,
             evidence={},reviewer_confirmation=None,queue=True,stats=dict(steps=0))
    try:
        s,docs,events,adv=ingest(folder,out)
        plan=solve(docs,events,adv,method,out["stats"])
        invoices={i:cash(v["row"]["opening"]) for i,v in docs.items()}
        sources={e:cash(v["row"]["value"]) for e,v in events.items()}
        edges=[]
        refs_i={i:list(v["refs"]) for i,v in docs.items()}
        refs_e={e:list(v["refs"]) for e,v in events.items()}
        for e,option in sorted(plan.items()):
            for i,v in sorted(option.items()):
                require(v>0 and v<=invoices[i] and v<=abs(sources[e]),"allocation exceeds capacity")
                invoices[i]-=v
                sources[e]+=v if events[e]["row"]["kind"]=="credit" else -v
                refs=["scope.json",*docs[i]["refs"],*events[e]["refs"],*adv.get(e,{}).get("refs",[])]
                edges.append(dict(event=e,invoice=i,amount=fmt(v),currency=s["currency"],citations=refs))
                refs_i[i].extend(refs)
                refs_e[e].extend(refs)
        def balances(values,refs):
            return {k:dict(value=fmt(v),currency=s["currency"],citations=sorted(set(["scope.json",*refs[k]]))) for k,v in values.items()}
        gap=any(sources.values()) or any(v and docs[i]["row"]["due"]<=s["close"] for i,v in invoices.items())
        # The competing-invoice list and other events can be decisive for a
        # locally ambiguous edge. Preserve the joint proof's complete input.
        context=sorted({ref for book in (docs,events,adv) for item in book.values() for ref in item["refs"]})
        out.update(status="GAP" if gap else "CLEAR",reason="documented allocation proposal",queue=bool(gap),edges=edges,
                   allocation_context=["scope.json",*context],
                   invoice_residuals=balances(invoices,refs_i),event_residuals=balances(sources,refs_e))
    except (Hold,KeyError,ValueError) as exc:
        out["reason"]=str(exc)
    return out
