"""Offline evidence explorer and spreadsheet-safe exports."""
import csv,json,sys
from pathlib import Path



def export(path,header,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f,delimiter=";")
        writer.writerow(header)
        for row in rows:
            writer.writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")) else x for x in row])


def build(base,root,*,compare=False):
    records=json.loads((root/"evidence.json").read_bytes())
    units=json.loads((base/"public/snapshot.json").read_bytes())["units"]
    records.sort(key=lambda r:r["date"],reverse=True)
    export(root/"notices.csv",["TED","date","title","buyer_id","buyer_TED","buyer_BRREG",
           "winner_id","winner_TED","winner_BRREG","url"],
           ([r["id"],r["date"],r["title"],*r.get("buyer",[""]*3),*r.get("winner",[""]*3),
            "https://ted.europa.eu/en/notice/-/detail/"+r["id"]] for r in records))
    if not compare:
        decisions=[]
        for scope,folder in [("all",root),("companies",root/"companies")]:
            for t in json.loads((folder/"predictions.json").read_bytes()):
                def answer(k):
                    return t["options"][t[k]-1][2] if t[k] else ""
                decisions.append([scope,t["notice"],t["role"],t["group"],t["name"],t["key"],
                                  answer("gold"),answer("fuzzy"),answer("llm"),answer("agreement")])
        export(root/"decisions.csv",["scope","TED","role","group","name","source_id","in_top_5","fuzzy","llm","agreement"],decisions)
    for r in records:
        for role in ("buyer","winner"):
            if role in r:
                r[role].append("underenheter" if r[role][0] in units else "enheter")
    style=Path(__file__).with_name("registry_view.html").read_text(encoding="utf8").split("<style>")[1].split("</style>")[0]
    template=Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    if compare:
        template=template.replace('TED × BRREG','TED × BRREG × GLEIF').replace('<a class="download" href="decisions.csv"', '<a class="download" href="lei.csv" download>LEI CSV ↓</a><a class="download" href="decisions.csv"')
    (root/"links.html").write_text(template.replace("__STYLE__",style).replace("__DATA__",
        json.dumps(records,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")),encoding="utf8")


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
