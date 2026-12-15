"""Fetch first pages of public decisions. Labels come from source IDs, outside the PDF."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import re, sys, json, requests, pymupdf


def fetch(spec):
    label,url,ref = spec
    if label in previous:
        return previous[label]
    try:
        if label.startswith("uk"):
            html = requests.get(url,timeout=15).text
            url = re.search(r'https://assets.publishing.service.gov.uk/media/[^"]+?\.pdf',html,re.I)[0]
        path = root/(label+".pdf")
        if not path.exists():
            r = requests.get(url,timeout=25)
            r.raise_for_status()
            with pymupdf.open(stream=r.content,filetype="pdf") as pdf:
                with pymupdf.open() as one:
                    one.insert_pdf(pdf,from_page=0,to_page=0)
                    one.save(path)
        return dict(file=path.name,url=url,reference=ref)
    except Exception as exc:
        print(label,type(exc).__name__,flush=True)


if __name__=="__main__":
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True,parents=True)
    manifest = root/"sources.json"
    previous = {r["file"][:-4]:r for r in json.loads(manifest.read_text())} if manifest.exists() else {}
    count = int(sys.argv[2]) if len(sys.argv)>2 else 65
    url = "https://www.gov.uk/api/search.json?filter_content_store_document_type=employment_tribunal_decision"
    items = requests.get(f"{url}&count={count}",timeout=25).json()["results"]
    specs=[]
    for i,row in enumerate(items):
        match=re.search(r'(\d{7})-slash-(20\d\d)',row["link"])
        if match:
            specs.append((f"uk{i:02}","https://www.gov.uk"+row["link"],"/".join(match.groups())))
    specs += [(f"us{i}",f"https://docs.fcc.gov/public/attachments/DA-24-{i}A1.pdf",f"24-{i}") for i in range(100,155)]
    with ThreadPoolExecutor(4) as pool:
        rows = list(filter(None,pool.map(fetch,specs)))
    (root/"sources.json").write_text(json.dumps(rows,indent=2),encoding="utf8")
    print(len(rows))
