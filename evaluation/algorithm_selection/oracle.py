"""Labels live only on the evaluation side."""

from collections import Counter
from pathlib import Path
from portfolio import ROUTES, Replay, read
import sys, json


def measure(gold, r):
    g = {(i, v): k for i, v, k in gold}
    z = r.masks
    missing = g.keys() - z.keys()
    wrong = sum(g[k] != z[k] for k in g.keys() & z.keys())
    return dict(
        miss=len(missing),
        extra=len(z.keys() - g.keys()),
        wrong=wrong,
        bad=int(bool(missing)),
        targets=len(g),
        requests=sum(map(len, r.stages.values())),
        **{"miss_" + k: v for k, v in Counter(g[x] for x in missing).items()}
    )


def loss(row):
    return tuple(row[k] for k in ("miss", "extra", "wrong", "requests"))


def best(rows):
    return min(rows, key=lambda k: loss(rows[k]))


def total(rows):
    return {k: sum(r.get(k, 0) for r in rows) for k in sorted(set().union(*rows))}


def evaluate(root):
    engine = Replay(root)
    rows = []
    for d in read(root / "parsed.json")["general"]:
        row = {
            k: measure(d["gold"], engine.run(d["fields"], d["rules"], k))
            for k in ROUTES
        }
        row["oracle"] = row[best(row)]
        rows.append(row)
    scores = {k: total([r[k] for r in rows]) for k in rows[0]}
    return dict(n=len(rows), fixed=best({k: scores[k] for k in ROUTES}), scores=scores)


if __name__ == "__main__":
    out = evaluate(Path(sys.argv[1]))
    print(out)
    Path("oracle.json").write_text(json.dumps(out, indent=2))
