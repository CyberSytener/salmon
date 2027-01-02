"""Independent post-prediction audit. Uses raw CSV rows and the frozen edge oracle."""
import argparse
import csv
import hashlib
import json
from collections import Counter,defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median

ROOT=Path(__file__).resolve().parent
KEYS=("entity","party","account","currency","period")

def load(p):
    return json.loads(p.read_bytes())

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def mapping(raw):
    return {} if raw=="-" else dict(x.split("=") for x in raw.split(","))

def verify_freeze():
    fs=load(ROOT/"freeze.json")
    assert set(fs)=={p.relative_to(ROOT).as_posix() for d in ("dev","packs") for p in (ROOT/d).rglob("*") if p.is_file()}
    assert all(digest(ROOT/p)==h for p,h in fs.items())

def audit(folder,f,t):
    evidence=f["evidence"]
    scope=load(folder/"scope.json")
    actual={}
    for p in folder.glob("*.csv"):
        with p.open(encoding="utf8",newline="") as stream:
            for n,row in enumerate(csv.DictReader(stream,delimiter=";"),2):
                actual[p.name+"@"+str(n)]=(p.name,n,row)
    def resolves(k,v):
        if k=="scope.json":
            return v==dict(file=k,sha256=digest(folder/k),fields=scope)
        if k not in actual:
            return False
        name,n,row=actual[k]
        return v==dict(file=name,sha256=digest(folder/name),row=n,fields=row)
    valid=sum(resolves(k,v) for k,v in evidence.items())
    issued=f["status"]!="HOLD"
    truth_edges=mapping(t["edges"])
    refs_ok=valid==len(evidence)
    if not issued:
        return dict(correct_edges=0,wrong_edges=0,issued_edges=0,full=False,residual_ok=None,
                    double=False,unsupported=bool(f["edges"] or f["event_residuals"] is not None or f["invoice_residuals"] is not None),
                    citations=len(evidence),valid=valid,context_ok=None)
    bytype=defaultdict(dict)
    locs=defaultdict(set)
    for k,(name,_,r) in actual.items():
        if any(r[dim]!=scope[dim] for dim in KEYS):
            continue
        role=name.split("-")[0].split(".")[0]
        group={"invoices":"invoice","bank":"event","credits":"event","remittance":"advice"}[role]
        id_=r["event"] if group=="advice" else r["id"]
        if id_ in bytype[group] and bytype[group][id_]!=r:
            refs_ok=False
        bytype[group][id_]=r
        locs[group,id_].add(k)
    context_ok=set(f["allocation_context"])==({"scope.json"}|set().union(*locs.values())) and set(f["allocation_context"])<=set(evidence)
    refdeps=defaultdict(set)
    inv_applied=defaultdict(Decimal)
    event_applied=defaultdict(Decimal)
    seen=set()
    duplicates=False
    correct=0
    for e in f["edges"]:
        src,i=e["event"],e["invoice"]
        tag=src+">"+i
        amount=Decimal(e["amount"])
        duplicates |= tag in seen
        doc,evt=bytype["invoice"].get(i,{}),bytype["event"].get(src,{})
        advice=bytype["advice"].get(src)
        cites={"scope.json"}|locs["invoice",i]|locs["event",src]|locs["advice",src]
        binding=cites==set(e["citations"]) and cites<=evidence.keys() and bool(doc and evt)
        if binding:
            binding=(date.fromisoformat(doc["issued"])<=date.fromisoformat(evt["date"])<=date.fromisoformat(scope["close"])
                     and evt["date"]>=scope["start"] and (Decimal(evt["value"])<0)==(evt["kind"]=="credit"))
            ref=doc["reference"]
            if advice:
                refs=advice["refs"].split("|")
                binding &= ref in refs and not evt["memo"]
                if advice["mode"]=="WHOLE":
                    binding &= amount==Decimal(doc["opening"])
                elif ref in refs and advice["mode"]=="FIXED":
                    binding &= amount==Decimal(advice["parts"].split("|")[refs.index(ref)])
                else:
                    binding=False
            else:
                binding &= evt["memo"]==ref
        correct+=bool(tag not in seen and binding and context_ok and refs_ok and truth_edges.get(tag)==e["amount"]
                      and e["currency"]==t["currency"] and amount>0)
        seen.add(tag)
        refdeps["invoice",i]|=cites
        refdeps["event",src]|=cites
        inv_applied[i]+=amount
        event_applied[src]+=amount
    residual_ok=True
    for role,key,oracle,applied in (("event","event_residuals","event_residuals",event_applied),
                                   ("invoice","invoice_residuals","invoice_residuals",inv_applied)):
        truth_map=mapping(t[oracle])
        output=f[key]
        residual_ok &= set(output)==set(truth_map)==set(bytype[role])
        for i,balance in output.items():
            r=bytype[role][i]
            original=Decimal(r["opening"] if role=="invoice" else r["value"])
            duplicates |= applied[i]>abs(original)
            sign=-1 if original<0 else 1
            remain=original-sign*applied[i]
            citations=locs[role,i]|refdeps[role,i]|{"scope.json"}
            residual_ok &= (balance["value"]==truth_map.get(i) and Decimal(balance["value"])==remain and
                            balance["currency"]==t["currency"] and citations==set(balance["citations"]) and citations<=evidence.keys())
    count=len(f["edges"])
    full=(f["status"]==t["class"] and correct==count==len(truth_edges) and residual_ok and not duplicates)
    return dict(correct_edges=correct,wrong_edges=count-correct,issued_edges=count,full=full,residual_ok=residual_ok,
                double=duplicates,unsupported=not full,citations=len(evidence),valid=valid,context_ok=context_ok)

def evaluate(dest):
    verify_freeze()
    with (ROOT/"truth.tsv").open(encoding="utf8") as fh:
        truth={r["case"]:r for r in csv.DictReader(fh,delimiter="\t")}
    result={}
    for method in "AB":
        run=load(dest/f"packs-{method}.json")
        tally=Counter()
        details=[]
        assert sorted(c["entity"].split("-")[-1] for c in run["cases"])==sorted(truth)
        for c in run["cases"]:
            t=truth[c["entity"].split("-")[-1]]
            f=c["finding"]
            out=audit(ROOT/"packs"/c["entity"],f,t)
            held=f["status"]=="HOLD"
            gap=f["status"]=="GAP"
            tally.update(dict(cases=1,eligible=t["class"]!="HOLD",truth_edges=len(mapping(t["edges"])),
                  correct_edges=out["correct_edges"],issued_edges=out["issued_edges"],incorrect_edges=out["wrong_edges"],
                  full=out["full"],double_use=out["double"],unsupported=out["unsupported"],issued=not held,
                  exact_residuals=out["residual_ok"] is True,gaps=t["class"]=="GAP",gap_found=gap and out["full"],
                  gap_missed=t["class"]=="GAP" and not (gap and out["full"]),false_alert=gap and not out["full"],
                  confirmations=f["reviewer_confirmation"] is not None,wrong_clear=f["status"]=="CLEAR" and not out["full"],
                  holds=held,missed_eligible=held and t["class"]!="HOLD",queue=f["queue"],citations=out["citations"],
                  valid=out["valid"],queue_locations=out["citations"] if f["queue"] else 0,cpu_ms=c["cpu_ms"],wall_ms=c["wall_ms"]))
            details.append(dict(entity=c["entity"],truth=t["class"],status=f["status"],reason=f["reason"],**out))
        result[method]=dict(metrics=tally,details=details,events=run["blocked_events"],peak_bytes=run["peak_bytes"],
                median_cpu_ms=median(c["cpu_ms"] for c in run["cases"]),median_wall_ms=median(c["wall_ms"] for c in run["cases"]))
    (dest/"score.json").write_bytes(json.dumps(result,indent=2).encode())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    evaluate(p.parse_args().out)
