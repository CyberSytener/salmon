import sys, psutil, subprocess
from pathlib import Path

here = Path(__file__).resolve().parent
prev = here.parent / "cycle02"
sys.path.insert(0, str(prev))
from paths import save, read, digest, lab, root, repo, ms

local = root / "no04-lab"
raw = here / "raw"
for p in [local, raw]:
    p.mkdir(exist_ok=True)
rev = "8cc0815c52357cb9ff58cb08f139115a9d2e43c5"
gitsha = "2f3fc39d7cf24b7c704265813e8d733626363fc9"
folder = lab / "rizzo-pii-0.3B"


def check_pins():
    src = lab / "rizzo-pii"

    def git(*args):
        return subprocess.check_output(["git", "-C", str(src), *args]).decode().strip()

    if git("rev-parse", "HEAD") != gitsha or git("status", "--porcelain"):
        raise ValueError("source")
    meta = read(lab / "rizzo-pii-0.3B.json")
    if meta["sha"] != rev or meta["id"] != "rizzoaiacademy/rizzo-pii-0.3B":
        raise ValueError("revision")
    files = read(prev / "versions.json")["files"]
    for f in [
        "config.json",
        "special_tokens_map.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "onnx/model.onnx",
        "onnx/model.onnx_data",
    ]:
        sha, n = files[folder.name + "/" + f]
        if digest(folder / f) != sha or (folder / f).stat().st_size != n:
            raise ValueError("checksum")


def inputs(group):
    for i, m in read(here / (group + ".json"))["ids"].items():
        for ext in ["pdf", "txt", "lines"]:
            assert digest(local / (i + "." + ext)) == m[ext]
        yield i, (local / (i + ".txt")).read_text(encoding="utf8")


def peak():
    return round(psutil.Process().memory_info().peak_wset / 2**20, 1)
