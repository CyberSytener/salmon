import json
from policy import *
from pathlib import Path

root = Path("cascade")


def read(k):
    return json.loads((root / (k + ".json")).read_bytes())


def predictions(group):
    a = read(group + "0.6B")["pred"]
    b = read(group + "1.7B")["pred"]
    c = read(group + "select1.7B")["pred"]
    assert set(c) == {s for s, p in a.items() if escalate(s, p)}
    return {
        "rules": {},
        "small": {s: top(p) for s, p in a.items()},
        "medium": {s: top(p) for s, p in b.items()},
        "cascade": {s: decide(s, p, c.get(s)) for s, p in a.items()},
    }


if __name__ == "__main__":
    docs = json.loads(Path("parsed.json").read_bytes())["general"]
    for mode, p in predictions("dev").items():
        miss = fp = bad = tp = wrong = 0
        for d in docs:
            g = {(n, v): k for n, v, k in d["gold"]}
            z = {(n, v): k for n, v, k in d["rules"]}
            z.update(
                {
                    (
                        i,
                        v,
                    ): "public name contact address identifier financial secret".split()[
                        p[s]
                    ]
                    for i, s, v, c in d["fields"]
                    if not c and p.get(s)
                }
            )
            miss += len(g.keys() - z.keys())
            fp += len(z.keys() - g.keys())
            bad += bool(g.keys() - z.keys())
            wrong += sum(g[k] != z[k] for k in g.keys() & z.keys())
        tp = sum(len(d["gold"]) for d in docs) - miss - wrong
        print(mode, miss, fp, bad, round(2 * tp / (2 * tp + miss + fp + 2 * wrong), 4))
