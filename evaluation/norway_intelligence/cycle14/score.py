"""Resolver and financial oracle, independent of predictor output construction."""
import argparse
import csv
import json
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from validation import ROOT,NS,E

def load(p):
    return json.loads(p.read_bytes())
def filehash(p):
    return sha256(p.read_bytes()).hexdigest()
def rows(p,delimiter=","):
    with p.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f,delimiter=delimiter))

def audit(folder,arm,f):
    manual=rows(folder/"manual.csv")
    gold={(r["document"],r["field"]):r["value"] for r in manual}
    expected_kind={r["document"]:r["kind"] for r in manual}
    count=correct=0
    for name,fields in f["fields"].items():
        tree=None
        if arm=="xml" and fields:
            tree=E.parse(str(folder/name),E.XMLParser(no_network=True,resolve_entities=False,load_dtd=False))
        for key,ev in fields.items():
            count+=1
            good=ev["sha256"]==filehash(folder/ev["file"]) and ev["raw"]==gold.get((name,key))
            if arm=="xml":
                path=ev["path"]
                vals=tree.xpath(path,namespaces=NS)
                good &= ev["file"]==name and len(vals)==1 and (vals[0].text if isinstance(vals[0],E._Element) else str(vals[0]))==ev["raw"]
                # Distinguish repeated equal monetary values, especially balances and tax totals.
                if key=="amount":
                    kind=expected_kind[name]
                    good &= {"ledger":"/s:Line[1]/s:DebitAmount[1]/s:Amount[1]",
                             "invoice":"/a:LegalMonetaryTotal[1]/b:PayableAmount[1]",
                             "credit":"/a:LegalMonetaryTotal[1]/b:PayableAmount[1]",
                             "receipt":"/c:Ntry[1]/c:Amt[1]"}[kind] in path
                if key=="tx_amount":
                    good &= "/c:TxDtls[1]/c:Amt[1]" in path
            else:
                r=manual[ev["row"]-2]
                good &= ev["file"]=="manual.csv" and (r["document"],r["field"],r["value"])==(name,key,ev["raw"])
            correct+=good
    complete=all(set(fields)=={k for n,k in gold if n==name} for name,fields in f["fields"].items()) and set(f["fields"])==set(expected_kind)
    ctx=f["context"]
    peer=rows(folder/"peer.csv")[0]
    goodctx=(ctx["scope.json"]["fields"]==load(folder/"scope.json") and ctx["peer.csv"]["fields"]==peer and
             all(v["sha256"]==filehash(folder/k) for k,v in ctx.items()))
    return count,correct,complete,goodctx

def evaluate(out):
    frozen=load(ROOT/"freeze.json")
    assert set(frozen)=={p.relative_to(ROOT).as_posix() for d in ("dev","packs") for p in (ROOT/d).rglob("*") if p.is_file()}
    assert all(filehash(ROOT/name)==h for name,h in frozen.items())
    truth={r["case"]:r for r in rows(ROOT/"truth.tsv","\t")}
    summary={}
    for arm in ("csv","xml"):
        data=load(out/f"packs-{arm}.json")
        assert sorted(c["id"] for c in data["cases"])==sorted(truth)
        groups={k:Counter() for k in "SEC"}
        details=[]
        for c in data["cases"]:
            id=c["id"]; f=c["finding"]; t=truth[id]; folder=ROOT/"packs"/id
            n,v,complete,ctx=audit(folder,arm,f)
            expected=t[arm]
            issued=f["status"]!="HOLD"
            ref=load(folder/"scope.json")["reference"]
            edges=[]
            if issued and id[0]!="S":
                if id=="E02":
                    edges.append(["CN-"+ref,ref,"25.00","NOK"])
                amount={"C02":"70.00","E01":"70.00","E02":"100.00"}.get(id,"125.00")
                edges.append(["PAY-"+ref,ref,amount,"NOK"])
            exact=(f["status"]==expected and f["value"]==t["value"] and f["currency"]=="NOK" and f["edges"]==edges and
                   f["residuals"]==({ref:t["value"]} if id[0]!="S" else {}) and complete and ctx and n==v)
            supported=issued and exact
            hold_ok=not issued and expected=="HOLD" and f["value"] is None and not f["edges"] and not f["residuals"]
            groups[id[0]].update(dict(cases=1,eligible=expected!="HOLD",issued=issued,supported=supported,
                holds=not issued,correct=supported or hold_ok,unsupported=issued and not exact,
                false_match=f["status"]=="MATCH" and not exact,false_alert=f["status"]=="GAP" and not exact,
                gaps=expected=="GAP",detected_gap=supported and expected=="GAP",
                duplicate_edge=len({(e[0],e[1]) for e in f["edges"]})!=len(f["edges"]),
                citations=n,valid_citations=v,cpu_ms=c["cpu_ms"],wall_ms=c["wall_ms"],
                confirmations=f["confirmed"] is not None))
            details.append(dict(id=id,expected=expected,status=f["status"],value=f["value"],reason=f["reason"],
                                fields=n,exact_fields=v,supported=supported,correct_hold=hold_ok))
        summary[arm]=dict(formats=groups,details=details,events=data["events"],peak_bytes=data["peak_bytes"])
    (out/"score.json").write_bytes(json.dumps(summary,indent=2).encode())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    evaluate(p.parse_args().out)
