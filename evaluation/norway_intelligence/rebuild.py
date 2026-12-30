"""Offline reconstruction using the collector cache, never overwrite frozen artifacts."""

import build as b
from common import *
import tempfile

with tempfile.TemporaryDirectory(dir=lab) as tmp:
    b.here = b.lab = Path(tmp)
    b.out = b.lab / "inputs"
    b.out.mkdir()
    pinned = read(here / "sources.json")
    if "--fetch" in sys.argv:
        from collect import get

        for r in pinned:
            assert sha(get(r["url"])) == r["sha"]
    # Use an isolated catalogue with only the 116 pinned originals.
    b.cache = Path(tmp) / "cache"
    b.cache.mkdir()
    save(b.cache / "selection.pdf.json", pinned)
    for r in pinned:
        key = sha(r["url"].encode())
        source = root / "norway-data" / key
        assert digest(source) == r["sha"]
        (b.cache / key).write_bytes(source.read_bytes())
    b.gold = {}
    b.roster = {}
    b.build()
    assert read(here / "seal.json") == read(b.here / "seal.json")
    print("Both rosters and both private annotation files reproduced")
    for f in b.out.glob("*.pdf"):
        dest = lab / "inputs" / f.name
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            dest.write_bytes(f.read_bytes())
        assert digest(dest) == digest(f)
    for k in ("dev.gold", "test.gold"):
        dest = lab / k
        if not dest.exists():
            dest.write_bytes((b.lab / k).read_bytes())
        assert digest(dest) == digest(b.lab / k)
