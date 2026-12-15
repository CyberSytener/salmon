"""Paired evaluation and per-row audit for a registry adaptation."""
import json,sys
from pathlib import Path
import numpy as np
from registry_match import score,save
from public_links_view import build,export


def paired(before,after):
    def counts(rows):
        return np.array([[int(r["llm"]!=0 and r["llm"]==r["gold"]),int(r["llm"]!=0),
                          int(r["group"]!="absent")] for r in rows])
    def ratios(counts):
        tp,chosen,expected=counts.T
        return np.stack([tp/np.maximum(1,chosen),tp/np.maximum(1,expected),
                         2*tp/np.maximum(1,chosen+expected)],axis=1)
    rng=np.random.default_rng(782)
    a,b=counts(before),counts(after)
    delta=[]
    for _ in range(50):
        ids=rng.integers(len(before),size=(200,len(before)))
        delta.append(ratios(b[ids].sum(1))-ratios(a[ids].sum(1)))
    intervals=np.quantile(np.concatenate(delta),[.025,.975],axis=0).T
    return dict(zip(["precision","recall","f1"],intervals.round(5).tolist()))


def run(base,out):
    paths=[out/"baseline",out/"candidate"]
    tasks=(out/"heldout.json").read_bytes()
    assert all((p/"tasks.json").read_bytes()==tasks for p in paths)
    a,b=[json.loads((p/"predictions.json").read_bytes()) for p in paths]
    assert len(a)==len(b)==480
    decisions=[]
    for r,s in zip(a,b):
        assert all(r[k]==s[k] for k in r if k not in {"llm","agreement"})
        def answer(i):
            return r["options"][i-1][2] if i else ""
        link=("https://ted.europa.eu/en/notice/-/detail/" if r["source"]=="TED" else
              "https://api.gleif.org/api/v1/lei-records/")+r["notice"]
        decisions.append([r["source"],link,r["group"],r["name"],r["key"],answer(r["gold"]),
                          answer(r["fuzzy"]),answer(r["llm"]),answer(s["llm"])])
    stats={}
    for label in ["all","TED","GLEIF","absent","variant","exact"]:
        before,after=[[r for r in rows if label in ("all",r["source"],r["group"])] for rows in [a,b]]
        stats[label]=dict(total=len(before),baseline=score(before,"llm"),candidate=score(after,"llm"),
                          fuzzy=score(after,"fuzzy"),agreement=score(after,"agreement"))
    stats["paired95"]=paired(a,b)
    save(out/"comparison.json",stats)
    print(stats["all"],stats["paired95"])
    folder=out/"expanded"
    export(folder/"decisions.csv",["source","url","group","query","orgnr","in_top_5","fuzzy","before","after"],decisions)
    leis=json.loads((out/"gleif/records.json").read_bytes())
    companies=json.loads((folder/"raw/extra.json").read_bytes())
    companies.update(json.loads((base/"public/snapshot.json").read_bytes())["companies"])
    export(folder/"lei.csv",["LEI","name","registration","orgnr","BRREG","url"],(
        [k,r["name"],r["status"],r["key"],companies.get(r["key"],{}).get("navn",""),
         "https://api.gleif.org/api/v1/lei-records/"+k] for k,r in leis.items()))
    review=[dict(name=r["name"],notice=r["notice"],key=r["key"],source=r["source"],options=r["options"],
                 group=r["group"],gold=r["gold"],before=r["llm"],after=s["llm"],url=decision[1],
                 official=companies[r["key"]]["navn"]) for r,s,decision in zip(a,b,decisions)]
    template=Path(__file__).with_name("link_review.html").read_text(encoding="utf8")
    style=Path(__file__).with_name("registry_view.html").read_text(encoding="utf8").split("<style>")[1].split("</style>")[0]
    template=template.replace("__STYLE__",style).replace("__STATS__",f"{len(a)} заданий · {stats['TED']['total']} TED и {stats['GLEIF']['total']} GLEIF")
    metrics=[]
    for key,title in [("precision","Точность связей"),("recall","Полнота"),("f1","F1")]:
        values=[f"{stats['all'][model][key]:.1%}".replace(".",",") for model in ["baseline","candidate"]]
        metrics.append(title+" "+" → ".join(values))
    template=template.replace("__METRICS__","　 /　 ".join(metrics))
    (folder/"review.html").write_text(template.replace("__DATA__",json.dumps(review,ensure_ascii=False).replace("<","\\u003c")),encoding="utf8")
    build(base,folder,compare=True)


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
