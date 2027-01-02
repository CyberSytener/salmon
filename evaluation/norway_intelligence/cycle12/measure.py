"""Timed native runs with Python-level network and process creation denied."""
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
from structural import ROOT,ELEVEN,old,prior,process

def cases(split):
    if split=="holdout":
        return sorted((ROOT/"panel/packs").iterdir())
    if split=="dev":
        return sorted((ROOT/"dev/packs").iterdir())
    roots=[old.HIST/"packs"]+[p/base/v/"native/packs" for p,base in [(prior.TEN,"panel"),(ELEVEN,"panel")] for v in ("dev","holdout")]
    return [f for r in roots for f in sorted(r.iterdir()) if f.name not in ("TEST-05","TEST-12")]

def run(split,method,dest):
    proc=psutil.Process()
    result=[]
    for f in cases(split):
        wall=time.perf_counter()
        cpu=time.process_time()
        finding=process(f,method)
        result.append(dict(pack=f.relative_to(ROOT.parent).as_posix(),finding=finding,
                       wall_ms=1000*(time.perf_counter()-wall),cpu_ms=1000*(time.process_time()-cpu)))
    dest.mkdir(exist_ok=True,parents=True)
    (dest/f"{split}-{method}.json").write_bytes(json.dumps(dict(cases=result,events=events,
           peak_bytes=proc.memory_info().peak_wset),ensure_ascii=False,indent=1).encode())

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("split",choices=("history","holdout","dev"))
    parser.add_argument("method",choices=("G","global"))
    parser.add_argument("--out",type=Path,default=ROOT/"raw")
    a=parser.parse_args()
    run(a.split,a.method,a.out)
