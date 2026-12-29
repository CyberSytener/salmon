"""Check which text records qualify for registry routing without geometry."""

from archive_router import route
import json
from pathlib import Path
from collections import Counter


def check():
    corpus = json.loads(Path("parsed.json").read_bytes())
    registry = json.loads(Path("registry26/dataset.json").read_bytes())
    for group in ["general", "roles", "registry", "bare", "blind", "blind_bare"]:
        docs = (corpus if group in ("general", "roles") else registry)[group]
        modes = Counter(
            route([(s, (0, 0, 0, 0)) for i, s, v, c in d["fields"]], ({}, []), 0, 0)[0]
            for d in docs
        )
        print(group, dict(modes))
        expected = 0
        if group in ("registry", "blind"):
            expected = sum(any(k == "address" for _, _, k in d["gold"]) for d in docs)
        assert (
            docs
            and modes["registry"] == expected
            and modes["default"] == len(docs) - expected
        )


if __name__ == "__main__":
    check()
