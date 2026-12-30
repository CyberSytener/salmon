from pathlib import Path
import sys, json, hashlib, psutil

here = Path(__file__).resolve().parent
prev = here.parent / "cycle05"
sys.path.insert(0, str(prev))
from boundary import (
    root,
    read,
    save,
    digest,
    normalize,
    ms,
    peak,
    check_pins,
    lab,
    folder,
)

work6 = root / "no06-lab"
raw = here / "raw"
for path in [work6, raw]:
    path.mkdir(exist_ok=True)


def fingerprint(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def inputs():
    for doc, record in read(here / "sources.json").items():
        path = work6 / (doc + ".pdf")
        lines = dict(read(work6 / (doc + ".lines")))
        if record != dict(pdf=digest(path), layout=fingerprint(list(lines.items()))):
            raise ValueError("revision mismatch")
        yield doc, path, lines
