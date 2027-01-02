from error_overlap import *
from dataclasses import dataclass
import numpy as np
import re
from time import perf_counter_ns


@dataclass(frozen=True)
class Evidence:
    candidate_id: str
    detector_id: str
    detector_version: str
    source_id: str
    dependency_group: str
    page_id: str
    region_id: str
    category: str
    confidence: float | None
    confidence_calibrated: bool
    format_valid: bool | None
    checksum_valid: bool | None
    context_support: bool
    geometry_support: bool | None
    dictionary_support: bool | None
    mandatory: bool
    conflict_flags: tuple
    processing_cost_ms: float | None


def metadata(s):
    return policy.metadata(s) or bool(re.match(r"^инструкция\s*:", s, re.I))


def inputs(j, fields, rules, e):
    records = []
    for n, (i, s, v, c) in enumerate(fields):
        key = (i, v)
        required = key in rules
        if required:
            votes = [("rules", rules[key], None)]
        else:
            a = e.score("0.6B", s)
            b = e.score("1.7B", s)
            votes = [
                (k, KINDS[policy.top(p)], max(p))
                for k, p in [("small", a), ("medium", b)]
            ]
            if not any(k != "public" for _, k, _ in votes):
                continue
        conflict = len({k for _, k, _ in votes}) > 1
        flags = ("disagree",) if conflict else ()
        meta = metadata(s)
        ev = [
            Evidence(
                oid(j, n),
                name,
                "39b812c",
                oid(j),
                "same_parse",
                oid(j, 0),
                oid(j, n),
                cat,
                prob,
                False,
                None,
                None,
                not meta,
                None,
                None,
                required,
                flags,
                None,
            )
            for name, cat, prob in votes
        ]
        if required:
            continue
        x = [
            1 - a[0],
            1 - b[0],
            max(a),
            max(b),
            float(meta),
            float(":" in s),
            float(s.isalpha()),
            float(any(c.isdigit() for c in v)),
            min(1, len(v) / 40),
            float(conflict),
        ]
        records.append((key, s, ev, x))
    return records


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


def logistic(x, y):
    w = np.zeros(x.shape[1])
    bias = 0.0
    for i in range(250):
        err = sigmoid(x @ w + bias) - y
        w -= 0.8 * (x.T @ err / len(y) + 0.001 * w)
        bias -= 0.8 * err.mean()
    return lambda z: sigmoid(z @ w + bias)


def tree(x, y, depth=3):
    base = y.mean()
    if not depth or len(y) < 12 or base in (0, 1):
        return lambda z: np.full(len(z), base)
    best = None
    for i in range(x.shape[1]):
        for t in np.unique(np.quantile(x[:, i], [0, 0.1, 0.25, 0.5, 0.75, 0.9])):
            m = x[:, i] <= t
            if min(sum(m), sum(~m)) < 5:
                continue
            score = y[m].var() * m.mean() + y[~m].var() * (1 - m.mean())
            if best is None or score < best[0]:
                best = score, i, t, m
    if not best:
        return lambda z: np.full(len(z), base)
    _, i, t, m = best
    l = tree(x[m], y[m], depth - 1)
    r = tree(x[~m], y[~m], depth - 1)
    return lambda z: np.where(z[:, i] <= t, l(z), r(z))


def learners(x, y, groups):
    oof = np.zeros((len(y), 2))
    for j in range(4):
        m = groups == j
        if not m.any():
            continue
        assert (~m).any()
        for i, model in enumerate((logistic, tree)):
            oof[m, i] = model(x[~m], y[~m])(x[m])
    stack = logistic(oof, y)
    f, g = logistic(x, y), tree(x, y)
    return [f, g, lambda z: stack(np.column_stack((f(z), g(z))))]


def deterministic(ev):
    return ev[0].mandatory or ev[0].context_support


def decide(ev, mode, p=None, threshold=None):
    if ev[0].mandatory:
        return "MASK"
    if mode == "A2":
        keep = deterministic(ev)
    elif mode == "A3":
        keep = sum(
            w * (v.category != "public") for w, v in zip((0.55, 0.45), ev)
        ) >= 0.5 and deterministic(ev)
    else:
        keep = p >= threshold
    return "MASK" if keep else "REJECT_OPTIONAL_CANDIDATE"


def experiment():
    rows, e = corpus()
    seen = training()
    for r in rows:
        r["rec"] = inputs(r["j"], r["d"]["fields"], r["p"]["Rules"], e)
        r["p"]["A0"] = r["p"]["C"]
        r["p"]["A1"] = r["p"]["B"]
        for k in range(2, 8):
            r["p"]["A" + str(k)] = r["p"]["Rules"].copy()
        r["review"]["A7"] = False
        assert {a[0] for a in r["rec"]} == r["p"]["C"].keys() - r["p"]["Rules"].keys()
    details = {}
    groups = sorted(set(r["g"] for r in rows))
    for idx, g in enumerate(groups):

        def samples(lang, ban, clean):
            return [
                (r, t, s, ev, x)
                for r in rows
                if r["g"] == lang
                for t, s, ev, x in r["rec"]
                if s not in ban and (not clean or s not in seen)
            ]

        test = samples(g, set(), False)
        ban = {a[2] for a in test}
        cal = samples(groups[(idx + 1) % 3], ban, True)
        train = samples(groups[(idx + 2) % 3], ban | {a[2] for a in cal}, True)

        def xy(data):
            return np.array([a[4] for a in data]), np.array(
                [float(t in r["gold"]) for r, t, *_ in data]
            )

        x, y = xy(train)
        cx, cy = xy(cal)
        models = learners(
            x,
            y,
            np.array([int(oid("fold", s)[:8], 16) % 4 for r, t, s, ev, z in train]),
        )
        thresholds = [float(min(f(cx)[cy == 1])) for f in models]

        def predictions(data):
            z = np.array([a[4] for a in data])
            learned = [f(z) for f in models]
            return [
                [decide(ev, "A2"), decide(ev, "A3")]
                + [decide(ev, "learned", v[j], t) for v, t in zip(learned, thresholds)]
                for j, (r, key, s, ev, x) in enumerate(data)
            ]

        cal_pred = predictions(cal)
        losses = [
            (sum((cy == 1) & ~m), sum((cy == 0) & m), i)
            for i, m in enumerate((np.array(cal_pred) == "MASK").T)
        ]
        winner = min(losses)[2]
        details[g] = dict(
            train=len(train),
            cal=len(cal),
            test=len(test),
            thresholds=thresholds,
            winner="A" + str(winner + 2),
            seen_test=sum(a[2] in seen for a in test),
        )
        for (r, t, s, ev, _), actions in zip(test, predictions(test)):
            for i, action in enumerate(actions + [actions[winner]], 2):
                if action == "MASK":
                    r["p"]["A" + str(i)][t] = r["p"]["C"][t]
            if ev[0].conflict_flags and (
                not deterministic(ev) or min(v.confidence for v in ev) < 0.99
            ):
                r["review"]["A7"] = True
                r["p"]["A7"][t] = r["p"]["C"][t]
    keys = ["A" + str(i) for i in range(8)]
    for r in rows:
        for k in keys:
            assert r["p"]["Rules"].items() <= r["p"][k].items()
    out = {
        k: dict(
            metrics(rows, k),
            new_vs_C=metrics(rows, k, "C")["new_miss_count"],
            groups={g: metrics([r for r in rows if r["g"] == g], k) for g in groups},
        )
        for k in keys
    }
    overlap(rows, keys, "arbitration_overlap.csv")
    save("arbitration.json", dict(scores=out, folds=details))
    print(details, [(k, v["fn"], v["fp"], v["review_rate"]) for k, v in out.items()])


if __name__ == "__main__":
    experiment()
