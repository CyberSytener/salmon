"""One guarded worker per split and method. Does not open truth or annotations."""
import argparse
import json
import sys
import time
from pathlib import Path

events=[]
def offline(event,args):
    if event.startswith(("socket.","subprocess.")) or event=="os.system":
        events.append(event)
        raise RuntimeError("offline guard")
sys.addaudithook(offline)
sys.dont_write_bytecode=True
import psutil
from research import ROOT,TEN,old,predict


def folders(split):
    if split=="legacy":
        return sorted((old.HIST/"packs").iterdir())
    panel=TEN/"panel/holdout" if split=="cycle10" else ROOT/"panel"/split
    return sorted(panel.glob("*/packs/*"))


def measure(split,method,dest):
    cases=[]
    proc=psutil.Process()
    for folder in folders(split):
        cpu=time.process_time()
        wall=time.perf_counter()
        prediction=predict(folder,method)
        cases.append(dict(workspace=folder.relative_to(ROOT.parent).as_posix(),finding=prediction,
                          cpu_ms=1000*(time.process_time()-cpu),wall_ms=1000*(time.perf_counter()-wall)))
    dest.mkdir(parents=True,exist_ok=True)
    (dest/f"{split}-{method}.json").write_bytes(json.dumps(dict(cases=cases,events=events,
        peak_bytes=proc.memory_info().peak_wset),indent=2,ensure_ascii=False).encode())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("split",choices=["legacy","cycle10","dev","holdout"])
    p.add_argument("method",choices=["B","G","R"])
    p.add_argument("--out",type=Path,default=ROOT/"raw")
    a=p.parse_args()
    measure(a.split,a.method,a.out)
