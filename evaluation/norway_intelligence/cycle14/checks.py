"""Dev-only isolation, admission and regression checks."""
import json
import sys
from pathlib import Path
from measure import events
from evidence_adapter import ROOT,predict
from validation import parse,Hold,E

if __name__=="__main__":
    shapes=json.loads((ROOT/"shapes.json").read_bytes())
    folder=ROOT/"dev/C01"
    def limited(event,args):
        if event in ("open","os.listdir","os.scandir") and args and isinstance(args[0],str):
            path=Path(args[0]).resolve()
            if path.name in ("truth.tsv","freeze.json") or ((path.is_relative_to(ROOT/"dev") or path.is_relative_to(ROOT/"packs"))
                                                          and not path.is_relative_to(folder)):
                raise AssertionError("foreign source or oracle")
    sys.addaudithook(limited)
    for arm in ("csv","xml"):
        assert predict(folder,arm,shapes)["status"]=="MATCH"
    try:
        predict(ROOT, "xml",shapes)
    except Hold:
        pass
    else:
        raise AssertionError("workspace root accepted")
    for data in [b"<x",b'<!DOCTYPE x [<!ENTITY marker SYSTEM "urn:fictional:unused">]><x/>']:
        try:
            parse(data)
        except (E.XMLSyntaxError,Hold):
            pass
        else:
            raise AssertionError("unsafe document accepted")
    assert not events
    import socket
    try:
        socket.socket()
    except RuntimeError:
        pass
    else:
        raise AssertionError("socket allowed")
    print("PASS selected-source confinement, missing/malformed and DTD controls, socket guard")
