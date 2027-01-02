from sources import BASE, json, Counter
import numpy as np, csv


def stats(rows, k, ref):
    counts = Counter()
    categories = {}

    def percent(x):
        return np.percentile(x, [50, 95]).round(4).tolist()

    rr = [r["methods"][k] for r in rows]
    for r, v in zip(rows, rr):
        b = r["methods"][ref]
        for key in [
            "extra",
            "lost",
            "control",
            "ink",
            "covered",
            "masks",
            "review",
            "suggestions",
            "model_calls",
        ]:
            counts[key] += v.get(key, 0)
        counts["ocr_calls"] += len(r.get("ocr", [])) + sum(
            ev.get("calls", 0) for ev in v.get("events", [])
        )
        for c, a, z, ok in zip(r["categories"], b["hits"], v["hits"], v["correct"]):
            counts["targets"] += 1
            counts["fn"] += not z
            counts["new"] += a and not z
            counts["recovered"] += z and not a
            counts["wrong"] += z and not ok
            cc = categories.setdefault(c, Counter())
            cc["n"] += 1
            cc["fn"] += not z
            cc["new"] += a and not z
            cc["recovered"] += z and not a
        counts["zero"] += all(v["hits"])
    n = counts["targets"]
    tp = n - counts["fn"]
    fp = counts["extra"]
    den = n + tp + fp
    return dict(
        counts,
        n=len(rows),
        critical_fn=counts["fn"],
        detection_precision=tp / max(1, tp + fp),
        detection_recall=tp / n,
        detection_f1=2 * tp / den,
        classification_f1=2 * (tp - counts["wrong"]) / den,
        zero_rate=counts["zero"] / len(rows),
        review_rate=counts["review"] / len(rows),
        pixel_coverage=counts["covered"] / max(1, counts["ink"]),
        utility_loss=counts["lost"] / max(1, counts["control"]),
        categories=categories,
        **{
            f: percent([z[f] for z in rr])
            for f in ("ms", "export_ms", "verify_ms", "stage_ms")
        }
    )


def bootstrap(rows, k, b):
    groups = sorted({r["family"] for r in rows})
    if len(groups) < 10:
        return None
    a = []
    for g in groups:
        subset = [r for r in rows if r["family"] == g]
        s = stats(subset, k, b)
        ref = stats(subset, b, b)
        a.append(
            [
                s["targets"],
                s["fn"] - ref["fn"],
                s["n"],
                s["extra"] - ref["extra"],
                s["zero"] - ref["zero"],
                s["lost"] - ref["lost"],
                s["control"],
            ]
        )
    x = np.array(a)[
        np.random.default_rng(42).integers(len(a), size=(5000, len(a)))
    ].sum(1)
    return {
        name: np.percentile(x[:, i] / x[:, j], [2.5, 97.5]).tolist()
        for name, i, j in [
            ("fn_rate", 1, 0),
            ("extra_per_page", 3, 2),
            ("zero_rate", 4, 2),
            ("loss_rate", 5, 6),
        ]
    }


def run():
    out = {}
    for track in ("native", "raster", "geometry", "gpu_holdout"):
        path = BASE / (track + ".json")
        if not path.exists():
            continue
        data = json.loads(path.read_bytes())
        rows = data.pop("rows")
        keys = list(rows[0]["methods"])
        ref = keys[0]
        data["cpu_equivalent_pct"] = 100 * data["cpu_seconds"] / data["seconds"]
        out[track] = dict(resources=data, scores={})
        for k in keys:
            s = stats(rows, k, ref)
            s["CI95_paired_vs_first"] = bootstrap(rows, k, ref)
            for group in ("family", "source"):
                s[group] = {
                    g: stats([r for r in rows if r[group] == g], k, ref)
                    for g in sorted({r[group] for r in rows})
                }
            s["worst_family_recall"] = min(
                z["detection_recall"] for z in s["family"].values()
            )
            out[track]["scores"][k] = s
            print(
                track,
                k,
                *[
                    s[x]
                    for x in [
                        "fn",
                        "extra",
                        "new",
                        "recovered",
                        "lost",
                        "review",
                        "zero",
                        "ms",
                    ]
                ],
                round(s["detection_f1"], 4)
            )
    with (BASE / "comparison.csv").open("w", newline="") as f:
        columns = "track method n targets fn extra wrong new recovered detection_precision detection_recall detection_f1 classification_f1 zero zero_rate review_rate pixel_coverage utility_loss worst_family_recall masks review ocr_calls model_calls p50_ms p95_ms ram vram".split()
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for track, d in out.items():
            for k, z in d["scores"].items():
                w.writerow(
                    dict(
                        z,
                        track=track,
                        method=k,
                        p50_ms=z["ms"][0],
                        p95_ms=z["ms"][1],
                        ram=d["resources"]["ram"],
                        vram=d["resources"].get("vram"),
                    )
                )
    (BASE / "summary.json").write_text(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    run()
