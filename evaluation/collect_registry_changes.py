"""Freeze actual BRREG change announcements separately from the newer entity cards."""
from pathlib import Path
import sys,json,gzip,re
from norway_open_data import _http_json,BRREG_ENHETER_URL
from urllib.parse import urlencode

def collect(snapshot,root,previous):
    root.mkdir(exist_ok=True,parents=True)
    params=dict(dato="2026-12-09T12:00:00.000Z",
                size=1000,sort="id,ASC",includeChanges="true")
    events=[]
    wanted={}
    while True:
        url=BRREG_ENHETER_URL.replace("api/enheter","api/oppdateringer/enheter")+"?"+urlencode(params)
        page=_http_json(url,timeout=60)
        items=page.get("_embedded",{}).get("oppdaterteEnheter",[])
        # The audit window is identified by the final observed update ID.
        items = [x for x in items if x["oppdateringsid"]<=25558782]
        for x in items:
            if x["endringstype"]!="Endring":
                continue
            changes={e["path"]:e.get("value") for e in x.get("endringer") or []
                     if e["path"] in ("/navn","/forretningsadresse/adresse/0") and e.get("value")}
            if changes:
                wanted.setdefault(x["organisasjonsnummer"],{}).update(changes)
        events.extend({k:x[k] for k in ("dato","organisasjonsnummer","endringstype","oppdateringsid")} for x in items)
        print(len(events),len(wanted),flush=True)
        if len(items)<params["size"]:break
        params.pop("dato",None)
        params["oppdateringsid"]=items[-1]["oppdateringsid"]+1
    entities={}
    with gzip.open(snapshot,"rb") as src:
        tail=b""
        while data:=src.read(4194304):
            chunks=(tail+data).split(b'\n},\n  {')
            tail=chunks.pop()
            for raw in chunks:
                match=re.search(rb'"organisasjonsnummer"\s*:\s*"([0-9]{9})"',raw[:250])
                if not match or match[1].decode() not in wanted:continue
                row=json.loads(raw[raw.index(b"{"):]+b"}" if raw.startswith(b"[") else b"{"+raw+b"}")
                if row["organisasjonsform"]["kode"] not in ("AS","ASA"):continue
                entities[row["organisasjonsnummer"]]={k:row[k] for k in
                    ("organisasjonsnummer","navn","forretningsadresse","historiskeNavn") if k in row}
        last = json.loads(b"[{"+tail)[0]
        if last["organisasjonsnummer"] in wanted and last["organisasjonsform"]["kode"] in ("AS","ASA"):
            entities[last["organisasjonsnummer"]] = {k:last[k] for k in
                ("organisasjonsnummer","navn","forretningsadresse","historiskeNavn") if k in last}
    print("eligible",len(entities))
    selected={k:wanted[k] for k in entities}
    (root/"prior.json").write_text(json.dumps(entities,ensure_ascii=False),encoding="utf8")
    (root/"announced.json").write_text(json.dumps(selected,ensure_ascii=False),encoding="utf8")
    (root/"feed.json").write_text(json.dumps([x for x in events if x["organisasjonsnummer"] in entities]))
    (root/"counts.json").write_text(json.dumps(dict(events=len(events),eligible=len(entities))))

    from registry_sync import fetch_cards,fetch_gleif
    cards=fetch_cards(sorted(entities))
    projection={k:{n:v[n] for n in ("organisasjonsnummer","navn","historiskeNavn","forretningsadresse")
                   if n in v} for k,v in cards.items()}
    (root/"current.json").write_text(json.dumps(projection,ensure_ascii=False),encoding="utf8")
    rows=json.loads((previous/"records-1.json").read_bytes())
    mapping={r["fields"]["lei"]:r["org"] for r in rows if "lei" in r["fields"]}
    (root/"gleif.json").write_text(json.dumps(fetch_gleif(dict(list(mapping.items())[:50])),
                                              ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    collect(*map(Path,sys.argv[1:]))
