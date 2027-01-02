"""Exercise source confinement, hostile mappings, and the offline guard on dev cases."""
import sys
from pathlib import Path
from measure import ROOT,events,predict
from research import original_words,old,pdf

folder=ROOT/"panel/dev/raster/packs/DEMO-81"
def guard(event,args):
    if event not in ("open","os.listdir","os.scandir") or not isinstance(args[0],str):
        return
    path=Path(args[0]).resolve()
    if ("packs" in path.parts and not path.is_relative_to(folder)) or path.name in ("truth.csv","annotations.json","freeze.json"):
        raise AssertionError("source boundary")
sys.addaudithook(guard)
for m in "BGR":
    f=predict(folder,m)
    assert f["reviewer_confirmation"] is None
    try:
        predict(ROOT,m)
    except old.Hold:
        pass
    else:
        raise AssertionError("foreign workspace")
with pdf.open(folder/"source.pdf") as d:
    try:
        original_words(folder,{"renditions":{"source.pdf":"../DEMO-82/source.origin"}},folder/"source.pdf",d[0],{})
    except old.Hold:
        pass
    else:
        raise AssertionError("foreign companion")
assert events==[]
import socket
try:
    socket.socket()
except RuntimeError:
    pass
else:
    raise AssertionError("socket guard inactive")
print("PASS: selected workspace only, foreign root and companion rejected, zero truth reads, socket blocked")
