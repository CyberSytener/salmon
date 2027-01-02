"""Post-prediction scoring against the frozen printed placements and handwritten oracle."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median
from structural import ROOT,ELEVEN,old,pdf,COLUMNS

def load(p):
    return json.loads(p.read_bytes())

def valid(folder,e):
    p=folder/e["file"]
    if p.parent!=folder or not p.is_file() or old.revision(p)!=e["sha256"]:
        return False
    if "page" in e:
        with pdf.open(p) as d:
            box=pdf.Rect(e["box"])
            return 1<=e["page"]<=len(d) and not box.is_empty and d[e["page"]-1].rect.contains(box)
    if "row" in e:
        with p.open(encoding="utf8",newline="") as f:
            rows=list(csv.DictReader(f,delimiter=";"))
        if not 2<=e["row"]<=len(rows)+1:
            return False
        r=rows[e["row"]-2]
        return "raw" not in e or r[e["field"]]==e["raw"] and all(r[k]==v for k,v in e["binding"].items())
    return e["field"] in load(p)

def hits(e,ann):
    x,y,_,_=e["box"]
    return [a for a in ann if a["field"]==e["field"] and a["file"]==e["file"] and a["page"]==e["page"]
            and abs(a["x"]-x)<1.1 and 5<a["y"]-y<16 and
            a["raw"].replace(" ","")==e["raw"].replace(" ","")]

def bindings(f,ann):
    cols=COLUMNS[f["scope"]["workflow"]]
    evs=[e for e in f["regions"] if e.get("field") in cols]
    errors=0
    groups=0
    cash=[]
    for i in range(0,len(evs),len(cols)):
        group=evs[i:i+len(cols)]
        positions={e["field"]:hits(e,ann) for e in group}
        if set(positions)!=cols or any(len(v)!=1 for v in positions.values()):
            errors+=1
            continue
        anchor=positions["Konto"][0]
        groups+=1
        for e in group:
            a=positions[e["field"]][0]
            same=all(a[k]==anchor[k] for k in ("file","page","part"))
            errors+=not same or (a["row"]!=anchor["row"] and "shared_rows" not in e)
            if "normalized" in e:
                cash.append((a["file"],a["page"],a["row"],a["field"]))
    required=[(a["file"],a["page"],a["row"],a["field"]) for a in ann if a["used"]]
    return errors,groups,sorted(cash)==sorted(required)

def signature(f):
    return {k:f.get(k) for k in ("candidate","status","delta","currency","expected","recorded","regions")}

def evaluate(dest):
    frozen=load(ROOT/"freeze.json")
    paths={p.relative_to(ROOT).as_posix() for p in (ROOT/"panel").rglob("*") if p.is_file()}
    assert set(frozen)==paths and all(old.revision(ROOT/p)==h for p,h in frozen.items())
    with (ROOT/"truth.csv").open() as stream:
        truth={r["entity"]:r for r in csv.DictReader(stream)}
    ann=load(ROOT/"annotations.json")
    baseline={c["pack"]:c["finding"] for c in load(dest/"history-G.json")["cases"]}
    published={c["workspace"]:c["finding"] for file in ("legacy","cycle10","dev","holdout")
               for c in load(ELEVEN/"raw"/(file+"-G.json"))["cases"]}
    summary={}
    for m in ("G","global"):
        run=load(dest/f"holdout-{m}.json")
        history=load(dest/f"history-{m}.json")
        metrics=Counter()
        details=[]
        assert len(run["cases"])==len(truth) and {Path(c["pack"]).name for c in run["cases"]}==set(truth)
        for c in run["cases"]:
            f=c["finding"]
            folder=ROOT.parent/c["pack"]
            t=truth[folder.name]
            issued=f["delta"] is not None
            exact=issued and t["truth"]!="U" and all(f[k]==t[j] for k,j in
                         (("expected","expected"),("recorded","booked"),("delta","delta"),("currency","currency")))
            n=len(f["regions"])
            v=sum(valid(folder,e) for e in f["regions"])
            errors,groups,money=bindings(f,ann[folder.name])
            ledger=[e for e in f["regions"] if "row" in e]
            support=bool(exact and v==n and errors==0 and money and len(ledger)==1 and ledger[0]["row"]==3)
            diff=f["candidate"]=="DISCREPANCY"
            match=f["candidate"]=="MATCH"
            detected=diff and support and t["truth"]=="D"
            metrics.update(dict(cases=1,issued=issued,supported=support,exact=exact,
                   wrong_bindings=errors,checked_rows=groups,unsupported=issued and not support,
                   detected=detected,missed=t["truth"]=="D" and not detected,false_alert=diff and not detected,
                   wrong_match=match and not (support and t["truth"]=="M"),unresolved=not issued,
                   queue=f["queue"],queue_citations=n if f["queue"] else 0,citations=n,valid=v,
                   confirmations=f["reviewer_confirmation"] is not None,cpu_ms=c["cpu_ms"],wall_ms=c["wall_ms"]))
            details.append(dict(entity=folder.name,truth=t["truth"],delta=f["delta"],supported=support,
                                binding_errors=errors,reason=f["reason"],citations=n))
        hist_support=[c for c in history["cases"] if baseline[c["pack"]]["delta"] is not None]
        summary[m]=dict(metrics=metrics,details=details,peak_bytes=run["peak_bytes"],events=run["events"],
               median_cpu_ms=median(c["cpu_ms"] for c in run["cases"]),median_wall_ms=median(c["wall_ms"] for c in run["cases"]),
               historical_cases=len(history["cases"]),historic_supported=len(hist_support),
               preserved=sum(signature(c["finding"])==signature(baseline[c["pack"]]) for c in hist_support),
               all_historic_identical=sum(signature(c["finding"])==signature(baseline[c["pack"]]) for c in history["cases"]),
               published_checked=sum(c["pack"] in published for c in history["cases"]),
               published_identical=sum(c["pack"] in published and signature(c["finding"])==signature(published[c["pack"]]) for c in history["cases"]))
    (dest/"score.json").write_bytes(json.dumps(summary,indent=2).encode())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    evaluate(p.parse_args().out)
