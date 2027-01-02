"""Pre-score invariant checks on the development workspace only."""
import sys
from pathlib import Path
from measure import events
from structural import ROOT,process,assignments,old

folder=ROOT/"dev/packs/DEMO-82"
def deny(event,args):
    if event in ("open","os.listdir","os.scandir") and isinstance(args[0],str):
        p=Path(args[0]).resolve()
        if ("packs" in p.parts and not p.is_relative_to(folder)) or p.name in ("truth.csv","annotations.json"):
            raise AssertionError("cross-workspace or scoring data read")
sys.addaudithook(deny)
assert assignments([[0,1],[1]],2)==[{1:1,0:0}]
assert len(assignments([[0,1],[0,1]],2))==2
assert assignments([[0],[0]],2)==[]
for m in ("G","global"):
    f=process(folder,m)
    assert f["delta"]=="0.00" and f["reviewer_confirmation"] is None
    try:
        process(ROOT,m)
    except old.Hold:
        pass
    else:
        raise AssertionError("foreign workspace accepted")
assert not events
import socket
try:
    socket.socket()
except RuntimeError:
    pass
else:
    raise AssertionError("socket guard inactive")
print("PASS: unique, competing and incomplete assignments; workspace, truth isolation and socket guard")
