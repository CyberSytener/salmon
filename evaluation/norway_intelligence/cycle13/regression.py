"""Replay original Cycle 12 methods in separate local processes under their original guards."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parent
TWELVE=ROOT.parent/"cycle12"
def load(p):
    return json.loads(p.read_bytes())

if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        for split in ("history","holdout"):
            subprocess.run([sys.executable,"-B","measure.py",split,"global","--out",tmp],cwd=TWELVE,check=True)
            name=f"{split}-global.json"
            old=load(TWELVE/"raw"/name)
            new=load(Path(tmp)/name)
            assert [(c["pack"],c["finding"]) for c in old["cases"]]==[(c["pack"],c["finding"]) for c in new["cases"]]
            assert not new["events"]
            print(split,len(new["cases"]),"identical findings including revisions, locations and assignment graphs")
