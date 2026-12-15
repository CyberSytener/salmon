"""Paired live benchmark. BRREG-only reproduces the old name/address lookup policy."""
import json
import sys
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import evidence
import hub
from evidence_bench import Meter, normalize


def datasets(pairs):
    names = [(a["key"],dict(name=alias["name"],address=a["street"]))
             for a,b in pairs for alias in a["aliases"] if alias["type"]=="PREVIOUS_LEGAL_NAME"]
    streets = Counter(normalize("address",b["street"]) for _,b in pairs if b.get("street"))
    titles = Counter(normalize("name",b["name"]) for _,b in pairs)
    pool = [b for a,b in pairs if b.get("street") and streets[normalize("address",b["street"])]==1
            and titles[normalize("name",b["name"])]==1 and not a["aliases"]]
    assert len(pool)>=250
    addresses = [(b["key"],dict(name=b["name"],address=b["street"])) for b in pool[:150]]
    addresses.extend((None,dict(name=b["name"],address=c["street"])) for b,c in zip(pool[150:200],pool[200:250]))
    yield "names",names,set()
    yield "addresses",addresses,{b["key"] for b in pool[:250]}
    # A separate cohort from a different registry, with its own spelling of addresses.
    excluded = {row["key"] for row in pool[:250]}
    independent = [(a["key"],dict(name=b["name"],address=a["street"])) for a,b in pairs
                   if a.get("street") and titles[normalize("name",b["name"])]==1 and
                   b["key"] not in excluded and not a["aliases"]][:150]
    yield "gleifStreets",independent,{key for key,_ in independent}


def measure(vault,tests,mode):
    mem = vault.registry.mem
    for _,fields in tests:
        mem.track(fields)
    meter = Meter()
    start = time.perf_counter()
    cpu = time.process_time()
    with patch.object(evidence,"public_lei",return_value=None) if mode=="previous" else patch.object(
            evidence,"MIN_YIELD",0 if mode=="continue" else evidence.MIN_YIELD):
        updates = []
        for _ in range(10):
            update = vault.registry.planner.run(manual=True,request=meter)
            assert not update["failed"],update
            if not update["planned"]:
                break
            updates.append(update)
        else:
            raise AssertionError("queue still active")
    duration = time.perf_counter()-start
    cpu = time.process_time()-cpu
    counts = Counter(tp=0,fp=0,tn=0,fn=0)
    for target,fields in tests:
        r = mem.resolve(fields)
        prediction = r.get("org") if set(fields)<=set(r.get("evidence",[])) else None
        if target:
            counts["tp" if prediction==target else "fn"]+=1
            if prediction and prediction!=target:
                counts["fp"]+=1
        else:
            counts["fp" if prediction else "tn"]+=1
    tp,fp,fn = counts["tp"],counts["fp"],counts["fn"]
    return dict(counts,precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),f1=2*tp/max(1,2*tp+fp+fn),
                http=len(meter.calls),cards=sum(c["count"] for c in meter.calls),
                bytes=sum(c["bytes"] for c in meter.calls),seconds=round(duration,4),
                cpuSeconds=round(cpu,4),updates=updates,calls=meter.calls)


def run(path,out,extra=False):
    pairs = json.loads(path.read_bytes())
    result = json.loads(out.read_bytes()) if extra else {}
    for group,tests,hidden in datasets(pairs):
        catalog = []
        for a,b in pairs:
            fields = dict(name=b["name"])
            if b.get("street") and b["key"] not in hidden:
                fields["address"] = b["street"]
            catalog.append(dict(org=b["key"],source="BRREG",start="2026-12-13",fields=fields))
            catalog.append(dict(org=b["key"],source="GLEIF",start="2026-12-13",fields=dict(lei=a["lei"])))
        if extra and group!="names":
            continue
        result.setdefault(group,{})
        for mode in (("unlimited",) if extra else ("previous","adaptive","continue")):
            with TemporaryDirectory() as temp:
                vault = hub.KnowledgeHub(Path(temp)/"test.db")
                try:
                    vault.registry.mem.save(catalog)
                    if extra:
                        with patch.object(evidence,"MAX_CODES",500):
                            row = measure(vault,tests,"continue")
                    else:
                        row = measure(vault,tests,mode)
                    print(group,mode,{k:v for k,v in row.items() if k not in ("calls","updates")},flush=True)
                    result[group][mode] = row
                    out.write_text(json.dumps(result,indent=2))
                finally:
                    vault.close()


if __name__=="__main__":
    run(*map(Path,sys.argv[1:3]),extra="--extra" in sys.argv)
