"""Guard filesystem accesses in all three methods on a single dev workspace."""
import sys
from pathlib import Path
from bench import ROOT,run_case,events,guard
from adapter import HIST,Hold

folder=ROOT/"panel/dev/native/packs/FIRM-01"
def check(event,args):
    if event not in ("open","os.listdir","os.scandir") or not isinstance(args[0],str):
        return
    p=Path(args[0]).resolve()
    if (p.is_relative_to(ROOT/"panel") or p.is_relative_to(HIST/"packs")) and not p.is_relative_to(folder):
        raise AssertionError("cross-workspace access")
sys.addaudithook(check)
for method in "ABC":
    result=run_case(folder,method)
    assert result["scope"]["entity"]==folder.name
    try:
        run_case(ROOT,method)
    except Hold:
        pass
    else:
        raise AssertionError("accepted foreign root")
assert not events
import socket
try:
    socket.socket()
except RuntimeError:
    pass
else:
    raise AssertionError("socket guard inactive")
print("PASS: source confinement, foreign root rejection and socket guard")

