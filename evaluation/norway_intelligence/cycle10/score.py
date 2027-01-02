"""Independent file/region/operand checks; opens truth only after predictions exist."""
import argparse
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from adapter import ROOT,HIST,revision,pdf,KEYS


def load(p):
    return json.loads(p.read_bytes())


def source_ok(folder,ev):
    path=folder/ev["file"]
    if path.parent!=folder or not path.is_file() or revision(path)!=ev["sha256"]:
        return False
    if "row" in ev:
        with path.open(encoding="utf8",newline="") as stream:
            rows=list(csv.DictReader(stream,delimiter=";"))
        if not 2<=ev["row"]<=len(rows)+1:
            return False
        row=rows[ev["row"]-2]
        return "raw" not in ev or (row[ev["field"]]==ev["raw"] and ev["binding"]=={k:row[k] for k in KEYS})
    if "page" in ev:
        with pdf.open(path) as d:
            return 1<=ev["page"]<=len(d) and d[ev["page"]-1].rect.contains(pdf.Rect(ev["box"])) and not pdf.Rect(ev["box"]).is_empty
    return ev["field"] in load(path)


def obligations(f,truth,folder,anchors):
    if truth["truth"]=="U":
        return False
    if any(f[k]!=truth[k] for k in ("delta","expected","recorded","currency")):
        return False
    money=[e for e in f["regions"] if "normalized" in e and "page" in e]
    cash={"bank":"Saldo","loan":"Avdrag","cutoff":"Sum"}[f["scope"]["workflow"]]
    wanted={2,3} if cash=="Avdrag" else {2}
    matched=[]
    for e in money:
        rect=pdf.Rect(e["box"])
        center=(rect.tl+rect.br)*0.5
        cells=[a for a in anchors.get(e["file"],[]) if a["field"]==cash and
               (pdf.Rect(a["box"])+(-12,-12,12,12)).contains(center) and a["raw"].replace(" ","")==e["raw"].replace(" ","")]
        if len(cells)!=1:
            return False
        matched.append(cells[0]["row"])
    ledgers=[r for r in f["regions"] if "row" in r]
    return (len(matched)==len(wanted) and set(matched)==wanted and len(ledgers)==1
            and ledgers[0]["row"]==5 and ledgers[0]["binding"]=={k:f["scope"][k] for k in KEYS})


def main(dest):
    frozen=load(ROOT/"freeze.json")
    paths={p.relative_to(ROOT).as_posix() for p in (ROOT/"panel").rglob("*") if p.is_file()}
    assert paths==frozen.keys() and all(revision(ROOT/p)==h for p,h in frozen.items())
    anchors=load(ROOT/"annotations.json")
    with (ROOT/"truth.csv").open() as f:
        truths={r["entity"]:r for r in csv.DictReader(f)}
    with (HIST/"truth.csv").open() as f:
        history={r["entity"]:r for r in csv.DictReader(f)}
    results={}
    for method in "ABC":
        bucket={}
        for split in ("dev","holdout","history"):
            data=load(dest/f"{split}-{method}.json")
            counts=Counter()
            details=[]
            for case in data["cases"]:
                folder=ROOT.parent/case["workspace"]
                f=case["finding"]
                delta=f["delta"]
                status=f["status"]
                refs=f["regions"]
                valid=sum(source_ok(folder,e) for e in refs)
                counts.update(dict(cases=1,regions=len(refs),valid=valid,
                                   queue=int(status!="MATCH"),queue_regions=len(refs) if status!="MATCH" else 0,
                                   unresolved=int(delta is None),retries=len(f["retries"]),
                                   confirmed_match=int(status=="MATCH"),confirmed_difference=int(status=="DISCREPANCY"),
                                   review_status=int(status=="REVIEW_REQUIRED"),
                                   cpu_ms=case["cpu_ms"],wall_ms=case["wall_ms"]))
                if split=="history":
                    t=history[folder.name]
                    correct=status==t["status"] and (delta or "")==t["delta"] and (f["currency"] or "")==t["currency"]
                    if t["source"]=="native":
                        counts["native_preserved"]+=correct
                    if folder.name=="TEST-05":
                        pdf_ev=[e for e in refs if e.get("field")=="saldo" and e.get("normalized")=="915200.00"]
                        ledger=[e for e in refs if e.get("row")==3 and e.get("normalized")=="912450.00"]
                        counts["historical_recovery"]=int(delta=="2750.00" and status=="REVIEW_REQUIRED" and f["currency"]=="NOK"
                                and valid==len(refs) and bool(pdf_ev and ledger))
                    continue
                t=truths[folder.name]
                supported=(delta is not None and valid==len(refs) and
                           obligations(f,t,folder,anchors[folder.relative_to(ROOT).as_posix()]))
                candidate=delta is not None and Decimal(delta)!=0
                counts["comparisons"]+=delta is not None
                counts["exact_bound"]+=supported
                counts["detected"]+=supported and candidate and t["truth"]=="D"
                counts["missed"]+=t["truth"]=="D" and not (supported and candidate)
                counts["false_candidates"]+=candidate and not (supported and t["truth"]=="D")
                counts["false_gap_matches"]+=t["truth"]=="M" and status=="MISSING_EVIDENCE"
                counts["wrong_confirmed_match"]+=status=="MATCH" and not (supported and t["truth"]=="M")
                counts["unsupported_arithmetic"]+=delta is not None and not supported
                details.append(dict(entity=folder.name,rendition=folder.parent.parent.name,truth=t["truth"],
                      family=t["family"],degradation=t["degradation"],status=status,delta=delta,
                      reason=f["reason"],supported=supported,regions=len(refs),retries=len(f["retries"])))
            bucket[split]=dict(counts=dict(counts),details=details,peak_bytes=data["peak_bytes"],events=data["blocked_events"])
        results[method]=bucket
    (dest/"score.json").write_bytes(json.dumps(results,indent=2).encode())


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,default=ROOT/"raw")
    main(ap.parse_args().out)

