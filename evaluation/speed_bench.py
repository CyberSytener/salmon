"""Compare a pinned prior planner to the new scheduler, alternating order per round."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time
from statistics import median

import hub
from evidence_bench import Meter
from utility_bench import datasets


def attempt(vault,planner,tests):
    meter = Meter()
    cpu = time.process_time()
    start = time.perf_counter()
    update = planner.run(manual=True,request=meter)
    seconds = time.perf_counter()-start
    cpu = time.process_time()-cpu
    assert not update["failed"] and not update["utility"]["budget"],update
    predictions = []
    for target,fields in tests:
        r = planner.mem.resolve(fields)
        predictions.append(r.get("org") if set(fields)<=set(r.get("evidence",[])) else None)
    tp = sum(bool(k) and k==p for (k,_),p in zip(tests,predictions))
    fp = sum(bool(p) and k!=p for (k,_),p in zip(tests,predictions))
    assert not vault.conn.execute("SELECT count(*) FROM org_pending WHERE id NOT IN (SELECT request FROM org_probes)").fetchone()[0]
    return dict(tp=tp,fp=fp,seconds=round(seconds,5),cpu=round(cpu,5),http=len(meter.calls),
                size=sum(r["bytes"] for r in meter.calls),waves=update.get("waves",[]),
                digest=hashlib.sha256(json.dumps(predictions).encode()).hexdigest()),predictions


def run(pairs_path,baseline,out,rounds=3):
    assert hashlib.sha256(baseline.read_bytes()).hexdigest() in {
        "601f6b099b77b5aec197d5db3a1d7af8b264a6979a3cf2e4d101c8390369b7c3",
        "284666cffc7c17bd791a86d4ab897f078c3ec8d6c5e8e38f37e97945ee0dede5",
    }
    spec = importlib.util.spec_from_file_location("baseline",baseline)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    pairs = json.loads(pairs_path.read_bytes())
    rows = []
    for group,tests,hidden in datasets(pairs):
        catalog = []
        for a,b in pairs:
            fields = dict(name=b["name"])
            if b.get("street") and b["key"] not in hidden:
                fields["address"] = b["street"]
            catalog.append(dict(org=b["key"],source="BRREG",start="2026-12-13",fields=fields))
            catalog.append(dict(org=b["key"],source="GLEIF",start="2026-12-13",fields=dict(lei=a["lei"])))
        with TemporaryDirectory() as temp:
            vault = hub.KnowledgeHub(Path(temp)/"test.db")
            snapshot = sqlite3.connect(":memory:")
            try:
                mem = vault.registry.mem
                mem.save(catalog)
                for _,fields in tests:
                    mem.track(fields)
                planners = dict(previous=old.Planner(mem),current=vault.registry.planner)
                vault.conn.backup(snapshot)
                history = []
                for i in range(rounds):
                    row = dict(group=group,round=i+1)
                    results = {}
                    for mode in (list(planners) if i%2==0 else list(reversed(planners))):
                        snapshot.backup(vault.conn)
                        if mode=="current":
                            with vault.conn:
                                vault.conn.executemany("INSERT INTO org_latency VALUES(?,?,?)",history)
                        row[mode],results[mode] = attempt(vault,planners[mode],tests)
                        if mode=="current":
                            history = list(vault.conn.execute("SELECT * FROM org_latency"))
                    row["different"] = sum(a!=b for a,b in zip(*results.values()))
                    rows.append(row)
                    out.write_text(json.dumps(rows,indent=2))
                    print(group,i,row["different"],row["current"]["tp"],row["previous"]["seconds"],
                          row["current"]["seconds"],[w["workers"] for w in row["current"]["waves"]],flush=True)
            finally:
                snapshot.close()
                vault.close()
    for mode in planners:
        for metric in ("seconds","cpu","tp","fp","http","size"):
            values = [sum(r[mode][metric] for r in rows if r["round"]==i+1) for i in range(rounds)]
            print(mode,metric,values,median(values))


if __name__=="__main__":
    run(*map(Path,sys.argv[1:4]),rounds=int(sys.argv[4]) if len(sys.argv)>4 else 3)
