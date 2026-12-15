"""Project a bounded sample of public Norwegian LEIs and verify registry numbers with BRREG."""
from pathlib import Path
from urllib.error import URLError
import json,re,sys,time
from public_links import fetch_entities, save, valid, _http_json

ENDPOINT="https://api.gleif.org/api/v1/lei-records?filter[entity.legalAddress.country]=NO&page[size]=200&page[number]="


def fetch(root,pages=15):
    root.mkdir(exist_ok=True,parents=True)
    records={}
    for page in range(1,pages+1):
        path=root/f"lei-{page:03}.json"
        if not path.exists():
            url=ENDPOINT+str(page)
            for attempt in range(4):
                try:
                    obj=_http_json(url,timeout=45)
                    break
                except (URLError,TimeoutError):
                    if attempt==3:
                        raise
                    time.sleep(3**attempt)
            selected=[]
            for item in obj["data"]:
                attr=item["attributes"]
                ent=attr["entity"]
                key=re.sub(r"\s+","",ent.get("registeredAs") or "")
                lei=item["id"]
                if ((ent.get("registeredAt") or {}).get("id")=="RA000472" and valid(key)
                        and ent["status"]=="ACTIVE" and ent["jurisdiction"]=="NO"
                        and re.fullmatch("[A-Z0-9]{18}[0-9]{2}",lei)):
                    selected.append(dict(lei=lei,key=key,name=" ".join(ent["legalName"]["name"].split()),
                                         status=attr["registration"]["status"]))
            save(path,dict(url=url,meta=obj["meta"],records=selected))
            time.sleep(.7)
        data=json.loads(path.read_bytes())
        for r in data["records"]:
            records[r["lei"]]=r
    save(root/"records.json",records)
    ids=sorted({r["key"] for r in records.values()})
    print(len(records),"LEIs",len(ids),"registry numbers",flush=True)
    fetch_entities(root,ids)


if __name__=="__main__":
    fetch(Path(sys.argv[1]))
