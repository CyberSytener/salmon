"""Post-score standards audit. Keep frozen arithmetic and admissible proposals separate."""
import argparse
import csv
import json
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from extract import sha,absolute
from validation import NS,ROOT,CACHE,parse,need

@lru_cache(None)
def groups():
    result=set()
    for name,(_,digest) in json.loads((ROOT/"group-assets.json").read_bytes()).items():
        p=CACHE/name
        data=p.read_bytes()
        need(sha(data)==digest,"grouping list hash mismatch")
        if data.startswith(b"PK"):
            with ZipFile(p) as z:
                strings=["".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))]
                grid=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
                rows=[]
                for row in grid.findall(".//{*}row"):
                    values={}
                    for cell in row.findall("{*}c"):
                        pos=cell.attrib["r"].rstrip("0123456789")
                        value=cell.findtext("{*}v","")
                        values[pos]=strings[int(value)] if cell.get("t")=="s" else value
                    rows.append([values.get(c,"") for c in "ABCD"])
                header=rows[0]
                records=[dict(zip(header,r)) for r in rows[1:]]
        else:
            try:
                text=data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text=data.decode("cp1252")
            records=list(csv.DictReader(text.splitlines(),delimiter=";"))
        need(records and {"GroupingCode","GroupingCategory"}<=set(records[0]),"unrecognized list columns")
        result.update((r["GroupingCategory"].strip(),r["GroupingCode"].strip()) for r in records
                      if r["GroupingCategory"] and r["GroupingCode"])
    return result

def audit(out):
    std=groups()
    src=json.loads((out/"packs-xml.json").read_bytes())
    results=[]
    for c in src["cases"]:
        f=c["finding"]
        row=dict(id=c["id"],frozen=f["status"],admitted=f["status"],checks=[])
        if c["id"].startswith("S") and f["status"]!="HOLD":
            for name in f["fields"]:
                path=ROOT/"packs"/c["id"]/name
                data=path.read_bytes()
                need(sha(data)==next(iter(f["fields"][name].values()))["sha256"],"stale source")
                for account in parse(data).xpath("s:MasterFiles/s:GeneralLedgerAccounts/s:Account",namespaces=NS):
                    nodes=[account.find("s:"+k,NS) for k in ("GroupingCategory","GroupingCode")]
                    pair=tuple(n.text for n in nodes)
                    ok=pair in std
                    row["checks"].append(dict(file=name,sha256=sha(data),paths=[absolute(n) for n in nodes],values=pair,listed=ok))
                    if not ok:
                        row["admitted"]="HOLD"
        if row["admitted"]!="HOLD":
            row.update(value=f["value"],currency=f["currency"],edges=f["edges"],residuals=f["residuals"])
        results.append(row)
    (out/"admission.json").write_bytes(json.dumps(dict(distinct_official_pairs=len(std),cases=results),indent=2).encode())
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    audit(p.parse_args().out)
