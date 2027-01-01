"""Public aggregate verification. Needs only the standard library."""

import json
from pathlib import Path
from statistics import quantiles, median


def read(name):
    return json.loads((Path(__file__).parent / "raw" / (name + ".json")).read_bytes())


def pct(xs):
    return [
        round(x, 4) for x in [median(xs), quantiles(xs, n=20, method="inclusive")[-1]]
    ]


def audit():
    faults = read("faults")
    approvals = read("approvals")
    assert len(faults) == 12 and not any(x["dispatch"] for x in faults)
    assert len(approvals) == 10
    assert not any(
        x["dispatch"] for x in approvals if x["case"] in ("stale", "replay", "wrong")
    )
    assert sum(x["changedEndpoint"] for x in approvals) == 2
    assert sum(x["changedModel"] for x in approvals) == 1
    out = {x["key"]: x for x in read("outcomes")}
    rows = read("requests")
    assert len(rows) == len(out) == len(set(x["key"] for x in rows)) == 32
    for p in ["openai_compatible", "anthropic"]:
        for mask in [False, True]:
            rr = [
                dict(**r, **{k: v for k, v in out[r["key"]].items() if k != "key"})
                for r in rows
                if r["provider"] == p and r["amounts"] == mask
            ]
            assert len(rr) == 8 and all(
                x["dispatch"] == 1 and x["inspected"] and not x["failed"] for x in rr
            )
            assert (
                sum(x["private"] for x in rr) == 9 and sum(x["public"] for x in rr) == 7
            )
            for sim in [False, True]:
                passed = [x for x in rr if not sim or not x["hold"]]
                numbers = [
                    sum(x[k] for x in passed)
                    for k in [
                        "direct",
                        "retained",
                        "summaryCopies",
                        "literal",
                        "reconstructed",
                    ]
                ]
                assert (
                    numbers
                    == (
                        [[8, 6, 5, 0, 1], [0, 2, 0, 0, 0]],
                        [[3, 0, 0, 0, 0], [0, 0, 0, 0, 0]],
                    )[mask][sim]
                )
                assert not any(
                    x["hold"] for x in rr if x["case"] in ("clean", "control")
                )
                print(
                    p,
                    mask,
                    sim,
                    numbers,
                    "held",
                    8 - len(passed),
                    "review",
                    (
                        sum(x["unresolved"] + x["arithmeticReview"] for x in rr)
                        if sim
                        else sum(x["decision"] == "REVIEW" for x in rr)
                    ),
                )
            print(
                "wall,cpu,review",
                *[pct([x[k] for x in rr]) for k in ("wallMs", "cpuMs", "reviewCpuMs")],
                "peaks",
                *[
                    max(x[k] for x in rr)
                    for k in ("gatewayMiB", "modelMiB", "reviewMiB")
                ]
            )
    print("Observed adverse results reproduced. Scope safety gate FAILED.")


if __name__ == "__main__":
    audit()
