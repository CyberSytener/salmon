"""Public TED awards and Kartverket municipalities linked to a BRREG snapshot."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import URLError

from registry_snapshot import valid, page, BRREG_ENHETER_URL
from norway_open_data import TED_SEARCH_URL, _http_json, _pick_localized

KART="https://ws.geonorge.no/kommuneinfo/v1/kommuner"
FIELDS="publication-number notice-title buyer-name buyer-identifier winner-name winner-identifier publication-date".split()


def save(path,data):
    tmp=path.with_suffix(".part")
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
    tmp.replace(path)


def parties(notice,role):
    names=notice.get(role+"-name") or {}
    if isinstance(names,dict):
        names=next((names[k] for k in ("nob","nor","nno","eng") if names.get(k)),next(iter(names.values()),[]))
    numbers=notice.get(role+"-identifier") or []
    if isinstance(names,str):
        names=[names]
    if isinstance(numbers,str):
        numbers=[numbers]
    if len(names)!=1 or len(numbers)!=1:
        return None
    value=re.sub(r"[ .-]","",str(numbers[0]).upper())
    m=re.fullmatch(r"(?:NO)?([0-9]{9})(?:MVA)?",value)
    if m and valid(m[1]) and isinstance(names[0],str) and names[0].strip():
        return [" ".join(names[0].split()),m[1]]


def fetch(root,base,period="publication-date>=20250101"):
    root.mkdir(exist_ok=True,parents=True)
    if not (root/"municipalities.json").exists():
        save(root/"municipalities.json",_http_json(KART))
    notices={}
    condition="buyer-country IN (NOR) AND form-type=result AND "+period
    index=1
    while True:
        path=root/f"ted-{index:03}.json"
        if not path.exists():
            query=dict(query=condition,
                       fields=FIELDS,limit=250,page=index,scope="ALL",paginationMode="PAGE_NUMBER")
            for attempt in range(4):
                try:
                    data=_http_json(TED_SEARCH_URL,method="POST",payload=query,timeout=45)
                    if data.get("timedOut"):
                        raise TimeoutError()
                    break
                except (URLError,TimeoutError):
                    if attempt==3:
                        raise
                    time.sleep(2**attempt)
            save(path,dict(query=query,received=datetime.now(timezone.utc).isoformat(),
                           total=data["totalNoticeCount"],notices=[{k:x[k] for k in FIELDS if k in x} for x in data["notices"]]))
            time.sleep(.25)
        data=json.loads(path.read_bytes())
        if data["query"]["query"]!=condition:
            raise ValueError("Use a new folder for a different TED period")
        for row in data["notices"]:
            key=row["publication-number"]
            if not re.fullmatch(r"[0-9]+-[0-9]{4}",key):
                raise ValueError(key)
            notices[key]=row
        if index*250>=data["total"]:
            break
        index+=1
    if len(notices)!=data["total"]:
        raise ValueError("Pagination drift: repeat in a new folder")
    snapshot=json.loads((base/"public/snapshot.json").read_bytes())
    known=set(snapshot["companies"])|set(snapshot["units"])
    ids=sorted({p[1] for row in notices.values() for role in ("buyer","winner") if (p:=parties(row,role))}-known)
    print(len(notices),"notices",len(ids),"additional ids",flush=True)
    fetch_entities(root,ids)


def fetch_entities(root,ids):
    extra={}
    for i in range(0,len(ids),50):
        group=ids[i:i+50]
        result=page(root,(f"extra-{i:05}",BRREG_ENHETER_URL,dict(organisasjonsnummer=",".join(group),size=50)))
        for r in result["records"]:
            key=r["organisasjonsnummer"]
            if key not in group:
                raise ValueError(key)
            extra[key]=r
    save(root/"extra.json",extra)
    print(len(extra),"verified additional companies")


if __name__=="__main__":
    fetch(*map(Path,sys.argv[1:]))
