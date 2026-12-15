"""Replay frozen live BRREG notifications and independently fetched cards in a new vault."""
import json
from pathlib import Path
import sys,time
from collections import Counter
from tempfile import TemporaryDirectory
import hub
from org_memory import brreg, normalize


def run(root,previous):
    def read(name):
        return json.loads((root/(name+".json")).read_bytes())
    old,new,announced = read("prior"),read("current"),read("announced")
    assert old.keys()==new.keys()==announced.keys()
    rows = json.loads((previous/"records-1.json").read_bytes())
    background = [row for row in rows if row["org"] not in old]
    queries = []
    for org,prior in old.items():
        before = brreg(prior,"2026-12-13")
        background.extend(before)
        for k,path in [("name","/navn"),("address","/forretningsadresse/adresse/0")]:
            value = announced[org].get(path)
            previous_value = before[-1]["fields"].get(k)
            if k=="address":
                previous_value = ((prior.get("forretningsadresse") or {}).get("adresse") or [""])[0]
            if value and (not previous_value or normalize(k,previous_value)!=normalize(k,value)):
                queries.append((org,k,value))
    cards = [row for item in new.values() for row in brreg(item,"2026-12-14")]
    feed = read("feed")
    cursor = max(row["oppdateringsid"] for row in feed)
    with TemporaryDirectory() as folder:
        path = Path(folder)/"demo.db"
        vault = hub.KnowledgeHub(path)
        store = vault.registry.mem
        store.save(background)
        def score(tracking):
            decisions = []
            for key,field,value in queries:
                result = (store.track if tracking else store.resolve)({field:value})
                prediction = result.get("org")
                outcome = ("correct" if key==prediction else "wrong" if prediction else result["status"])
                decisions.append(dict(field=field,target=key,result=result,outcome=outcome))
            return decisions
        before = score(True)
        pending = store.pending()["counts"]
        vault.close()
        vault = hub.KnowledgeHub(path)
        store = vault.registry.mem
        start = time.perf_counter()
        update = vault.registry.apply("BRREG",cards,{},cursor,len(feed))
        elapsed = time.perf_counter()-start
        after = score(False)
        for (_,field,value),decision in zip(queries,after):
            key=store.idx("pending",[(field,normalize(field,value))],"")
            row=store.db.execute("SELECT decision FROM org_pending WHERE id=?",(key,)).fetchone()
            assert json.loads(store.crypto.decrypt_text(row[0]))==decision["result"]
        repeat = vault.registry.apply("BRREG",cards,{},cursor,len(feed))
        assert not any(repeat[k] for k in ("added","rechecked","recovered"))
        counts = store.pending()["counts"]
        # Previously collected GLEIF affiliations are checked against the public authority number.
        gleif = read("gleif")
        g = vault.registry.apply("GLEIF",gleif,{},0,len(gleif))
        g2 = vault.registry.apply("GLEIF",gleif,{},0,len(gleif))
        assert not g2["added"] and not g2["rechecked"]
        assert store.db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        total = store.db.execute("SELECT count(distinct organization) FROM org_history").fetchone()[0]
        vault.close()
    def summary(decisions):
        return {field:dict(Counter(d["outcome"] for d in decisions if d["field"]==field))
                for field in ("name","address")}
    results=dict(organizations=total,queries=len(queries),before=summary(before),after=summary(after),
                 queued=pending,final=counts,update=update,seconds=round(elapsed,3),repeat=repeat,gleif=g,gleifRepeat=g2)
    (root/"results.json").write_text(json.dumps(results,indent=2))
    (root/"decisions.json").write_text(json.dumps(dict(before=before,after=after),indent=2))
    print(results)


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
