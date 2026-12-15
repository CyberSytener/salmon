"""Storage and link integrity at 1,000 approved transcripts, without OCR."""
import json,os,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import forms
import hub


def run(out):
    os.environ["REDACTOR_EMBED_URL"]=""
    with TemporaryDirectory() as tmp:
        db=Path(tmp)/"stress.db"
        vault=hub.KnowledgeHub(db)
        def put(i):
            fields=[dict(kind=k,text=v,confirmed=True) for k,v in
                    [("name",f"Testperson {i}"),("identifier",f"ID{i:07}"),
                     ("contact",f"shared{i//2}@example.org"),("address",f"Testgata {i} Oslo")]]
            return vault.ingest_reviewed_form(f"doc-{i}".encode(),0,fields)["id"]
        try:
            start=perf_counter()
            ids=[put(i) for i in range(1000)]
            elapsed=perf_counter()-start
            assert len(set(ids))==1000
            assert all(put(i)==ids[i] for i in range(0,1000,10))
        finally:
            vault.close()
        vault=hub.KnowledgeHub(db)
        try:
            assert vault.conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            counts=[vault.conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]
                    for table in ("sources","canonical_entities","entity_mentions")]
            assert counts==[1000,3500,4000]
            rows=vault.conn.execute("""SELECT m.entity_id,min(m.source_id),max(m.source_id),count(*)
                 FROM entity_mentions m JOIN canonical_entities e ON m.entity_id=e.id
                 WHERE e.kind='contact' GROUP BY m.entity_id""").fetchall()
            assert len(rows)==500 and {(a,b,n) for _,a,b,n in rows}=={(ids[i],ids[i+1],2) for i in range(0,1000,2)}
            start=perf_counter()
            for entity,a,b,_ in rows[::10]:
                g=vault.graph(focus_entity_id=entity)
                assert {node["sourceId"] for node in g["nodes"] if node["nodeType"]=="source"}=={a,b}
                assert "@example.org" not in json.dumps(g)
            ms=(perf_counter()-start)*1000/50
        finally:
            vault.close()
        report=dict(sources=counts[0],entities=counts[1],mentions=counts[2],pairs=len(rows),repeat=100,
                    graphQueries=50,meanQueryMs=round(ms,2),ingestSeconds=round(elapsed,2),dbBytes=db.stat().st_size)
        (out/"volume.json").write_text(json.dumps(report,indent=2))
        print(report)


if __name__=="__main__":
    run(Path(sys.argv[1]))
