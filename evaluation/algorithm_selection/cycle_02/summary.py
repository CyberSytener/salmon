from error_overlap import *
import numpy as np


def frontier(scores):
    def dominates(a, b):
        return all(x <= y for x, y in zip(a, b)) and a != b

    return {
        k: dict(
            fn=v[0],
            fp=v[1],
            p50=v[2],
            shared_peak_ram=v[3],
            pareto=not any(dominates(u, v) for u in scores.values()),
        )
        for k, v in scores.items()
    }


def summarize():
    replay = read(HERE / "replay.json")["scores"]
    live = read(HERE / "live.json")
    gpu = read(HERE / "gpu.json")
    output = {}
    output["text_replay"] = frontier(
        {
            k: [r["fn"], r["fp"], r["p50_p95"][0][0], r["peak_ram_shared"]]
            for k, r in replay.items()
        }
    )
    output["gpu_24"] = frontier(
        {
            k: [*r["fn_fp"][0], r["p50_p95"][0][0], gpu["peak_ram"]]
            for k, r in gpu["warm"].items()
        }
    )
    output["gpu_raster_1"] = frontier(
        {
            k: [
                4 - sum(live[k][1]["hits"]),
                live[k][1]["extra"],
                float(np.median([v["total_ms"] for v in live[k][1:]])),
                live["peak_ram"],
            ]
            for k in ("C0", "C4")
        }
    )
    output["live_warm"] = {
        k: {
            metric: np.percentile([v[metric] for v in live[k][1:]], [50, 95]).tolist()
            for metric in live[k][0]
            if metric.endswith("_ms")
        }
        for k in ("C0", "C4")
    }
    output["live_delta_fraction"] = [
        b["total_ms"] / a["total_ms"] - 1
        for a, b in zip(live["C0"][1:], live["C4"][1:], strict=True)
    ]
    rows = read(HERE / "raster_controller.json")
    assert len(rows) == 8
    output["raster"] = {}
    for k in rows[0]["runs"]:
        rr = [r["runs"][k] for r in rows]
        output["raster"][k] = dict(
            fn=sum(v["hits"].count(False) for v in rr),
            extra=sum(v["extra"] for v in rr),
            lost=sum(v["lost"] for v in rr),
            review=sum(v["review"] for v in rr),
            worst_family_fn=max(
                sum(v["hits"].count(False) for v in rr[j : j + 2])
                for j in range(0, len(rr), 2)
            ),
        )
    save("summary.json", output)
    with (HERE / "comparison.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "mode fn fp new recovered detection_f1 classification_f1 zero_documents review_rate p50_ms p95_ms shared_ram_MiB vram_MiB".split()
        )
        for k, r in replay.items():
            w.writerow(
                [
                    k,
                    *[
                        r[name]
                        for name in "fn fp new_miss_count recovered_miss_count detection_f1 classification_f1 zero_documents review_rate".split()
                    ],
                    *[t[0] for t in r["p50_p95"]],
                    r["peak_ram_shared"],
                    None,
                ]
            )


if __name__ == "__main__":
    summarize()
