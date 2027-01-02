from error_overlap import *


def run():
    rows, e = corpus()
    calls = Counter()
    for r in rows:
        p = r["p"]
        g = r["gold"]
        cost = r["costs"]
        actions = [
            k for k in cost if cost[k]["requests"] <= cost["cascade"]["requests"]
        ]
        opt = best({k: cost[k] for k in actions})
        p["H4"] = p[BASE[opt]]
        p["H1"] = p["H"]
        calls["H1"] += cost[best(cost)]["requests"]
        calls["H4"] += cost[opt]["requests"]
        calls["H2"] += cost["union"]["requests"]
        z = p["Rules"].copy()
        for t in g.keys() & p["C"].keys():
            if t not in z:
                labels = [p[k][t] for k in ("small", "A") if t in p[k]]
                z[t] = g[t] if g[t] in labels else labels[0]
        p["H2"] = z
        for k in ("H1", "H2", "H4"):
            assert p["Rules"].items() <= p[k].items()
    out = {
        k: dict(metrics(rows, k), requests=calls[k], vs_C=metrics(rows, k, "C"))
        for k in calls
    }
    root = ROOT / "cascade"
    hist = read(root / "exports.json")
    delta = read(root / "delta.json")
    out["H3_pdf_partial"] = dict(
        targets=sum(len(d["gold"]) for d in read(root / "cases.json")),
        miss=sum(
            len(set(v["cascade"]["missed"]) & set(delta[k]["missed"]))
            for k, v in hist.items()
        ),
        fp=None,
    )
    save("oracles.json", out)
    print(
        [
            (k, v.get("fn"), v.get("fp"), v.get("requests"), v.get("wrong"))
            for k, v in out.items()
        ]
    )


if __name__ == "__main__":
    run()
