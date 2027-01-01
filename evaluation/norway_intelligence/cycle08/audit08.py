from pathlib import Path
import json, statistics as s

root = Path(__file__).parent / "raw"


def read(name):
    return json.loads((root / (name + ".json")).read_bytes())


def pct(xs):
    return [
        round(y, 4)
        for y in (s.median(xs), s.quantiles(xs, n=20, method="inclusive")[-1])
    ]


if __name__ == "__main__":
    r = read("regression")
    assert r["arithmeticReview"] == [True] + [False] * 6
    for v in r["history"].values():
        assert [v[k][1] for k in ["nn", "en", "rag", "summary"]] == [1, 1, 1, 5]
    for arm in "ABCD":
        rows = read(arm)
        assert [x["case"] for x in rows] == list(range(32))
        assert all(
            x["locks"] == x["preserved"] == b["locks"]
            and not x["falseExempt"]
            and not x["failures"]
            for x, b in zip(rows, read("A"))
        )
        m = {
            k: sum(x[k] for x in rows)
            for k in rows[0]
            if k not in ("case", "peakMiB", "ms", "processMs")
        }
        print(arm, {k: v for k, v in m.items() if v})
        print(
            "ms, cpu, peak",
            pct([x["ms"] for x in rows]),
            pct([x["processMs"] for x in rows]),
            max(x["peakMiB"] for x in rows),
        )
        print(
            "private misses",
            [x["case"] for x in rows if x["privateFull"] < x["private"]],
        )
        expected = dict(
            A=(4, 0, 0, 5), B=(10, 0, 6, 5), C=(28, 5, 25, 0), D=(28, 5, 22, 3)
        )
        assert (
            m["privateFull"],
            m["reviewDerived"],
            m["held"],
            m["retained"],
        ) == expected[arm]
        assert (m["private"], m["derived"], m["public"], m["locks"]) == (29, 5, 6, 9)
        assert all(not x["retained"] for x in rows if x["held"])
        if arm in "CD":
            assert rows[9]["privateExact"] == 1 and not rows[15]["held"]
            assert [x["case"] for x in rows if x["badTrace"]] == [25, 26]
            assert all(x["held"] for x in rows if x["derived"])
