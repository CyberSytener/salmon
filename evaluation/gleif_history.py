"""Cache observed changes to Norwegian LEI legal addresses."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
import time
from threading import Event
from public_links import _http_json, save

API = "https://api.gleif.org/api/v1/lei-records/"


def collect(pairs, output):
    output.mkdir(parents=True, exist_ok=True)
    records = [a for a,b in json.loads(pairs.read_bytes())]
    # Prefer records with archived names, then a reproducible sample.
    import random
    random.Random(421).shuffle(records)
    records.sort(key=lambda a:not a["aliases"])
    paused = Event()
    def fetch(row):
        if paused.is_set():
            return
        lei = row["lei"]
        path = output/(lei+".json")
        if path.exists():
            return
        url = API+lei+"/field-modifications?"+urlencode({"page[size]":200})
        for attempt in range(3):
            try:
                data = _http_json(url,timeout=20)
                break
            except (URLError,TimeoutError) as error:
                if getattr(error,"code",0)==429:
                    paused.set()
                    print("GLEIF rate limit. Resume with the same cache later.",flush=True)
                    return
                if getattr(error,"code",0) in (400,404):
                    print(lei,error,flush=True)
                    return
                if attempt == 2:
                    print(lei,error,flush=True)
                    return
                time.sleep(2**attempt)
        changes = []
        for item in data["data"]:
            a = item["attributes"]
            if a.get("recordType")=="LEI" and "/lei:LegalAddress/" in a["field"] and a["valueOld"] and a["valueNew"]:
                changes.append(dict(a,id=item["id"]))
        save(path,dict(key=row["key"],lei=lei,url=url,changes=changes,total=data["meta"]["pagination"]["total"]))
        time.sleep(.3)
    with ThreadPoolExecutor(4) as pool:
        for i,_ in enumerate(pool.map(fetch,records[:640]),1):
            if i%100==0:
                print(i,flush=True)


if __name__=="__main__":
    collect(*map(Path,sys.argv[1:]))
