"""Offline prediction harness. No truth/annotation reads in measured adapters."""
import argparse
import json
import sys
import time
from pathlib import Path

events=[]
def guard(event,args):
    if event.startswith(("socket.","subprocess.")) or event=="os.system":
        events.append(event)
        raise RuntimeError("offline")
sys.addaudithook(guard)
sys.dont_write_bytecode=True
import psutil
from adapter import ROOT,HIST,run_case,revision,read_words,KEYS,pdf


def dump(p,obj):
    p.write_bytes(json.dumps(obj,ensure_ascii=False,indent=2).encode("utf8"))


def history(dest):
    records={}
    for entity in ("TEST-05","TEST-12"):
        folder=HIST/"packs"/entity
        scope=json.loads((folder/"scope.json").read_bytes())
        path=next(folder.glob("*.pdf"))
        with pdf.open(path) as d:
            page=d[0]
            words,_=read_words(page)
            import os
            layer=page.get_textpage_ocr(full=True,dpi=180,language="nor",tessdata=os.environ["C09_TESSDATA"])
            original=dict(line.split(": ",1) for line in page.get_text(textpage=layer).splitlines() if ": " in line)
        records[entity]=dict(file=path.name,sha256=revision(path),page=1,words=[dict(raw=w[4],box=w[:4]) for w in words],
            original_fields=original,keys={k:original.get(k)==scope[k] for k in KEYS},
            original=run_case(folder,"A"),candidate=run_case(folder,"B"))
    dump(dest/"historical.json",records)


def measure(split,method,dest):
    folders=sorted((HIST/"packs").iterdir()) if split=="history" else sorted((ROOT/"panel"/split).glob("*/packs/*"))
    cases=[]
    proc=psutil.Process()
    for folder in folders:
        wall=time.perf_counter()
        cpu=time.process_time()
        out=run_case(folder,method)
        cases.append(dict(workspace=folder.relative_to(ROOT.parent).as_posix(),finding=out,
                          cpu_ms=(time.process_time()-cpu)*1000,wall_ms=(time.perf_counter()-wall)*1000))
    dump(dest/f"{split}-{method}.json",dict(cases=cases,peak_bytes=proc.memory_info().peak_wset,blocked_events=events))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("split",choices=["history","dev","holdout","diagnose"])
    ap.add_argument("method",choices=["A","B","C"])
    ap.add_argument("--out",type=Path,default=ROOT/"raw")
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    if args.split=="diagnose":
        history(args.out)
    else:
        measure(args.split,args.method,args.out)

