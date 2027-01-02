"""Guard network/subprocess access during local prediction, including validator startup."""
import argparse
import sys
import time
from pathlib import Path
events=[]
def offline(event,args):
    if event.startswith(("socket.","subprocess.")) or event=="os.system":
        events.append(event)
        raise RuntimeError("offline boundary")
sys.addaudithook(offline)
sys.dont_write_bytecode=True
import json
import psutil
from evidence_adapter import ROOT,CACHE,predict,sha

def run(split,arm,dest):
    locks=json.loads((ROOT/"runtime-lock.json").read_bytes())
    if arm=="xml" and not all(sha((CACHE/name).read_bytes())==digest for name,digest in locks.items()):
        raise ValueError("validator cache hash mismatch")
    shapes=json.loads((ROOT/"shapes.json").read_bytes())
    proc=psutil.Process()
    cases=[]
    for folder in sorted((ROOT/split).iterdir()):
        cpu=time.process_time()
        wall=time.perf_counter()
        f=predict(folder,arm,shapes)
        cases.append(dict(id=folder.name,finding=f,cpu_ms=(time.process_time()-cpu)*1000,
                          wall_ms=(time.perf_counter()-wall)*1000,peak_process_bytes=proc.memory_info().peak_wset))
    dest.mkdir(exist_ok=True,parents=True)
    (dest/f"{split}-{arm}.json").write_bytes(json.dumps(dict(events=events,cases=cases,peak_bytes=proc.memory_info().peak_wset),indent=1).encode())
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("split",choices=("dev","packs"))
    p.add_argument("arm",choices=("csv","xml"))
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    a=p.parse_args()
    run(a.split,a.arm,a.out)
