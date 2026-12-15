"""Materialize verified joins only. Compare the resulting edges to projected source keys."""
from collections import Counter
import hashlib,json,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"outputs/redactor"))
from public_links import KART,parties,save
from norway_open_data import _pick_localized,format_ted_notice_md
import hub,registry_index


def build(base,root):
    os.environ["REDACTOR_EMBED_URL"]=""
    raw=root/"raw"
    source=base/"public/snapshot.json"
    snap=json.loads(source.read_bytes())
    extra=json.loads((raw/"extra.json").read_bytes())
    snap["companies"].update(extra)
    leis=json.loads((raw/"lei.json").read_bytes()) if (raw/"lei.json").exists() else {}
    units={k:v for k,v in snap["units"].items() if v["overordnetEnhet"] in snap["companies"]}
    known=set(units)|set(snap["companies"])
    towns={r["kommunenummer"]:r["kommunenavn"] for r in json.loads((raw/"municipalities.json").read_bytes())}
    notices={n["publication-number"]:n for path in sorted(raw.glob("ted-*.json")) for n in json.loads(path.read_bytes())["notices"]}
    manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [source,*sorted(raw.glob("*.json"))]}
    marker=root/"manifest.json"
    database=root/"linked.db"
    if database.exists() and (not marker.exists() or json.loads(marker.read_bytes())!=manifest):
        raise ValueError("New snapshot requires a fresh directory")
    save(marker,manifest)
    expected=set()
    skipped=Counter()
    evidence=[]
    def documents():
        for code,name in towns.items():
            yield f"kartverket-{code}.md",f"# Kommune: {name}\nKommunenummer: {code}\n",KART+"/"+code
        for filename,text,url in registry_index.documents(snap):
            if filename.startswith("brreg-unit-"):
                key=filename[11:-3]
                unit=units[key]
                expected.add((key,unit["overordnetEnhet"],"UNIT_OF"))
                code=unit["forretningsadresse"].get("kommunenummer")
                if code in towns:
                    text+=f"Kommunenummer: {code}\n"
                    expected.add((key,"NO-"+code,"LOCATED_IN"))
            yield filename,text,url
        for lei,r in leis.items():
            if r["key"] not in snap["companies"]:
                skipped["lei_unresolved"]+=1
                continue
            expected.add((lei,r["key"],"IDENTIFIES"))
            text=f"# LEI: {r['name']}\nLEI: {lei}\nRegistered as: {r['key']}\nStatus: {r['status']}\n"
            yield f"gleif-{lei}.md",text,"https://api.gleif.org/api/v1/lei-records/"+lei
        for key,n in notices.items():
            title=" ".join(_pick_localized(n.get("notice-title")).split())
            item={"publication-number":key,"notice-title":title,"publication-date":n["publication-date"]}
            edges={}
            for role in ("buyer","winner"):
                pair=parties(n,role)
                if not pair or pair[1] not in known:
                    skipped[role+("_unresolved" if pair else "_ambiguous_or_missing")]+=1
                    continue
                name,number=pair
                item[role+"-name"]=[name]
                item[role+"-identifier"]=[number]
                expected.add(("TED-"+key,number,role.upper()))
                row=units[number] if number in units else snap["companies"][number]
                edges[role]=[number,name,row["navn"]]
            evidence.append(dict(id=key,date=n["publication-date"][:10],title=title,**edges))
            yield f"ted-nor-{key}.md",format_ted_notice_md(item,"result"),"https://ted.europa.eu/en/notice/-/detail/"+key

    start=time.perf_counter()
    vault=hub.KnowledgeHub(database)
    try:
        stats=registry_index.ingest(vault,snap,source_documents=documents())
    finally:
        vault.close()
    stats["ingestSeconds"]=round(time.perf_counter()-start,2)
    vault=hub.KnowledgeHub(database)
    try:
        db=vault.conn
        actual={tuple(r) for r in db.execute("""SELECT a.public_id,b.public_id,l.relation FROM domain_links l
            JOIN norway_records a ON l.from_uuid=a.object_uuid AND l.source_id=a.source_id
            JOIN norway_records b ON l.to_uuid=b.object_uuid""")}
        if actual!=expected or len(actual)!=db.execute("SELECT count(*) FROM domain_links").fetchone()[0]:
            raise ValueError((len(actual),len(expected),list(expected-actual)[:4],list(actual-expected)[:4]))
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite integrity")
        count=0
        for sha,blob in db.execute("SELECT s.sha256,b.payload FROM sources s JOIN source_blobs b ON b.source_id=s.id"):
            if hashlib.sha256(vault.vault.decrypt_blob(blob)).hexdigest()!=sha:
                raise ValueError("Corrupt source")
            count+=1
        if count!=stats["sources"]:
            raise ValueError("Source count mismatch")
    finally:
        vault.close()
    stats.update(edges=dict(Counter(t for _,_,t in actual)),dbBytes=database.stat().st_size,
                 extraCompanies=len(extra),municipalities=len(towns),notices=len(notices),skipped=dict(skipped),
                 both=sum("buyer" in r and "winner" in r for r in evidence),
                 either=sum("buyer" in r or "winner" in r for r in evidence))
    save(root/"evidence.json",evidence)
    save(root/("import.json" if stats["new"] else "replay.json"),stats)
    print(stats)


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
