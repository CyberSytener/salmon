"""Import a public organisation snapshot into a dedicated Salmon database, then audit exact joins."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import hub
from registry_snapshot import UNITS, BRREG_ENHETER_URL, valid
from norway_open_data import format_company_dossier_md


def documents(snapshot):
    for key,row in sorted(snapshot["companies"].items()):
        if not valid(key) or row["organisasjonsnummer"]!=key:
            raise ValueError("Invalid entity number")
        yield "brreg-"+key+".md",format_company_dossier_md(row,None,[]),BRREG_ENHETER_URL+"/"+key
    for key,row in sorted(snapshot["units"].items()):
        parent=row["overordnetEnhet"]
        if parent not in snapshot["companies"]:
            continue
        if not valid(key) or key!=row["organisasjonsnummer"] or key==parent:
            raise ValueError("Invalid unit number")
        address=row["forretningsadresse"]
        lines=["# Underenhet: "+row["navn"],"Organisasjonsnummer: "+key,"Overordnet enhet: "+parent,
               "Hovedenhet: "+snapshot["companies"][parent]["navn"],
               "Kommune: "+address.get("kommune",""),"Poststed: "+address.get("poststed",""),
               "Næringskode: "+row["naeringskode1"].get("kode",""),
               "Antall ansatte: "+str(row["antallAnsatte"])]
        yield "brreg-unit-"+key+".md","\n".join(lines)+"\n",UNITS+"/"+key


def ingest(vault,snapshot,*,source_documents=None):
    db=vault.conn
    with vault.lock,db:
        build=db.execute("""INSERT INTO builds(build_kind,trigger_ref,status,health_json,metrics_json,created_at)
            VALUES ('BRREG_IMPORT','registry_snapshot','RUNNING','[]','{}',?)""",(time.time(),)).lastrowid
        new=0
        i=0
        stream=source_documents if source_documents is not None else documents(snapshot)
        for i,(name,text,url) in enumerate(stream,1):
            source=vault.ingest_bytes(name,text.encode("utf8"),uri=url,use_model=False,_registry_build=build)
            new+=int(not source["deduplicated"])
            if i%1000==0:
                print(i,new,flush=True)
        actions=vault.foundry._evaluate_rules_locked(build_id=build)
        stats=dict(sources=i,new=new,actions=actions)
        db.execute("UPDATE builds SET status='SUCCEEDED',metrics_json=? WHERE id=?",(json.dumps(stats),build))
    vault.foundry.log_audit("FOUNDRY_BUILD",f"build:{build}",details=stats)
    return stats


def audit(vault,snapshot):
    db=vault.conn
    expected={(k,r["overordnetEnhet"]) for k,r in snapshot["units"].items()
              if r["overordnetEnhet"] in snapshot["companies"]}
    actual=set(db.execute("""SELECT a.public_id,b.public_id FROM domain_links l
        JOIN norway_records a ON a.object_uuid=l.from_uuid AND a.source_id=l.source_id
        JOIN norway_records b ON b.object_uuid=l.to_uuid
        WHERE l.relation='UNIT_OF' AND a.registry='BRREG_UNIT' AND b.registry='BRREG'""").fetchall())
    actual={tuple(r) for r in actual}
    if actual!=expected:
        raise ValueError(f"Graph mismatch, missing {len(expected-actual)}, unexpected {len(actual-expected)}")
    if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("SQLite check failed")
    count=0
    for sha,payload in db.execute("SELECT s.sha256,b.payload FROM sources s JOIN source_blobs b ON s.id=b.source_id"):
        if hashlib.sha256(vault.vault.decrypt_blob(payload)).hexdigest()!=sha:
            raise ValueError("Digest mismatch")
        count+=1
    if count!=len(expected)+len(snapshot["companies"]):
        raise ValueError("Unexpected source count")
    groups=Counter(p for _,p in actual)
    return dict(verifiedSources=count,verifiedLinks=len(actual),multiUnit=sum(n>1 for n in groups.values()),
                largest=[(key,snapshot["companies"][key]["navn"],n) for key,n in groups.most_common(10)],
                excluded=len(snapshot["units"])-len(expected),removed=snapshot["removed"])


def main(root):
    os.environ["REDACTOR_EMBED_URL"]=""
    source=root/"public/snapshot.json"
    snapshot=json.loads(source.read_bytes())
    for filename,digest in snapshot["pages"].items():
        if Path(filename).name!=filename or hashlib.sha256((source.parent/filename).read_bytes()).hexdigest()!=digest:
            raise ValueError("Page integrity check failed")
    database=root/"registry.db"
    fingerprint=hashlib.sha256(source.read_bytes()).hexdigest()
    marker=root/"registry.sha256"
    if database.exists() and (not marker.exists() or marker.read_text()!=fingerprint):
        raise ValueError("Use an isolated output directory for each new snapshot")
    marker.write_text(fingerprint)
    t=time.perf_counter()
    vault=hub.KnowledgeHub(database)
    try:
        stats=ingest(vault,snapshot)
    finally:
        vault.close()
    stats["elapsed"]=round(time.perf_counter()-t,2)
    vault=hub.KnowledgeHub(database)
    try:
        stats.update(audit(vault,snapshot))
    finally:
        vault.close()
    stats.update(dbBytes=database.stat().st_size,sha256=fingerprint)
    (root/("import.json" if stats["new"] else "replay.json")).write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding="utf8")
    print(stats)


if __name__=="__main__":
    main(Path(sys.argv[1]))
