from portfolio import Replay, ROUTES, Path, json, read, sys
from features import page, document
from oracle import measure, best, total
from sequential_router import route
from learned_router import fit
from ablation import paired, quantile, no_language
from time import perf_counter_ns
import csv, psutil, hashlib


def summarize(rows):
    s = total(rows)
    tp = s["targets"] - s["miss"] - s["wrong"]
    pred = s["targets"] - s["miss"] + s["extra"]
    return dict(
        s,
        n=len(rows),
        precision=tp / max(1, pred),
        recall=tp / max(1, s["targets"]),
        f1=2 * tp / max(1, pred + s["targets"]),
        zero=1 - s["bad"] / len(rows),
    )


def template(d):
    return tuple(
        (i, s.partition(":")[0].casefold() if ":" in s else "")
        for i, s, v, c in d["fields"]
    )


def evaluate(root):
    data = read(root / "parsed.json")["general"]
    if len({tuple(f[1] for f in d["fields"]) for d in data}) != len(data):
        raise ValueError("duplicate field sequence")
    engine = Replay(root)
    features = []
    labels = []
    times = []
    folds = []
    templates = []
    for d in data:
        fields = d["fields"]
        t = perf_counter_ns()
        x = document([page([s for _, s, _, _ in fields])])
        times.append((perf_counter_ns() - t) / 1000)
        features.append(x)
        languages = [k for k in ("cyr", "en", "no") if x[k]]
        if len(languages) != 1:
            raise ValueError("ambiguous development fold")
        folds.append(languages[0])
        templates.append(template(d))
        labels.append(
            {k: measure(d["gold"], engine.run(fields, d["rules"], k)) for k in ROUTES}
        )
    groups = sorted(set(folds))
    trees = {}
    counts = {}
    for g in groups:
        banned = {t for t, f in zip(templates, folds) if f == g}
        train = [
            (x, y)
            for x, y, f, t in zip(features, labels, folds, templates)
            if f != g and t not in banned
        ]
        counts[g] = len(train)
        trees[g] = fit(train), fit([(no_language(x), y) for x, y in train])
    rows = {k: [] for k in (*ROUTES, "H", "D", "E", "F", "G", "F_no_language")}
    timing = {k: [] for k in rows}
    for d, x, g, baseline in zip(data, features, folds, labels):
        covered = {(i, v) for i, v, _ in d["gold"]} & engine.run(
            d["fields"], d["rules"], "cascade"
        ).masks.keys()
        for k in ROUTES:
            rows[k].append(baseline[k])
        rows["H"].append(baseline[best(baseline)])
        for k in ("D", "E", "F", "G", "F_no_language"):
            r, us = route(
                engine,
                d["fields"],
                d["rules"],
                x,
                k[0],
                trees[g][int(k == "F_no_language")],
            )
            assert all(r.masks[i, v] == kind for i, v, kind in d["rules"])
            rows[k].append(
                dict(
                    measure(d["gold"], r),
                    new_vs_B=len(covered - r.masks.keys()),
                    fallback=int(bool(r.reasons)),
                    review=int(bool(r.reasons)),
                    errors=int("error" in r.reasons),
                )
            )
            timing[k].append(us)
    scores = {}
    for k, rr in rows.items():
        sub = {g: summarize([r for r, f in zip(rr, folds) if f == g]) for g in groups}
        scores[k] = dict(
            summarize(rr),
            worst_zero=min(r["zero"] for r in sub.values()),
            groups=sub,
            vs_B=paired(rr, rows["cascade"]),
            vs_C=paired(rr, rows["union"]),
            gap_miss=sum(r["miss"] - h["miss"] for r, h in zip(rr, rows["H"])),
            route_us=quantile(timing[k]) if timing[k] else None,
        )
    paths = [root / "parsed.json"] + sorted((root / "cascade").glob("dev*.json"))
    return dict(
        sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths],
        fit_sizes=counts,
        features_us=quantile(times),
        scores=scores,
        archived_gpu={
            k: dict(
                seconds=read(root / "cascade" / ("dev" + k + ".json"))["seconds"],
                unique=len(v),
                batches=(len(v) + 11) // 12,
            )
            for k, v in engine.cache.items()
        },
        peak_MiB=round(psutil.Process().memory_info().peak_wset / 2**20, 1),
    )


if __name__ == "__main__":
    out = evaluate(Path(sys.argv[1]))
    Path("results.json").write_text(json.dumps(out, indent=2, allow_nan=False))
    with open("results.csv", "w", newline="") as f:
        cols = "mode n miss extra wrong precision recall f1 zero worst_zero requests fallback review gap_miss".split()
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for k, row in out["scores"].items():
            w.writerow(dict(row, mode=k))
