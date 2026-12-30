"""Download blank public forms only, never submit content."""

from pathlib import Path
import requests, bs4, hashlib, re, time, json
from urllib.parse import urljoin, urlsplit
from concurrent.futures import ThreadPoolExecutor
from collections import Counter

BASE = Path(__file__).resolve().parent
CACHE = BASE.parents[3] / "saap03-local"
hosts = {
    "www.opm.gov",
    "www.uscis.gov",
    "www.uscourts.gov",
    "www.dol.gov",
    "www.gov.uk",
    "assets.publishing.service.gov.uk",
}


def get(url):
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in hosts:
        return b""
    path = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if path.exists():
        return path.read_bytes()
    time.sleep(0.25)
    try:
        with requests.get(url, timeout=12, allow_redirects=False, stream=True) as r:
            if r.status_code != 200:
                return b""
            b = r.raw.read(10000001, decode_content=True)
            if len(b) > 10000000:
                return b""
            path.write_bytes(b)
            return b
    except (requests.RequestException, OSError):
        return b""


def links(url, selector="a[href]"):
    soup = bs4.BeautifulSoup(get(url), "html.parser")
    return list(
        dict.fromkeys(
            urljoin(url, a["href"]).split("#")[0] for a in soup.select(selector)
        )
    )


def index(src):
    urls = []
    if src == "opm":
        for cat in ["opm", "standard", "optional", "retirement-and-insurance"]:
            urls.extend(links("https://www.opm.gov/forms/" + cat + "-forms/"))
    if src == "dol":
        for cat in [
            "FECA/regs/compliance/forms",
            "dcmwc/regs/compliance/blforms",
            "energy/regs/compliance/claimant_forms",
        ]:
            urls.extend(links("https://www.dol.gov/agencies/owcp/" + cat))
    if src == "uscis":
        for u in links("https://www.uscis.gov/forms/all-forms", "main a[href]"):
            if re.fullmatch(r"https://www.uscis.gov/[a-z]-\d+[a-z]*", u):
                urls.append(
                    "https://www.uscis.gov/sites/default/files/document/forms/"
                    + u.split("/")[-1]
                    + ".pdf"
                )
    if src == "courts":
        for cat in ["civil", "criminal", "bankruptcy"]:
            prefix = "https://www.uscourts.gov/forms-rules/forms/"
            for u in links(prefix + cat + "-forms", "main table a[href]")[:32]:
                if u.startswith(prefix) and "?" not in u:
                    urls.extend(
                        [
                            v
                            for v in links(u, "main a[href]")
                            if v.lower().endswith(".pdf") and "guide-vol" not in v
                        ][:1]
                    )
    if src == "hmcts":
        for cat in [
            "administrative-court",
            "adoption",
            "civil",
            "bankruptcy-and-insolvency",
            "family-law",
            "divorce-and-civil-partnership-dissolution",
            "residential-property-first-tier-tribunal",
        ]:
            for u in links(
                "https://www.gov.uk/government/collections/" + cat + "-forms",
                "main a[href]",
            )[:100]:
                if "/government/publications/form-" in u:
                    urls.extend(
                        [
                            v
                            for v in links(u, "main a[href]")
                            if v.endswith(".pdf") and "assets.publishing" in v
                        ][:1]
                    )
                if len(urls) >= 45:
                    break
            if len(urls) >= 45:
                break
    result = []
    for u in dict.fromkeys(urls):
        if not u.lower().endswith(".pdf") or re.search(
            r"(largeprint|sample|instructions|[-_]sp\.pdf)", u, re.I
        ):
            continue
        b = get(u)
        if b.startswith(b"%PDF"):
            result.append(dict(source=src, url=u, sha256=hashlib.sha256(b).hexdigest()))
    (CACHE / (src + ".json")).write_text(json.dumps(result))
    print(src, len(result), flush=True)


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(index, ["dol", "opm", "uscis", "courts", "hmcts"]))
