"""Read-only offline catalogue and flat CSV from a public BRREG snapshot."""
import csv
import json
from pathlib import Path
import sys


def build(root):
    doc=json.loads((root/"public/snapshot.json").read_bytes())
    rows=[]
    for key,u in doc["units"].items():
        number=u["overordnetEnhet"]
        p=doc["companies"].get(number)
        if not p:
            continue
        a=u["forretningsadresse"]
        n=u["naeringskode1"]
        rows.append([p["navn"],number,u["navn"],key,a.get("kommune",""),n.get("kode",""),
                     n.get("beskrivelse",""),u["antallAnsatte"],p["organisasjonsform"].get("kode","")])
    rows.sort(key=lambda r:(r[0],r[2]))
    with (root/"units.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream,delimiter=";")
        writer.writerow(["parent","parent_orgnr","unit","unit_orgnr","municipality","nace","industry","employees","legal_form"])
        for row in rows:
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in row])
    page=Path(__file__).with_name("registry_view.html").read_text(encoding="utf8")
    payload=json.dumps(rows,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    (root/"catalog.html").write_text(page.replace("__ROWS__",payload),encoding="utf8")


if __name__=="__main__":
    build(Path(sys.argv[1]))
