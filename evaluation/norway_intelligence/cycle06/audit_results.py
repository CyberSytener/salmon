"""Check published aggregates without local documents, scores or dependencies."""

import json
from collections import Counter
from pathlib import Path

raw = Path(__file__).resolve().parent / "raw"


def load(name):
    return json.loads((raw / (name + ".json")).read_bytes())


rows = load("paired")
assert len(rows) == 24
for arm, retained, pending in [
    ("c05", 1, 22),
    ("valid", 19, 7),
    ("missing", 0, 23),
    ("invalid", 0, 23),
]:
    data = [r for r in rows if r["arm"] == arm]
    assert sorted(r["doc"] for r in data) == list("ABCDEF")
    for r in data:
        m = Counter(r["metrics"])
        assert m["private"] == m["confirmFull"] == m["previewFull"] + m["reviewCovered"]
        assert m["fixed"] == m["fullLocks"]
        assert not m["failures"] and not m["privateExempt"]
        if arm != "c05":
            assert m["retained"] == m["authorizedOpen"] == m["keep"]
        assert bool(r["reject"]) == (arm in ("missing", "invalid"))
    totals = {
        k: sum(r["metrics"].get(k, 0) for r in data)
        for k in ("private", "public", "fixed", "retained", "pending", "conflicts")
    }
    assert tuple(totals.values()) == (
        17,
        25,
        4,
        retained,
        pending,
        4 if arm == "valid" else 0,
    )
    print(arm, totals)
h = load("history")
assert h["mandatory"] == h["mandatoryBothFull"] == 45 and h["bonusConfirmed"] == 9
assert load("threats") == dict(
    invalidRejected=132, retargetRejected=19, blockedFaults=48
)
