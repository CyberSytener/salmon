import hashlib, json, sys, time, os
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[2]
lab = Path(os.environ.get("NO01_RUN_DIR", root / "no01-fixed")).resolve()
lab.mkdir(exist_ok=True)
raw = lab / "raw" if "NO01_RUN_DIR" in os.environ else here / "raw"
raw.mkdir(exist_ok=True)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def digest(f):
    with f.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def read(f):
    return json.loads(f.read_bytes())


def save(f, x):
    f.write_bytes((json.dumps(x, sort_keys=True, allow_nan=False) + "\n").encode())


def ms():
    return time.perf_counter() * 1000


sys.path.insert(0, str(here.parents[1] / "outputs/redactor"))
