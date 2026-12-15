"""Select BRREG records by registry key without loading the full snapshot into RAM."""
import gzip
import json
import re
import sys
from pathlib import Path


def select(history,pairs,output):
    output.mkdir(exist_ok=True,parents=True)
    keys = {a["key"] for a,b in json.loads(pairs.read_bytes())}
    entities = {}
    with gzip.open(history/"brreg.gz","rb") as stream:
        tail = b""
        while block := stream.read(4*1024**2):
            records = (tail+block).split(b'\n},\n  {')
            tail = records.pop()
            for raw in records:
                match = re.search(rb'"organisasjonsnummer"\s*:\s*"([0-9]{9})"',raw[:250])
                if match and match[1].decode() in keys:
                    row = json.loads(b"{"+raw.split(b"{",1)[-1]+b"}" if raw.startswith(b"[") else b"{"+raw+b"}")
                    entities[row["organisasjonsnummer"]] = row
        last = json.loads(b"[{"+tail)[0]
        if last["organisasjonsnummer"] in keys:
            entities[last["organisasjonsnummer"]] = last
    (output/"brreg-selected.json").write_text(json.dumps(entities,ensure_ascii=False),encoding="utf8")
    print(len(entities),"matched of",len(keys))


if __name__=="__main__":
    select(*map(Path,sys.argv[1:]))
