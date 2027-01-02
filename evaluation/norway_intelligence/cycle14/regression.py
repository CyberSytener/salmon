"""Run the original measured workers without modifying either earlier research tree."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
HERE=Path(__file__).resolve().parent
if __name__=="__main__":
    prev=HERE.parent/"cycle13"
    subprocess.run([sys.executable,"-B","regression.py"],cwd=prev,check=True)
    with TemporaryDirectory() as tmp:
        for method in "AB":
            subprocess.run([sys.executable,"-B","measure.py","packs",method,"--out",tmp],cwd=prev,check=True)
            name=f"packs-{method}.json"
            def findings(p):
                r=json.loads(p.read_bytes())
                assert not r["blocked_events"]
                return [(c["entity"],c["finding"]) for c in r["cases"]]
            assert findings(prev/"raw"/name)==findings(Path(tmp)/name)
            print("Cycle 13",method,"24 historical predictions identical")
