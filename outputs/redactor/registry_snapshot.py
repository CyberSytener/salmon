"""Collect a reproducible public BRREG snapshot. Retain only organisational attributes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from norway_open_data import BRREG_ENHETER_URL, _http_json

UNITS = BRREG_ENHETER_URL.rsplit("/",1)[0]+"/underenheter"


def valid(number):
    if not isinstance(number,str) or len(number)!=9 or not number.isascii() or not number.isdigit():
        return False
    return sum(int(c)*w for c,w in zip(number,(3,2,7,6,5,4,3,2,1)))%11==0


def project(row):
    data={k:row[k] for k in ("organisasjonsnummer","navn","overordnetEnhet","antallAnsatte",
          "stiftelsesdato","registreringsdatoEnhetsregisteret","konkurs","underAvvikling") if k in row}
    data["navn"]=" ".join(data["navn"].split())
    for k in ("organisasjonsform","naeringskode1"):
        data[k]={field:row[k][field] for field in ("kode","beskrivelse") if field in (row.get(k) or {})}
    address=row.get("beliggenhetsadresse") or row.get("forretningsadresse") or {}
    data["forretningsadresse"]={k:address[k] for k in ("kommune","kommunenummer","poststed","postnummer") if k in address}
    return data


def page(root,job):
    filename,endpoint,params=job
    url=endpoint+"?"+urlencode(params,safe=",")
    path=root/(filename+".json")
    if path.exists():
        data=json.loads(path.read_bytes())
        if data["url"]!=url:
            raise ValueError("Use a new directory for a different snapshot")
        return data
    for attempt in range(4):
        try:
            doc=_http_json(url,timeout=45)
            break
        except (HTTPError,URLError,TimeoutError) as e:
            if attempt==3 or getattr(e,"code",0) in (400,401,403,404):
                raise
            time.sleep(2**attempt)
    key=endpoint.rsplit("/",1)[1]
    rows=doc.get("_embedded",{}).get(key,[])
    if len(rows)>params["size"] or doc["page"]["number"]!=params.get("page",0):
        raise ValueError("Unexpected registry pagination")
    data=dict(url=url,received=datetime.now(timezone.utc).isoformat(),page=doc["page"],
              records=[project(r) for r in rows if valid(r.get("organisasjonsnummer"))])
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
    tmp.replace(path)
    return data


def collect(root):
    root.mkdir(parents=True,exist_ok=True)
    jobs=[]
    expected=0
    for lower,upper in [(50,99),(100,None)]:
        params=dict(size=1000,fraAntallAnsatte=lower)
        if upper:
            params["tilAntallAnsatte"]=upper
        def unit(i):
            return f"units-{lower}-{i:03}",UNITS,dict(params,page=i)
        first=page(root,unit(0))
        expected+=first["page"]["totalElements"]
        jobs.extend(unit(i) for i in range(first["page"]["totalPages"]))
    with ThreadPoolExecutor(3) as pool:
        def fetch(jobs):
            return pool.map(lambda job:page(root,job),jobs)
        units={}
        for data in fetch(jobs):
            for row in data["records"]:
                number=row["organisasjonsnummer"]
                parent=row.get("overordnetEnhet")
                if valid(parent) and parent!=number and (row.get("antallAnsatte") or 0)>=50:
                    if number in units and units[number]!=row:
                        raise ValueError("Conflicting units "+number)
                    units[number]=row
        ids=sorted({r["overordnetEnhet"] for r in units.values()})
        print(len(units),"units",len(ids),"parents",flush=True)
        companies={}
        jobs=[(f"companies-{i:05}",BRREG_ENHETER_URL,dict(organisasjonsnummer=",".join(ids[i:i+50]),size=50))
              for i in range(0,len(ids),50)]
        for i,data in enumerate(fetch(jobs)):
            requested=set(jobs[i][2]["organisasjonsnummer"].split(","))
            for row in data["records"]:
                number=row["organisasjonsnummer"]
                if number not in requested:
                    raise ValueError("Unexpected parent "+number)
                companies[number]=row
            if i%10==0:
                print(len(companies),"parents",flush=True)
    removed={}
    for number in sorted(set(ids)-companies.keys()):
        url=BRREG_ENHETER_URL+"/"+number
        detail=_http_json(url)
        if detail.get("organisasjonsnummer")!=number:
            raise ValueError("Incorrect registry identifier")
        if detail.get("slettedato"):
            removed[number]=dict(url=url,deleted=detail["slettedato"])
        else:
            companies[number]=project(detail)
    result=dict(removed=removed,expected=expected,units=units,companies=companies,
                missing=sorted(set(ids)-companies.keys()),
                pages={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob("*-*.json"))})
    (root/"snapshot.json").write_text(json.dumps(result,ensure_ascii=False),encoding="utf8")
    print("complete",len(units),len(companies),len(result["missing"]))


if __name__=="__main__":
    collect(Path(sys.argv[1]))
