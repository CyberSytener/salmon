"""Replay unchanged historic programs; compare deterministic outputs, excluding timings."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/"cycle14"
def run(script,*args):
    subprocess.run([sys.executable,"-B",str(script),*map(str,args)],check=True)
def load(path):
    return json.loads(path.read_bytes())

if __name__=="__main__":
    run(OLD/"checks.py")
    run(OLD/"regression.py")
    run(ROOT.parent/"cycle11"/"alpha_check.py",Path(sys.argv[1]).resolve())
    with TemporaryDirectory(dir=ROOT/".cache") as tmp:
        dest=Path(tmp)
        for split in ("dev","packs"):
            for arm in ("csv","xml"):
                run(OLD/"measure.py",split,arm,"--out",dest)
                name=f"{split}-{arm}.json"
                actual=load(dest/name)
                expected=load(OLD/"raw"/name)
                assert not actual["events"]
                assert [(c["id"],c["finding"]) for c in actual["cases"]]==[(c["id"],c["finding"]) for c in expected["cases"]]
        run(OLD/"admission.py","--out",dest)
        assert load(dest/"admission.json")==load(OLD/"raw/admission.json")
    print("All four Cycle 14 prediction files and final admission results reproduced.")
