"""Supplemental address-change cohort, disjoint from the new BRREG test."""
import json
import random
from pathlib import Path
import sys
from company_match import Index, rules
from history_links import moves, read, save
from registry_match import clean


def prepare(root, previous, extend=False):
    changes = moves(root,previous,"address" if extend else "address-snapshot")
    rng = random.Random(1428)
    pairs = read(previous/"raw/pairs.json")
    train = root/"train.jsonl"
    rows = [json.loads(s) for s in train.read_text(encoding="utf8").splitlines()]
    used = {x["key"] for x in rows} | {x["key"] for x in read(root/"test.json")}
    used.update(x[2] for r in rows for x in r["options"])
    existing = read(root/"address-test.json") if extend else []
    used.update(x["key"] for x in existing)
    used.update(x[2] for r in existing for x in r["options"])
    rng.shuffle(pairs)
    pairs = [(a,b) for a,b in pairs if b["key"] not in used and clean(b["name"])]
    targets = [(a,b) for a,b in pairs if b["key"] in changes]
    rest = [b for _,b in pairs if b["key"] not in changes]
    split = len(targets)//2
    groups = (("test",targets,rest[:400]),) if extend else (
        ("train",targets[:split],rest[:400]),("test",targets[split:],rest[400:800])
    )
    for label, subset, others in groups:
        idx = Index({b["key"]:b for b in others+[b for _,b in subset]})
        cases = []
        for i,(a,b) in enumerate(subset):
            key = b["key"]
            old = changes[key]
            name = clean(a["name"])
            if not name:
                continue
            absent = i%5==0
            options, raw = idx.search(dict(old,name=name),key if absent else None)
            rng.shuffle(options)
            gold = next((j for j,o in enumerate(options,1) if o[2]==key),0)
            pick,_ = rules(options)
            rf = raw[0][2] if raw[0][1]>=85 and raw[0][1]-raw[1][1]>=5 else None
            cases.append(dict(key=key,name=name,official=b["name"],kind="move",context=True,
                              options=options,group="absent" if absent else "variant",gold=gold,fields=pick,
                              raw_key=rf,raw_hit=any(o[2]==key for o in raw),high=False,eligible=True,evidence=old))
        if label=="train":
            with train.open("a",encoding="utf8") as f:
                for case in cases:
                    f.write(json.dumps(case,ensure_ascii=False)+"\n")
        else:
            save(root/"address-test.json",existing+cases)
        print(label,len(cases))


if __name__=="__main__":
    prepare(*map(Path,sys.argv[1:3]),extend="--extend" in sys.argv[3:])
