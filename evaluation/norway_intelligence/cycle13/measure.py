"""Timed, offline benchmark. Predictions never read the truth file."""
import argparse
import json
import sys
import time
from pathlib import Path

attempts=[]
def guard(event,args):
    if event.startswith(("socket.","subprocess.")) or event=="os.system":
        attempts.append(event)
        raise RuntimeError("offline guard")
sys.addaudithook(guard)
sys.dont_write_bytecode=True

import psutil
from allocate import ROOT,propose

def run(split,method,out):
    cases=[]
    proc=psutil.Process()
    for folder in sorted((ROOT/split).iterdir()):
        wall=time.perf_counter()
        cpu=time.process_time()
        finding=propose(folder,method)
        cases.append(dict(entity=folder.name,finding=finding,cpu_ms=(time.process_time()-cpu)*1000,
                          wall_ms=(time.perf_counter()-wall)*1000))
    out.mkdir(parents=True,exist_ok=True)
    (out/f"{split}-{method}.json").write_bytes(json.dumps(dict(cases=cases,peak_bytes=proc.memory_info().peak_wset,
                                                     blocked_events=attempts),indent=1).encode())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("split",choices=["dev","packs"])
    p.add_argument("method",choices=["A","B"])
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    a=p.parse_args()
    run(a.split,a.method,a.out)
