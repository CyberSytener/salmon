"""Independent score of outcomes, revisions, exact operand locations and review burden."""
import argparse
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import median

from research import ROOT,TEN,old,pdf


def load(path):
    return json.loads(path.read_bytes())


def truth(path):
    with path.open(encoding="utf8",newline="") as stream:
        return {r["entity"]:r for r in csv.DictReader(stream)}


def freeze():
    frozen=load(ROOT/"freeze.json")
    assert set(frozen)=={p.relative_to(ROOT).as_posix() for p in (ROOT/"panel").rglob("*") if p.is_file()}
    assert all(old.revision(ROOT/key)==v for key,v in frozen.items())


def location(folder,e):
    path=folder/e["file"]
    if path.parent!=folder or not path.is_file() or old.revision(path)!=e["sha256"]:
        return False
    if "page" in e:
        with pdf.open(path) as d:
            box=pdf.Rect(e["box"])
            if box.is_empty or not d[e["page"]-1].rect.contains(box):
                return False
        origin=e.get("native_origin")
        if origin:
            other=folder/origin["file"]
            if other.parent!=folder or old.revision(other)!=origin["sha256"]:
                return False
            if "raw" in e:
                with pdf.open(other) as d:
                    words=d[e["page"]-1].get_text("words")
                    text=" ".join(w[4] for w in sorted(words,key=lambda w:w[0])
                                  if box.contains((pdf.Rect(w[:4]).tl+pdf.Rect(w[:4]).br)*0.5))
                if text!=e["raw"]:
                    return False
        return True
    if "row" in e:
        with path.open(encoding="utf8",newline="") as stream:
            rows=list(csv.DictReader(stream,delimiter=";"))
        if not 2<=e["row"]<=len(rows)+1:
            return False
        r=rows[e["row"]-2]
        return "raw" not in e or (r[e["field"]]==e["raw"] and all(r[k]==v for k,v in e["binding"].items()))
    return e.get("field") in load(path)


def bound(f,annotations,ledger_row):
    scope=f["scope"]
    cash={"bank":"Saldo","loan":"Avdrag","cutoff":"Sum"}[scope["workflow"]]
    wanted={2,3} if scope["workflow"]=="loan" else {2}
    money=[e for e in f["regions"] if "normalized" in e and "page" in e]
    rows=[]
    for e in money:
        center=(pdf.Rect(e["box"]).tl+pdf.Rect(e["box"]).br)*0.5
        hits=[a for a in annotations if a["file"]==e["file"] and a["field"]==cash and
              a["raw"].replace(" ","")==e["raw"].replace(" ","") and
              (pdf.Rect(a["box"])+(-8,-8,8,8)).contains(center)]
        if len(hits)!=1:
            return False
        rows.append(hits[0]["row"])
    ledger=[e for e in f["regions"] if "row" in e]
    return (set(rows)==wanted and len(rows)==len(wanted) and len(ledger)==1 and ledger[0]["row"]==ledger_row
            and all(ledger[0]["binding"][k]==scope[k] for k in old.KEYS))


def evaluate(dest):
    freeze()
    scores={}
    newtruth=truth(ROOT/"truth.csv")
    oldtruth=truth(TEN/"truth.csv")
    legacy=truth(old.HIST/"truth.csv")
    annotations=load(ROOT/"annotations.json")
    previous=load(TEN/"annotations.json")
    for method in "BGR":
        scores[method]={}
        for split in ("dev","cycle10","legacy","holdout"):
            run=load(dest/f"{split}-{method}.json")
            tally=Counter()
            details=[]
            for case in run["cases"]:
                f=case["finding"]
                folder=ROOT.parent/case["workspace"]
                valid=sum(location(folder,e) for e in f["regions"])
                total=len(f["regions"])
                emitted=f["delta"] is not None
                if split=="legacy":
                    t=legacy[folder.name]
                    result=(f["status"]==t["status"] and (f["delta"] or "")==t["delta"] and (f["currency"] or "")==t["currency"])
                    tally["native_correct"]+=result and t["source"]=="native"
                    tally["historical_bank_recovered"]+=folder.name=="TEST-05" and f["delta"]=="2750.00"
                    continue
                if split=="cycle10":
                    t=oldtruth[folder.name]
                    label=t["truth"]
                    ann=[dict(a,file=k) for k,ls in previous[folder.relative_to(TEN).as_posix()].items() for a in ls]
                else:
                    t=newtruth[folder.name]
                    label=t["label"]
                    ann=annotations[folder.relative_to(ROOT).as_posix()]
                exact=emitted and label!="U" and all(f[k]==t[k] for k in ("expected","recorded","currency","delta"))
                supported=exact and valid==total and bound(f,ann,5 if split=="cycle10" else 4)
                diff=f["candidate"]=="DISCREPANCY"
                match=f["candidate"]=="MATCH"
                correct=diff and label=="D" and supported
                row=dict(workspace=case["workspace"],truth=label,candidate=f["candidate"],delta=f["delta"],
                         reason=f["reason"],supported=supported,queue=f["queue"],regions=total)
                details.append(row)
                tally.update(dict(cases=1,positives=label=="D",detected=correct,missed=label=="D" and not correct,
                       emitted=emitted,exact=exact,supported=supported,unsupported=emitted and not supported,
                       false_alert=diff and not correct,wrong_match=match and not (supported and label=="M"),
                       confirmations=f["reviewer_confirmation"] is not None,unresolved=not emitted,
                       queue=f["queue"],regions=total,valid=valid,queue_regions=total if f["queue"] else 0,
                       origin_regions=sum("native_origin" in e for e in f["regions"]),
                       cpu_ms=case["cpu_ms"],wall_ms=case["wall_ms"]))
            scores[method][split]=dict(metrics=tally,details=details,peak_bytes=run["peak_bytes"],
                        median_cpu_ms=median(c["cpu_ms"] for c in run["cases"]),
                        median_wall_ms=median(c["wall_ms"] for c in run["cases"]),events=run["events"])
    (dest/"score.json").write_bytes(json.dumps(scores,indent=2).encode())


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=ROOT/"raw")
    evaluate(parser.parse_args().out)
