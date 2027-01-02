"""Development invariants. No holdout or oracle reads."""
import sys
from pathlib import Path
from unittest.mock import patch
from measure import ROOT,propose,attempts
import allocate

for m in "AB":
    f=propose(ROOT/"dev/TEST-DEV-01",m)
    assert f["status"]=="CLEAR" and len(f["edges"])==2
    f=propose(ROOT/"dev/TEST-DEV-02",m)
    assert f["status"]=="GAP" and f["invoice_residuals"]["X"]["value"]=="2.00"
    f=propose(ROOT/"dev/TEST-DEV-03",m)
    assert f["status"]=="HOLD" and not f["edges"] and f["invoice_residuals"] is None
assert f["stats"]["feasible_up_to_two"]==2
with patch.object(allocate,"LIMIT",1):
    exhausted=propose(ROOT/"dev/TEST-DEV-01","B")
assert exhausted["reason"]=="search limit" and not exhausted["edges"]

folder=ROOT/"dev/TEST-DEV-01"
def confined(event,args):
    if event not in ("open","os.listdir","os.scandir") or not isinstance(args[0],str):
        return
    path=Path(args[0]).resolve()
    if path.name in ("truth.tsv","freeze.json") or ((path.is_relative_to(ROOT/"packs") or path.is_relative_to(ROOT/"dev"))
                                                   and not path.is_relative_to(folder)):
        raise AssertionError("outside selected sources")
sys.addaudithook(confined)
for m in "AB":
    assert propose(folder,m)["reviewer_confirmation"] is None
    try:
        propose(ROOT,m)
    except allocate.Hold:
        pass
    else:
        raise AssertionError("accepted foreign root")
assert not attempts
import socket
try:
    socket.socket()
except RuntimeError:
    pass
else:
    raise AssertionError("socket guard inactive")
print("PASS: clear, partial, competing plans, budget exhaustion, confinement and socket guard")
