import os, sys, json, hashlib, time
from pathlib import Path

base = Path(__file__).resolve().parent
repo = base.parents[2]
root = repo.parent
lab = root / "no02-lab"
local = lab / "run"
raw = base / "raw"
for d in [local, raw]:
    d.mkdir(exist_ok=True)
sys.path[:0] = [
    str(repo / "outputs/redactor"),
    str(base.parent),
    str(lab / "PrivAiTe"),
    str(lab / "pasteguard/detector"),
]
os.environ.update(
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
    PADDLE_PDX_DISABLE_DEV_MODEL_WL="True",
)


def read(p):
    return json.loads(p.read_bytes())


def save(p, x):
    p.write_bytes(
        json.dumps(x, ensure_ascii=True, allow_nan=False, sort_keys=True).encode()
    )


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ms():
    return time.perf_counter() * 1000


def inputs(split):
    lock = (
        read(base / "free.json") if split == "free" else read(base / "lock.json")[split]
    )
    for i in lock["ids"]:
        f = local / (i + ".input")
        assert digest(f) == lock["ids"][i][0]
        yield i, read(f)
