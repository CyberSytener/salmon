"""Score by entity key, including retrieval misses and out-of-catalog cases."""
import csv, hashlib, json, random, sys
from pathlib import Path
from registry_match import score, save
from company_match import hybrid

METHODS = ("rapid", "fields", "before", "after", "consensus")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(root, rows, prev):
    used_keys, used_names = set(), set()
    for group in (read(prev/"heldout.json"), *(
            [json.loads(s) for s in (p/(part+".jsonl")).read_text(encoding="utf8").splitlines()]
            for p in (prev,root) for part in ("train","validation"))):
        used_keys.update(x["key"] for x in group)
        used_names.update(x["name"] for x in group)
        used_keys.update(o[2] for x in group for o in x["options"])
        used_names.update(o[0] for x in group for o in x["options"])
    assert len(rows) == len({r["key"] for r in rows}) == 3000
    for r in rows:
        assert r["key"] not in used_keys and r["name"] not in used_names
        assert len({o[2] for o in r["options"]}) == 5
        assert all(o[2] not in used_keys and o[0] not in used_names for o in r["options"])
        assert r["gold"] == next((i for i,o in enumerate(r["options"],1) if o[2]==r["key"]),0)
        if r["group"]=="absent":
            assert not r["gold"] and not r["raw_hit"]


def summarize(rows):
    return dict(total=len(rows), calls=sum(not r["high"] for r in rows),
                positives=sum(r["group"]!="absent" for r in rows),
                raw_hits=sum(r["raw_hit"] for r in rows), hits=sum(bool(r["gold"]) for r in rows),
                rapid=score([dict(group=r["group"],gold=r["key"],rapid=r["raw_key"]) for r in rows],"rapid"),
                **{m:score(rows,m) for m in METHODS[1:]})


def differences(rows, other):
    # Resample joint outcomes once per distinct company, using multinomial counts.
    from collections import Counter
    rng = random.Random(4312)
    def counts(r,m):
        return (int(bool(r[m] and r[m]==r["gold"])),int(bool(r[m])),int(r["group"]!="absent"))
    pairs = Counter(counts(r,"after")+counts(r,other) for r in rows)
    def stats(t,p,n):
        return t/max(p,1),t/max(n,1),2*t/max(1,p+n)
    deltas = []
    for _ in range(2000):
        sample = Counter(rng.choices(list(pairs),weights=list(pairs.values()),k=len(rows)))
        total = [sum(k[j]*n for k,n in sample.items()) for j in range(6)]
        deltas.append([round(100*(a-b),3) for a,b in zip(stats(*total[:3]),stats(*total[3:]))])
    return {key:[sorted(values)[i] for i in (50,1949)]
            for key,values in zip(("precision","recall","f1"),zip(*deltas))}


def run(root,prev):
    rows = read(root/"test.json")
    audit(root,rows,prev)
    metadata = {"test_sha256":digest(root/"test.json")}
    for method in ("before","after"):
        p = root/method
        preds = read(p/"predictions.json")
        assert [{k:v for k,v in r.items() if k not in ("llm","agreement")} for r in preds] == [
            r for r in read(root/"test.json") if not r["high"]]
        metrics = read(p/"metrics.json")
        metadata[method] = {k:metrics[k] for k in ("model","seconds")}
        decisions = {r["key"]:r["llm"] for r in preds}
        for r in rows:
            r[method] = r["fields"] if r["high"] else hybrid(r["options"],decisions[r["key"]])
    for r in rows:
        r["consensus"] = r["after"] if r["after"]==r["fields"] else 0
    report = dict(metadata=metadata,all=summarize(rows),
                  natural=summarize([r for r in rows if r["kind"]!="modified"]),
                  ambiguous=summarize([r for r in rows if not r["high"]]),
                  absent=summarize([r for r in rows if r["group"]=="absent"]),
                  **{g:summarize([r for r in rows if r["kind"]==g])
                     for g in ("exact","modified","former","variant")})
    report["delta95pp"] = {m:differences(rows,m) for m in ("before","fields")}
    save(root/"results.json",report)
    with (root/"decisions.csv").open("w",newline="",encoding="utf-8-sig") as f:
        out=csv.writer(f,delimiter=";")
        out.writerow(["LEI","Query","Type","Excluded","BRREG","LLM called",*METHODS])
        for r in rows:
            out.writerow([r["lei"],r["name"],r["kind"],r["group"]=="absent",r["key"],not r["high"],
                          r["raw_key"],*[r["options"][r[m]-1][2] if r[m] else "" for m in METHODS[1:]]])
    review(root,rows,report["all"])
    print(report["all"],report["delta95pp"])


def review(root, rows, stats):
    companies = {c["key"]:c["name"] for _,c in read(root/"raw/pairs.json")}
    kinds = dict(former="Прежнее",variant="Расхождение",exact="Совпадение",modified="Изменённое")
    data = [dict(r, source=kinds[r["kind"]],notice=r["lei"],official=companies[r["key"]],
                 url="https://api.gleif.org/api/v1/lei-records/"+r["lei"]) for r in rows]
    template = Path(__file__).with_name("link_review.html").read_text(encoding="utf8")
    style = Path(__file__).with_name("registry_view.html").read_text(encoding="utf8").split("<style>")[1].split("</style>")[0]
    metrics = []
    for key,label in [("precision","Точность"),("recall","Полнота"),("f1","F1")]:
        metrics.append(label+" "+" → ".join(f"{stats[m][key]:.2%}" for m in ("before","after")))
    html = template.replace("__STYLE__",style).replace("__STATS__",f"{len(rows)} заданий · GLEIF и BRREG")
    html = html.replace("__METRICS__","　 /　 ".join(metrics).replace(".",","))
    (root/"review.html").write_text(html.replace("__DATA__",json.dumps(data,ensure_ascii=False).replace("<","\\u003c")),encoding="utf8")


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
