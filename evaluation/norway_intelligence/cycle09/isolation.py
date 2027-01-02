"""Run with -B. Fail on any attempt to read a sibling client's source."""
import sys
from pathlib import Path

import run
from pilot import ROOT, inspect_pack

packs = ROOT / "packs"
selected = packs / "TEST-08"
accesses = set()


def check(event, args):
    if event not in ("open", "os.listdir", "os.scandir") or not isinstance(args[0], (str, bytes)):
        return
    path = Path(args[0]).absolute()
    if path.is_relative_to(packs):
        if not path.is_relative_to(selected):
            raise AssertionError("sibling access")
        accesses.add(str(path.relative_to(selected)))


sys.addaudithook(check)
result = inspect_pack(selected)
assert result["status"] == "MISSING_EVIDENCE"
assert "plan.pdf" not in accesses
try:
    inspect_pack(ROOT)
except ValueError:
    pass
else:
    raise AssertionError("foreign root accepted")
import socket
try:
    socket.socket()
except RuntimeError:
    pass
else:
    raise AssertionError("socket guard inactive")
print("PASS: isolated missing schedule, foreign root rejected, socket creation blocked")

