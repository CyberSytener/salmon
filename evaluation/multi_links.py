"""Independent multi-field retrieval with explicit provenance of modified names."""
from collections import Counter
from pathlib import Path
import json, random, sys
from registry_match import save, infer_tasks, clean
from company_match import Index, norm, rules


def change(s, i):
    parts = s.split()
    if parts[-1] in ("as", "asa", "sa", "ans") and len(parts)>1:
        parts.pop()
    j = max(range(len(parts)), key=lambda n:len(parts[n]))
    w = parts[j]
    if i%3 == 0 and len(parts)>1:
        parts[j] = w[:3]
    elif i%3 == 1 and len(parts)>1:
        parts.reverse()
    else:
        p = len(w)//2
        parts[j] = w[:p]+w[p+1:]
    return " ".join(parts).strip() or s


def prepare(prev, root):
    rng = random.Random(8117)
    seen, names = set(), set()
    previous = json.loads((prev/"heldout.json").read_bytes())
    for part in ("train","validation"):
        previous.extend(json.loads(s) for s in (prev/(part+".jsonl")).read_text(encoding="utf8").splitlines())
    for row in previous:
        seen.add(row["key"])
        names.add(row["name"])
        for s,_,key in row["options"]:
            seen.add(key)
            names.add(s)
    pairs = json.loads((root/"raw/pairs.json").read_bytes())
    rng.shuffle(pairs)
    available = []
    for a,b in pairs:
        assert a["key"] == b["key"]
        variants = [v["name"] for v in a["aliases"] if v["type"]=="PREVIOUS_LEGAL_NAME"]
        a["old"] = norm(variants[0]) if variants else ""
        strings = {clean(a["name"]), clean(b["name"]), a["old"]} - {""}
        if a["key"] in seen or not strings or names & strings or not clean(a["name"]) or not clean(b["name"]):
            continue
        names.update(strings)
        seen.add(a["key"])
        available.append((a,b))
    print("available",len(available),flush=True)
    assert len(available)>=3800
    for part, pool, count in (("train",available[:600],320),("validation",available[600:800],40),
                              ("test",available[800:],3000)):
        idx = Index({b["key"]:b for _,b in pool})
        rows = []
        pool.sort(key=lambda pair: not (pair[0]["old"] or norm(pair[0]["name"])!=norm(pair[1]["name"])))
        for i,(a,b) in enumerate(pool):
            k = a["key"]
            s = norm(a["name"])
            kind = "exact"
            if a["old"] and a["old"]!=norm(b["name"]):
                kind,s = "former",a["old"]
            elif s != norm(b["name"]):
                kind = "variant"
            elif (i%3 == 0 if part=="test" else i%5!=0):
                alt = change(s, i//3 if part=="test" else i)
                if s != alt and alt not in names:
                    names.add(alt)
                    kind,s = "modified",alt
            missing = i%4==3
            q = dict(a,name=s)
            if part!="test" and rng.random()<.15:
                q = dict(name=s)
            opts, simple = idx.search(q, k if missing else None)
            rng.shuffle(opts)
            gold = next((j for j,o in enumerate(opts,1) if o[2]==k),0)
            pick, high = rules(opts)
            _, val, key = simple[0]
            rf = key if val>=85 and val-simple[1][1]>=5 else None
            rows.append(dict(key=k,lei=a["lei"],name=s,kind=kind,context=True,options=opts,
                             group="absent" if missing else "exact" if kind=="exact" else "variant",
                             gold=gold, fuzzy=next((j for j,o in enumerate(opts,1) if o[2]==rf),0),
                             raw_key=rf,raw_hit=any(x[2]==k for x in simple),exact=0,fields=pick,high=high))
            if len(rows)==count:
                break
        rng.shuffle(rows)
        print(part,Counter(r["kind"] for r in rows),sum(r["high"] for r in rows),flush=True)
        if part=="test":
            save(root/"test.json",rows)
        else:
            (root/(part+".jsonl")).write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")


if __name__=="__main__":
    mode, prev, root = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if mode=="prepare":
        prepare(prev,root)
    elif mode in ("before", "after"):
        rows = json.loads((root/"test.json").read_bytes())
        export = (prev if mode=="before" else root)/"run/export"
        out = root/mode
        out.mkdir(exist_ok=True)
        tasks = [r for r in rows if not r["high"]]
        metadata = infer_tasks(Path(sys.argv[4]),out,tasks,export)
        save(out/"metrics.json",metadata)
    else:
        raise ValueError(mode)
