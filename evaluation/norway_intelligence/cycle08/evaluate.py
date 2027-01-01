"""Measure one arm per process. No release, no model and no upstream request."""

import tempfile, time, psutil
from regression import save
from policy08 import *


def labels(i, text):
    # Separate scorer. Only numeric ink, excluding currency markers, counts and row IDs.
    out = []
    for j, line in enumerate(text.split("\n")):
        if i in (27, 28, 29, 31) or (i == 30 and j == 0):
            continue
        region = line
        if 10 <= i <= 13:
            if j == 0:
                continue
            region = line.split("|")[2 if i == 12 else 1]
        # The OCR currency token contains a zero outside the numeric amount.
        region = region.split("N0K ")[-1]
        indexes = [pos for pos, c in enumerate(region) if c.isdecimal()]
        if not indexes:
            continue
        offset = sum(len(s) + 1 for s in text.split("\n")[:j]) + line.index(region)
        k = (
            "public"
            if (16 <= i <= 21 and j == 0)
            else (
                "derived"
                if 22 <= i <= 26 and j == len(text.split("\n")) - 1
                else "private"
            )
        )
        out.append((offset + indexes[0], offset + indexes[-1] + 1, k))
    return out


def score(i, text, locks, r):
    assert not r["release"] and locks == r["locks"]
    gold = labels(i, text)
    candidates = [(x.start, x.end) for x in r["facts"]]
    held = bool(r["pending"])
    kept = {(x.start, x.end) for x in r["kept"]}
    assert kept <= {(a, b) for a, b, k in gold if k == "public"}
    assert all(x.review and x.target in r["pending"] for x in r["derived"])
    m = dict(
        locks=len(locks),
        preserved=len(r["locks"]),
        pending=len(r["pending"]),
        groups=len({x.line for x in r["pending"]}),
        held=int(held),
        keeps=len(kept),
        retained=0,
        reviewDerived=len(r["derived"]),
        badTrace=sum(x.status != "consistent" for x in r["derived"]),
        extra=sum(
            not any(x.start < b and a < x.end for a, b, k in gold) for x in r["pending"]
        ),
        falseExempt=0,
        failures=0,
    )
    for k in ["private", "public", "derived"]:
        spans = [(a, b) for a, b, y in gold if y == k]
        m[k] = len(spans)
        m[k + "Exact"] = sum(t in candidates + list(locks) for t in spans)
        m[k + "Full"] = sum(
            any(x <= a and b <= y for x, y in candidates + list(locks))
            for a, b in spans
        )
        m[k + "Masked"] = sum(
            any(x <= a and b <= y for x, y in locks) for a, b in spans
        )
        m[k + "Partial"] = (
            sum(
                any(x < b and a < y for x, y in candidates + list(locks))
                for a, b in spans
            )
            - m[k + "Full"]
        )
        if k == "public":
            m["retained"] = sum(
                not held and not any(x < b and a < y for x, y in locks)
                for a, b in spans
            )
    if i == 30:
        assert any(text[a:b] == "fixture@example.invalid" for a, b in locks)
    return m


def run(arm):
    check()
    registry = ledger()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        h = hub.KnowledgeHub(Path(tmp) / "trial.db")
        try:
            g = h.gateway
            for i, text in enumerate(cases()):
                workspace = f"panel-{i}"
                g.create_or_update_workspace(
                    workspace,
                    "Trial",
                    policy_mode="STRICT_NDA",
                    mask_amounts=True,
                    require_approval=True,
                    allowed_providers=["local"],
                )
                ws = g.get_workspace(workspace)

                def step():
                    locks = baseline(g, ws, text)
                    return locks, plan(i, text, arm, locks, registry)

                locks, r = step()
                assert step() == (locks, r)
                start = time.perf_counter_ns()
                cpu = time.process_time_ns()
                for _ in range(1600):
                    step()
                elapsed = (time.perf_counter_ns() - start) / 1.6e9
                process = (time.process_time_ns() - cpu) / 1.6e9
                stats = score(i, text, locks, r)
                rows.append(
                    dict(
                        case=i,
                        ms=round(elapsed, 5),
                        processMs=round(process, 5),
                        peakMiB=round(
                            psutil.Process().memory_info().peak_wset / 2**20, 2
                        ),
                        **stats,
                    )
                )
        finally:
            h.close()
    save(arm, rows)


if __name__ == "__main__":
    arm = sys.argv[1]
    assert arm in list("ABCD")
    run(arm)
