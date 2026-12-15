"""Combine new and previous source snapshots, preserving each raw page and verified key."""
from pathlib import Path
import json,shutil,sys
from build_public_links import build,save


def expand(base,previous,out):
    raw=out/"expanded/raw"
    raw.mkdir(parents=True,exist_ok=True)
    extra={}
    for source in (previous/"raw",out/"ted",out/"gleif"):
        extra.update(json.loads((source/"extra.json").read_bytes()))
    for source,tag in [(previous/"raw","initial"),(out/"ted","2024")]:
        for page in source.glob("ted-*.json"):
            shutil.copy2(page,raw/f"ted-{tag}-{page.name}")
    shutil.copy2(out/"ted/municipalities.json",raw/"municipalities.json")
    shutil.copy2(out/"gleif/records.json",raw/"lei.json")
    save(raw/"extra.json",extra)
    build(base,raw.parent)


if __name__=="__main__":
    expand(*map(Path,sys.argv[1:]))
