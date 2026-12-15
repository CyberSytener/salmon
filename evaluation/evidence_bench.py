"""Blind registry completion tests. The target registration number stays in the evaluator."""
import json
import sys
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import Request,urlopen

import hub
from registry_sync import CARDS, LEIS
from org_memory import normalize


class Meter:
    def __init__(self):
        self.calls = []

    def __call__(self,url,params):
        assert url in (CARDS,LEIS)
        ids = params.get("filter[lei]",params.get("organisasjonsnummer")).split(",")
        request = Request(url+"?"+urlencode(params),headers={"Accept":"application/json","User-Agent":"Salmon-Evidence/1.0"})
        with urlopen(request,timeout=20) as response:
            data = response.read()
        self.calls.append(dict(source="BRREG" if url==CARDS else "GLEIF",count=len(ids),bytes=len(data)))
        return json.loads(data)


def classify(m,tests):
    scores = Counter()
    for target,fields in tests:
        result = m.resolve(fields)
        if result.get("org") and set(fields)<=set(result["evidence"]):
            scores["correct" if result["org"]==target else "wrong"]+=1
        else:
            scores["incomplete"]+=1
    return dict(scores)


def experiment(vault,tests):
    m = vault.registry.mem
    before = classify(m,tests)
    for _,fields in tests:
        m.track(fields)
    meter = Meter()
    start = time.perf_counter()
    update = vault.registry.planner.run(manual=True,request=meter)
    duration = time.perf_counter()-start
    after = classify(m,tests)
    repeat = vault.registry.planner.run(manual=True,request=lambda *_: (_ for _ in ()).throw(AssertionError("Repeat call")))
    assert not repeat["planned"]
    return dict(n=len(tests),before=before,after=after,update=update,seconds=round(duration,3),
                calls=meter.calls,bytes=sum(r["bytes"] for r in meter.calls),repeat=repeat["codes"])


def run(pairs_path,sync,root):
    root.mkdir(exist_ok=True,parents=True)
    pairs = json.loads(pairs_path.read_bytes())
    catalog = [dict(org=b["key"],source="BRREG",start="2026-12-13",
                    fields={"name":b["name"],**({"address":b["street"]} if b.get("street") else {})})
               for a,b in pairs]
    names = [(a["key"],dict(name=alias["name"],address=a["street"]))
             for a,b in pairs for alias in a["aliases"] if alias["type"]=="PREVIOUS_LEGAL_NAME"]
    leis = [(a["key"],dict(lei=a["lei"])) for a,b in pairs if not a["aliases"]][:50]
    result = {"catalog":len(catalog)}
    with TemporaryDirectory() as temp:
        vault = hub.KnowledgeHub(Path(temp)/"fresh.db")
        try:
            vault.registry.mem.save(catalog)
            result["titles"] = experiment(vault,names)
            result["leis"] = experiment(vault,leis)
            # Same LEI batch without a field projection.
            meter = Meter()
            meter(LEIS,{"filter[lei]":",".join(sorted(f["lei"] for _,f in leis)),"page[size]":len(leis)})
            result["fullLEIBytes"] = meter.calls[0]["bytes"]
        finally:
            vault.close()
        vault = hub.KnowledgeHub(Path(temp)/"addresses.db")
        try:
            announced = json.loads((sync/"announced.json").read_bytes())
            after = json.loads((sync/"decisions.json").read_bytes())["after"]
            missing = [(d["target"],dict(address=announced[d["target"]]["/forretningsadresse/adresse/0"]))
                       for d in after if d["field"]=="address" and d["outcome"]!="correct"]
            previous = json.loads((sync/"import-prior.json").read_bytes())
            current = json.loads((sync/"import-current.json").read_bytes())
            prior = json.loads((sync/"prior.json").read_bytes())
            rows = json.loads((sync.parent/"Salmon-OrganizationMemory-2026-12-14"/"records-1.json").read_bytes())
            vault.registry.mem.save([r for r in rows if r["org"] not in prior]+previous+current)
            result["addresses"] = experiment(vault,missing)
            supplied = [(k,dict(name=prior[k]["navn"],**fields)) for k,fields in missing]
            result["withName"] = experiment(vault,supplied)
        finally:
            vault.close()
    (root/"results.json").write_text(json.dumps(result,indent=2))
    print(result)


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
