"""Cache public NO organisational fields only. Separate pages from the first pilot."""
from concurrent.futures import ThreadPoolExecutor
import json, re, sys, time
from pathlib import Path
from urllib.error import URLError
from registry_match import save
from gleif_snapshot import ENDPOINT, valid, _http_json
from registry_snapshot import BRREG_ENHETER_URL


def cached(path, url, project):
    if not path.exists():
        for attempt in range(5):
            try:
                data = _http_json(url, timeout=45)
                break
            except (URLError, TimeoutError):
                if attempt == 4:
                    raise
                time.sleep(2**attempt)
        save(path, dict(url=url, rows=list(project(data))))
        time.sleep(.6)
    data = json.loads(path.read_bytes())
    if data["url"] != url:
        raise ValueError("Stale page")
    return data["rows"]


def leis(data):
    for item in data["data"]:
        e = item["attributes"]["entity"]
        k = re.sub(r"\s+", "", e.get("registeredAs") or "")
        if (valid(k) and e["status"] == "ACTIVE" and e["jurisdiction"] == "NO"
                and (e.get("registeredAt") or {}).get("id") == "RA000472"):
            a = e["legalAddress"]
            yield dict(key=k, lei=item["id"], name=e["legalName"]["name"],
                       aliases=e.get("otherNames") or [], city=a.get("city"),
                       zip=a.get("postalCode"), street=" ".join(a.get("addressLines") or []))


def companies(data):
    for e in data.get("_embedded", {}).get("enheter", []):
        a = e.get("forretningsadresse") or {}
        if valid(e["organisasjonsnummer"]) and e.get("navn"):
            yield dict(key=e["organisasjonsnummer"], name=e["navn"], city=a.get("poststed"),
                       zip=a.get("postnummer"), street=" ".join(a.get("adresse") or []),
                       form=e.get("organisasjonsform", {}).get("kode"))


def collect(root, end):
    root.mkdir(exist_ok=True, parents=True)
    records = {}
    def fetch(i):
        return cached(root/f"gleif-{i}.json", ENDPOINT+str(i), leis)
    with ThreadPoolExecutor(2) as pool:
        for page in pool.map(fetch, range(16, end+1)):
            records.update((r["key"], r) for r in page)
        keys = sorted(records)
        print(len(keys), "GLEIF", flush=True)
        def lookup(i):
            group = ",".join(keys[i:i+50])
            return cached(root/f"brreg-{i}.json", BRREG_ENHETER_URL+"?organisasjonsnummer="+group+"&size=50", companies)
        catalog = {}
        for page in pool.map(lookup, range(0, len(keys), 50)):
            catalog.update((r["key"], r) for r in page)
    save(root/"pairs.json", [[records[k], catalog[k]] for k in keys if k in catalog])
    print(len(catalog), "BRREG")


if __name__ == "__main__":
    collect(Path(sys.argv[1]), int(sys.argv[2]))
