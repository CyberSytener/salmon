"""Hold out all names and all entity numbers seen during this adaptation, even as distractors."""
import sys,json,random,hashlib
from collections import Counter
from pathlib import Path
from registry_match import clean,parties,fuzz,process,save,evaluate_tasks,score


def prepare(base,prev,out):
    orgs=json.loads((base/"public/snapshot.json").read_bytes())["companies"]
    for f in [prev/"raw/extra.json",out/"ted/extra.json",out/"gleif/extra.json"]:
        orgs.update(json.loads(f.read_bytes()))
    blocked,strings=set(),set()
    for part in ("train","validation"):
        for line in (out/(part+".jsonl")).read_text(encoding="utf8").splitlines():
            r=json.loads(line)
            blocked.add(r["key"])
            strings.add(r["name"])
            for s,_,k in r["options"]:
                blocked.add(k)
                strings.add(s)
    names={k:clean(o["navn"]) for k,o in orgs.items() if k not in blocked and clean(o["navn"]) not in strings}
    rng=random.Random(2311)
    tasks=[]
    used=set()
    def sample(label,entries):
        pool={}
        for k,name,citation in entries:
            query=clean(name)
            if k in names and k not in used and query and query not in strings:
                pool.setdefault(k,[]).append((query,citation))
        items=[(k,*rng.choice(pool[k])) for k in sorted(pool)]
        rng.shuffle(items)
        variants=[r for r in items if r[1]!=names[r[0]]]
        exact=[r for r in items if r[1]==names[r[0]]]
        print(label,len(variants),len(exact))
        count=min(240,len(items))
        chosen=variants[:count//2]+exact[:count-min(len(variants),count//2)]
        rng.shuffle(chosen)
        for i,(k,query,citation) in enumerate(chosen):
            used.add(k)
            absent=i%4==0
            top=process.extract(query,names,scorer=fuzz.ratio,limit=6)
            options=[(s,round(v,3),key) for s,v,key in top if not absent or key!=k][:5]
            rng.shuffle(options)
            gold=next((idx for idx,v in enumerate(options,1) if v[2]==k),0)
            best=max(range(5),key=lambda j:options[j][1])
            v=options[best][1]
            gap=v-sorted(o[1] for o in options)[-2]
            tasks.append(dict(key=k,name=query,notice=citation,source=label,options=options,gold=gold,
                              group="absent" if absent else "exact" if names[k]==query else "variant",
                              exact=best+1 if v==100 and gap>0 else 0,fuzzy=best+1 if v>=85 and gap>=5 else 0))
    docs=[d for path in sorted((out/"ted").glob("ted-*.json")) for d in json.loads(path.read_bytes())["notices"]]
    sample("TED",((p[1],p[0],n["publication-number"]) for n in docs for role in ("buyer","winner") if (p:=parties(n,role))))
    sample("GLEIF",((r["key"],r["name"],r["lei"]) for r in json.loads((out/"gleif/records.json").read_bytes()).values()))
    rng.shuffle(tasks)
    assert len(tasks)==len(used) and len(used)>0
    assert not blocked.intersection(used|{o[2] for r in tasks for o in r["options"]})
    assert not strings.intersection({r["name"] for r in tasks}|{o[0] for r in tasks for o in r["options"]})
    save(out/"heldout.json",tasks)
    save(out/"split.json",dict(blocked=len(blocked),catalog=len(names),total=len(tasks),
         hash=hashlib.sha256((out/"heldout.json").read_bytes()).hexdigest(),
         groups=Counter(r["source"]+"-"+r["group"] for r in tasks)))
    print((out/"split.json").read_text())


if __name__=="__main__":
    mode=sys.argv[1]
    base,prev,out=map(Path,sys.argv[2:])
    if mode=="prepare":
        prepare(base,prev,out)
    elif mode in ("baseline","candidate"):
        tasks=json.loads((out/"heldout.json").read_bytes())
        evaluate_tasks(base,out/mode,tasks,out/"run/export" if mode=="candidate" else None)
    else:
        raise ValueError(mode)
