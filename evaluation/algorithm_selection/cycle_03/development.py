from leakage import *
from error_overlap import metrics
from arbitration import metadata, logistic
from address import address
from shadow import suggestion
from time import perf_counter_ns


def controls():
    neg = [
        "IBAN: NO93 8601 1117 947",
        "2026-12-03",
        "Invoice: 32145",
        "€ 2300",
        "https://street.example/25",
        "Street Bank Ltd",
        "Total 10 units",
        "Reference 2020",
        "Bank: 00000000",
        "Road Works Ltd",
    ]
    pos = [
        "14 Sample Street",
        "Shipping Address: 12 Hill Road, Apt 4",
        "Postadresse: Postboks 52",
        "Forretningsadresse: Prøveveien 20",
        "Billing Address: PO Box 33",
        "Park Lane 19",
        "Adresse: 0123 Oslo",
    ]
    return dict(
        false=sum(address(s, True) for s in neg),
        negatives=len(neg),
        found=sum(address(s, True) for s in pos),
        positives=len(pos),
    )


def adv():
    cases = [
        "Test Person",
        "12 Example Lane",
        "202-555-0100",
        "AX-1234",
        "X Q",
        "unknown",
        "active",
        "A and B",
        "Multiple\n12 Test Lane",
        "Ukjent Name",
        "??",
        "active",
    ]
    results = Counter()
    for i, v in enumerate(cases):
        label = "Statvs" if i == 5 else "Manual"
        meta = metadata(label + ": " + v)
        action = suggestion(meta, v, conflict=i in {6, 7}, unknown=i in {5, 10})
        results["cases"] += 1
        results["EA2_reject"] += meta
        results["EA3_reject"] += action == "PUBLIC_HINT"
        results["EA4_review"] += action == "REVIEW"
        assert suggestion(meta, v, mandatory=True) == "MASK"
    return results


def run():
    rows, e = corpus()
    seen = training()
    algs = ["AD" + str(i) for i in range(5)] + ["EA" + str(i) for i in range(6)]
    pending = []
    timings = []
    for r in rows:
        p = r["p"]
        fields = r["d"]["fields"]
        rules = p["Rules"]
        for k in algs:
            p[k] = (p["B"] if k in ("AD0", "EA0") else p["C"]).copy()
        p["AD1"] = p["B"].copy()
        p["AD2"] = p["B"].copy()
        p["AD3"] = p["B"].copy()
        t = perf_counter_ns()
        for i, s, v, c in fields:
            key = i, v
            if address(s):
                for k in ("AD1", "AD2"):
                    p[k].setdefault(key, "address")
            if address(s, True):
                for k in ("AD3", "AD4"):
                    p[k].setdefault(key, "address")
            if key not in p["C"] or key in rules:
                continue
            meta = metadata(s)
            a = e.score("0.6B", s)
            b = e.score("1.7B", s)
            conflict = a.index(max(a)) != b.index(max(b))
            if meta:
                p["EA2"].pop(key)
            action = suggestion(meta, v, conflict=conflict)
            if action == "PUBLIC_HINT":
                p["EA3"].pop(key)
            if action == "REVIEW":
                r["review"]["EA4"] = r["review"]["EA5"] = True
                pending.append(
                    (
                        r,
                        key,
                        [
                            int(meta),
                            len(v) / 30,
                            float(any(c.isdigit() for c in v)),
                            max(a),
                            max(b),
                        ],
                        s,
                    )
                )
        timings.append((perf_counter_ns() - t) / 1e6)
        for k in algs:
            assert rules.items() <= p[k].items()
    rank = {}
    for g in ("cyr", "en", "no"):
        test = [a for a in pending if a[0]["g"] == g]
        banned = {a[3] for a in test} | seen
        train = [a for a in pending if a[0]["g"] != g and a[3] not in banned]
        if not train or not test:
            continue
        model = logistic(
            np.array([a[2] for a in train]),
            np.array([float(k in r["gold"]) for r, k, x, s in train]),
        )
        scores = model(np.array([a[2] for a in test]))
        order = np.argsort(-scores, kind="stable")
        rank[g] = dict(
            total=len(test),
            targets=sum(k in r["gold"] for r, k, x, s in test),
            top20=sum(test[i][1] in test[i][0]["gold"] for i in order[:20]),
            unranked20=sum(k in r["gold"] for r, k, x, s in test[:20]),
        )
    clean = [r for r in rows if not any(s in seen for i, s, v, c in r["d"]["fields"])]
    groups = {
        "all": rows,
        "no_known_overlap": clean,
        **{g: [r for r in rows if r["g"] == g] for g in ("cyr", "no", "en")},
    }
    scores = {g: {k: metrics(group, k) for k in algs} for g, group in groups.items()}
    result = dict(
        groups=scores,
        address_controls=controls(),
        adversarial=adv(),
        ranking=rank,
        combined_ms=np.percentile(timings, [50, 95]).tolist(),
    )
    print(
        [(k, v["fn"], v["fp"], v["review_rate"]) for k, v in scores["all"].items()],
        controls(),
        adv(),
        rank,
    )
    save(BASE / "development.json", result)


if __name__ == "__main__":
    run()
