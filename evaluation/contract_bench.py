"""Compare generic JSON ingestion with v1 records, using the same public BRREG payloads."""
import sys, json, time, hashlib, tempfile, statistics, os
from pathlib import Path

app,source,out = map(Path,sys.argv[1:4])
sys.path.insert(0,str(app))
os.environ["REDACTOR_EMBED_URL"]=""
import hub

rows = json.loads(source.read_bytes())
records = [dict(key=k,data=v) for k,v in list(rows.items())[:int(sys.argv[4])]]
with tempfile.TemporaryDirectory() as temp:
    db = Path(temp)/"test.db"
    h = hub.KnowledgeHub(db)
    current = hasattr(h,"ingest_records")
    def ingest():
        ids = []
        for pos in range(0,len(records),50):
            batch = records[pos:pos+50]
            if current:
                reply = h.ingest_records(dict(version=1,connector="brreg",records=batch))
                ids.extend(row["id"] for row in reply["records"])
            else:
                for item in batch:
                    uri = "record://brreg/"+item["key"]
                    name = "record-"+h.vault.blind_index(uri)[5:]+".json"
                    raw = json.dumps(item["data"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
                    ids.append(h.ingest_bytes(name,raw,uri=uri)["id"])
        return ids
    def measure(fn):
        t = time.perf_counter()
        value = fn()
        return value,round(time.perf_counter()-t,5)
    try:
        ids,elapsed = measure(ingest)
        same,repeat = measure(ingest)
        assert ids==same and len(set(ids))==len(records)
        def latency(fn):
            fn()
            return round(1000*statistics.median(measure(fn)[1] for _ in range(15)),4)
        result = dict(records=len(ids),insertSec=elapsed,replaySec=repeat,
                      listMs=latency(lambda:h.list_sources(100)),
                      readMs=latency(lambda:h.get_source(ids[-1])),
                      searchMs=latency(lambda:h.search("OSLO",limit=8)))
        if current:
            result["contextMs"] = latency(lambda:h.evidence_context("OSLO"))
        result["counts"] = {t:h.conn.execute("SELECT count(*) FROM "+t).fetchone()[0]
                             for t in ("sources","chunks","facts","entity_mentions","timeline_events","builds","audit_log")}
        result["searchDigest"] = hashlib.sha256(json.dumps([
            [(i["sourceId"],i["chunkId"],i["score"],i["text"]) for i in h.search(q,limit=10)]
            for q in ("OSLO","BERGEN","aksjeselskap","Trondheim","postnummer","kommune","konkurs")],
            ensure_ascii=False).encode()).hexdigest()
        assert h.conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        h.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        result["dbBytes"] = db.stat().st_size
        out.write_text(json.dumps(result,indent=2))
        print(result,flush=True)
    finally:
        h.close()
