import sys, os, runpy, psutil
from pathlib import Path

here = Path(__file__).resolve().parent
old = here.parent / "cycle02"
sys.path.insert(0, str(old))
import paths
from paths import root, lab, repo, save, read, ms, digest

work = root / "no03-lab"
work.mkdir(exist_ok=True)
raw = here / "raw"
raw.mkdir(exist_ok=True)
paths.local = work


def inputs(split):
    group, track = split.split("-")
    for i, hs in read(here / (group + ".json"))["ids"].items():
        p = work / (i + "." + track)
        assert digest(p) == hs[track]
        yield i, read(p)


paths.inputs = inputs


def peak():
    return psutil.Process().memory_info().peak_wset


def pin(key):
    for k, (sha, n) in read(old / "versions.json")["files"].items():
        if k.startswith(key + "/"):
            assert digest(lab / k) == sha, k


def original(name, *args):
    sys.argv = [name, *args]
    runpy.run_path(str(old / (name + ".py")), run_name="__main__")
