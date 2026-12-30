import sys, json, csv, hashlib, itertools
from pathlib import Path
from collections import Counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import benchmark as old
from portfolio import Replay, read, ROUTES, KINDS, policy

from oracle import best, measure, loss
from features import page, document
from sequential_router import route
from learned_router import fit
from ablation import no_language

ROOT = HERE.parents[3] / "small-qwen"
BASE = dict(zip(ROUTES, ["Rules", "small", "A", "B", "C"]))


def save(name, data):
    (HERE / name).write_text(
        json.dumps(data, indent=2, allow_nan=False), encoding="utf8"
    )


def oid(*parts):
    return hashlib.sha256(("/".join(map(str, parts))).encode()).hexdigest()[:16]


def training():
    seen = set()
    for d in read(ROOT / "data.json")["train"]:
        for i, s, v, c in d["fields"]:
            if not any(n == i and q == v for n, q, k in d["gold"]) and any(
                n == i and (q in s or v in q) for n, q, k in d["gold"]
            ):
                continue
            seen.add(s)
    return seen


def language(x):
    return max(("cyr", "en", "no"), key=x.get)


def corpus():
    data = read(ROOT / "parsed.json")["general"]
    engine = Replay(ROOT)
    rows = []
    for j, d in enumerate(data):
        f = d["fields"]
        x = document([page([s for i, s, v, c in f])])
        gold = {(i, v): k for i, v, k in d["gold"]}
        raw = {k: engine.run(f, d["rules"], k) for k in ROUTES}
        costs = {k: measure(d["gold"], r) for k, r in raw.items()}
        pred = {BASE[k]: r.masks for k, r in raw.items()}
        pred["H"] = raw[best(costs)].masks
        rows.append(
            dict(
                j=j,
                d=d,
                x=x,
                g=language(x),
                gold=gold,
                p=pred,
                costs=costs,
                review={},
                tmpl=old.template(d),
            )
        )
    for g in sorted({r["g"] for r in rows}):
        banned = {r["tmpl"] for r in rows if r["g"] == g}
        train = [
            (r["x"], r["costs"])
            for r in rows
            if r["g"] != g and r["tmpl"] not in banned
        ]
        trees = [fit(train), fit([(no_language(x), y) for x, y in train])]
        for r in rows:
            if r["g"] != g:
                continue
            d = r["d"]
            for k in ["D", "E", "F", "G", "F_no_language"]:
                res, _ = route(
                    engine, d["fields"], d["rules"], r["x"], k[0], trees[int(k != "F")]
                )
                r["p"][k] = res.masks
                r["review"][k] = bool(res.reasons)
    return rows, engine


def metrics(rows, k, base="B"):
    fn = fp = wrong = bad = targets = new = recovered = review = 0
    for r in rows:
        z = r["p"][k]
        g = r["gold"]
        b = r["p"][base]
        missing = g.keys() - z.keys()
        fn += len(missing)
        fp += len(z.keys() - g.keys())
        wrong += sum(z[t] != g[t] for t in z.keys() & g.keys())
        targets += len(g)
        bad += bool(missing)
        new += len(missing & b.keys())
        recovered += len((g.keys() - b.keys()) & z.keys())
        review += r["review"].get(k, 0)
    tp = targets - fn
    n = tp + fp
    return dict(
        fn=fn,
        fp=fp,
        wrong=wrong,
        detection_precision=tp / max(1, n),
        detection_recall=tp / max(1, targets),
        detection_f1=2 * tp / max(1, n + targets),
        classification_f1=2 * (tp - wrong) / max(1, n + targets),
        document_zero_miss_rate=1 - bad / len(rows),
        zero_documents=len(rows) - bad,
        critical_miss_count=fn,
        new_miss_count=new,
        recovered_miss_count=recovered,
        review_rate=review / len(rows),
    )


def overlap(rows, keys, filename):
    sets = {}
    for k in keys:
        miss = set()
        extra = set()
        pred = {}
        for r in rows:
            z = r["p"][k]
            g = r["gold"]
            j = r["j"]
            miss.update((j, t) for t in g.keys() - z.keys())
            extra.update((j, t) for t in z.keys() - g.keys())
            pred.update({(j, t): v for t, v in z.items()})
        sets[k] = miss, extra, pred
    with (HERE / filename).open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "from to shared_FN FN_only_from shared_FP FP_only_from recovered new category_conflicts".split()
        )
        for a, b in itertools.product(keys, repeat=2):
            m, e, p = sets[a]
            n, h, q = sets[b]
            w.writerow(
                [
                    a,
                    b,
                    len(m & n),
                    len(m - n),
                    len(e & h),
                    len(e - h),
                    len(m - n),
                    len(n - m),
                    sum(p[t] != q[t] for t in p.keys() & q.keys()),
                ]
            )


def audit():
    check = old.evaluate(ROOT)
    rows, engine = corpus()
    keys = list(rows[0]["p"])
    scores = {k: metrics(rows, k) for k in keys}
    for k, v in {
        **BASE,
        "H": "H",
        **{x: x for x in ["D", "E", "F", "G", "F_no_language"]},
    }.items():
        a = check["scores"][k]
        b = read(HERE.parent / "results.json")["scores"][k]
        m = scores[v]
        assert (
            (a["miss"], a["extra"], a["f1"])
            == (b["miss"], b["extra"], b["f1"])
            == (m["fn"], m["fp"], m["classification_f1"])
        )
    overlap(rows, keys, "error_overlap.csv")
    stats = Counter()
    train = training()
    inputs = set()
    errors = []
    extras = Counter()
    ablation = Counter()
    for r in rows:
        d = r["d"]
        p = r["p"]
        g = r["gold"]
        f = d["fields"]
        stats["duplicate_gold_keys"] += len(d["gold"]) - len(g)
        stats["duplicate_field_keys"] += len(f) - len({(i, v) for i, s, v, c in f})
        stats["repeated_gold_across_lines"] += len(g) - len({v for i, v in g})
        stats["train_fields"] += sum(s in train for i, s, v, c in f)
        stats["train_documents_all_fields_seen"] += all(s in train for i, s, v, c in f)
        stats["train_fields_uncovered"] += sum(s in train and not c for i, s, v, c in f)
        stats["uncovered_occurrences"] += sum(not c for i, s, v, c in f)
        inputs.update(s for i, s, v, c in f if not c)
        for t in p["C"].keys() - g.keys():
            s = next(s for i, s, v, c in f if (i, v) == t)
            extras[
                str((t in p["small"], t in p["A"], policy.metadata(s), t in p["B"]))
            ] += 1
        for idx, t in enumerate(g):
            for k in ["H", "F", "F_no_language"]:
                if t in p[k] or (k == "F" and t not in p["B"]):
                    continue
                fields = [s for i, s, v, c in f if (i, v) == t]
                reason = (
                    "ROUTING"
                    if t in p["C"]
                    else "DETECTION" if fields else "CANDIDATE_GENERATION"
                )
                if k == "F_no_language":
                    ablation[
                        str((r["g"], reason, t in p["F"], t in p["small"], t in p["A"]))
                    ] += 1
                errors.append(
                    dict(
                        id=oid("general", r["j"], idx),
                        method=k,
                        language=r["g"],
                        kind=g[t],
                        reason=reason,
                        field_present=bool(fields),
                        small=t in p["small"],
                        medium=t in p["A"],
                    )
                )
    stats["unique_inputs"] = len(inputs)
    assert inputs == engine.cache["0.6B"].keys() == engine.cache["1.7B"].keys()
    sel = engine.cache["select1.7B"]
    assert sel.keys() == {
        s for s in inputs if policy.escalate(s, engine.cache["0.6B"][s])
    }
    stats["selected"] = len(sel)
    stats["select_top_changes"] = sum(
        policy.top(sel[s]) != policy.top(engine.cache["1.7B"][s]) for s in sel
    )
    save(
        "baseline_reproduction.json",
        dict(
            scores=scores,
            checks=stats,
            feature_us=check["features_us"],
            input_hashes=check["sha256"],
        ),
    )
    save("error_taxonomy.json", dict(misses=errors, extra_C=extras, ablation=ablation))
    print(
        stats, extras, ablation, [e for e in errors if e["method"] != "F_no_language"]
    )


if __name__ == "__main__":
    audit()
