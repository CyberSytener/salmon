from controller import *
import numpy as np, psutil


def one(d, e, k):
    t = clock()
    mandatory = {(i, v): kind for i, v, kind in d["rules"]}
    fields = d["fields"]
    u = clock()
    x = document([page([s for i, s, v, c in fields])])
    v = clock()
    state = Controller()
    if not any(x[g] for g in ("en", "cyr", "no")) or x["noise"]:
        state.review = True
    keep, arb = select(fields, e, k, state)
    z = mandatory.copy()
    for n, kind in keep:
        i, s, value, c = fields[n]
        z.setdefault((i, value), kind)
    if not z:
        state.review = True
    elapsed = clock() - t
    assert mandatory.items() <= z.items()
    return (
        z,
        state.review,
        [
            elapsed * 1000,
            (v - u) * 1000,
            state.routing * 1000,
            arb * 1000,
            (state.routing + v - u) / elapsed,
            len(state.cache),
        ],
    )


def run():
    t = clock()
    e = Replay(ROOT)
    data = read(ROOT / "parsed.json")["general"]
    init = (clock() - t) * 1000
    keys = ["C" + str(j) for j in range(6)]
    cold = {k: one(data[0], e, k)[2] for k in keys}
    rows, _ = corpus()
    timings = {k: [] for k in keys}
    for rep in range(3):
        for i, r in enumerate(rows):
            for n in range(6):
                k = keys[(n + i + rep) % 6]
                z, review, times = one(r["d"], e, k)
                if rep:
                    assert r["p"][k] == z
                r["p"][k] = z
                r["review"][k] = review
                timings[k].append(times)
            assert r["p"]["C0"] == r["p"]["B"] and r["p"]["C1"] == r["p"]["C"]
    ram = psutil.Process().memory_info().peak_wset / 2**20
    scores = {}
    for k in keys:
        group = {
            g: metrics([r for r in rows if r["g"] == g], k) for g in ("no", "en", "cyr")
        }
        scores[k] = dict(
            metrics(rows, k),
            groups=group,
            worst_zero=min(v["document_zero_miss_rate"] for v in group.values()),
            peak_ram_shared=ram,
            first=cold[k],
            p50_p95=np.percentile(timings[k], [50, 95], axis=0).tolist(),
        )
    overlap(rows, keys, "controller_overlap.csv")
    save(
        "replay.json",
        dict(
            load_ms=init,
            columns=[
                "total_ms",
                "features_ms",
                "routing_ms",
                "arbitration_ms",
                "routing_plus_feature_share",
                "requests",
            ],
            scores=scores,
        ),
    )
    for k, v in scores.items():
        print(k, v["fn"], v["fp"], v["review_rate"], v["p50_p95"][0])


if __name__ == "__main__":
    run()
