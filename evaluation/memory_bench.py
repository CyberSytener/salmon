"""Compare current-only vs historical retrieval without providing the target ID to the resolver."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys
import time
import hub
from org_memory import Memory, brreg, normalize


def changes(folder,pairs):
    keys = {a["lei"]:a["key"] for a,b in pairs}
    for f in sorted((folder/"address").glob("*.json")):
        data = json.loads(f.read_bytes())
        if data["lei"] not in keys:
            continue
        key = keys[data["lei"]]
        assert key==data["key"]
        events = defaultdict(dict)
        latest = {}
        for change in data["changes"]:
            field = {"FirstAddressLine":"address","PostalCode":"postcode","City":"city"}.get(
                change["field"].rsplit(":",1)[-1])
            if field and change.get("valueOld") and change.get("valueNew"):
                if normalize(field,change["valueOld"])!=normalize(field,change["valueNew"]):
                    stamp = change["date"][:10]
                    events[stamp][field] = change["valueOld"]
                    if field not in latest or stamp>latest[field][0]:
                        latest[field] = (stamp,change["valueNew"])
        for field,(stamp,value) in latest.items():
            yield dict(org=key,source="GLEIF",start=stamp,fields={field:value})
        for stamp,fields in events.items():
            yield dict(org=key,source="GLEIF",end=stamp,fields=fields)


def measure(store,queries,output):
    rows = []
    stats = {}
    for group,tests in queries.items():
        stats[group] = {}
        for mode in ("current","history"):
            counts = Counter()
            start = time.perf_counter()
            for expected,fields in tests:
                answer = store.resolve(fields,current=mode=="current")
                key = answer.get("org")
                outcome = "correct" if key==expected else "wrong" if key else answer["status"]
                counts[outcome] += 1
                rows.append(dict(group=group,mode=mode,target=expected,decision=answer,outcome=outcome))
            stats[group][mode] = dict(counts,n=len(tests),ms=round(1000*(time.perf_counter()-start),1))
    output.write_text(json.dumps(rows,indent=2))
    return stats


def run(history,pairs_path,root):
    pairs = json.loads(pairs_path.read_bytes())
    entities = json.loads((root/"brreg-selected.json").read_bytes())
    rows = []
    queries = defaultdict(list)
    for key,row in entities.items():
        observations = brreg(row,"2026-12-13")
        rows.extend(observations)
        for e in observations[:-1]:
            if normalize("name",e["fields"]["name"])!=normalize("name",row["navn"]):
                queries["BRREG replay"].append((key,e["fields"]))
    for a,b in pairs:
        key = a["key"]
        assert key==b["key"]
        rows.append(dict(org=key,source="GLEIF",start="2026-12-13",fields={"lei":a["lei"]}))
        for alias in a["aliases"]:
            if alias["type"]=="PREVIOUS_LEGAL_NAME":
                queries["GLEIF name"].append((key,dict(name=alias["name"])))
        if normalize("name",a["name"])!=normalize("name",entities[key]["navn"]):
            queries["GLEIF different"].append((key,dict(name=a["name"])))
    for event in changes(history,pairs):
        rows.append(event)
        if "end" in event and "address" in event["fields"]:
            queries["GLEIF address replay"].append((event["org"],event["fields"]))
    for offset in range(0,len(rows),15000):
        batch = rows[offset:offset+15000]
        (root/f"records-{1+offset//15000}.json").write_text(json.dumps(batch,ensure_ascii=False),encoding="utf8")
    database = root/"registry-memory.db"
    vault = hub.KnowledgeHub(database)
    store = Memory(vault)
    start = time.perf_counter()
    added = store.save(rows)
    elapsed = time.perf_counter()-start
    assert store.save(rows)==0
    vault.close()
    vault = hub.KnowledgeHub(database)
    try:
        store = Memory(vault)
        assert vault.conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        size = vault.conn.execute("SELECT COUNT(*) FROM org_history").fetchone()[0]
        stats = measure(store,queries,root/"decisions.json")
        # Remove all observations of the GLEIF name targets within a rolled-back transaction.
        missing = queries["GLEIF name"]
        try:
            vault.conn.execute("SAVEPOINT absent")
            vault.conn.executemany("DELETE FROM org_history WHERE organization=?",
                [(store.idx("key",key),) for key in {k for k,_ in missing}])
            stats["absent"] = dict(Counter(store.resolve(f)["status"] for _,f in missing))
        finally:
            vault.conn.execute("ROLLBACK TO absent")
            vault.conn.execute("RELEASE absent")
        assert vault.conn.execute("SELECT COUNT(*) FROM org_history").fetchone()[0]==size
    finally:
        vault.close()
    result = dict(organizations=len(entities),events=size,added=added,seconds=round(elapsed,2),
                  databaseBytes=database.stat().st_size,stats=stats)
    (root/"results.json").write_text(json.dumps(result,indent=2))
    print(result)


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
