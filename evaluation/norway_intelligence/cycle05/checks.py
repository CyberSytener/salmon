from run import *
from regression import invalid_tests
import csv, collections


def test_policy():
    def analyze(text, tag=None):
        lines = {}
        for j, line in enumerate(text.splitlines()):
            lines[j] = (
                line,
                [
                    (
                        m.start(),
                        m.end(),
                        [m.start() / 80, j / 10, m.end() / 80, (j + 0.7) / 10],
                    )
                    for m in re.finditer(r"\S+", line)
                ],
            )
        if tag:
            a = text.rindex(" ") + 1
            ev, _ = normalize("sample", text, lines, [[a, len(text), tag, 0.999]])
        else:
            ev = []
        masks, q, _ = policy("sample", lines, [], ev, False)
        assert q
        return lines, q

    analyze("Public fee NOK: 6722,50", "AMOUNT")
    analyze("Private salary\nPUBLIC: 7213,00", "AMOUNT")
    analyze("Date\n01.02.2027")
    analyze("Nora Haug", "FULLNAME")
    analyze("Party: Nordheim AS", "ORG")
    lines, q = analyze("Public   salary\n7222,00  8111,50")
    assert (
        count_decisions(lines, [], q)
        == count_decisions(lines, [], [set().union(*q)])
        == 2
    )
    print("context and decision counter OK")


def verify():
    check_pins()
    invalid_tests()
    test_policy()
    records = list(csv.DictReader((raw5 / "pages.csv").open()))
    families = []
    for group, n, sha in [
        ("dev", 6, "38b5b938c8f31c967b26d22b3180a029a1b3e5bd1b4ba8577593de239bbdfbb4"),
        (
            "test",
            54,
            "883989412e37249fdcb9a43de4bcaaae69d600f7b07a5252b284d7efa0a257f5",
        ),
    ]:
        lock = here5 / (group + ".json")
        assert digest(lock) == sha
        ids = read(lock)["ids"]
        assert len(ids) == n
        families.append({m["family"] for m in ids.values()})
        assert all(
            digest(work / f) == h
            for f, h in read(raw5 / (group + "-seal.json")).items()
        )
        assert digest(work / (group + ".gold")) == read(lock)["gold"]
        strict = collections.Counter()
        for i, m in ids.items():
            assert digest(work / (i + ".pdf")) == m["sha"]
            x = read(work / (i + ".arms"))
            assert set(x) == {"raw", "c04", "c05"}
            z = read(work / (i + ".lines"))
            lines = dict(z["lines"])
            text = "\n".join(l for l, sp in lines.values())
            pred = read(work / (i + ".pred"))["pred"]
            try:
                old.project(i, text, lines, pred)
            except Exception:
                strict["old_boundary_failure"] += 1
            fixed = {
                e.bounding_box
                for e in base_hits(i, lines, m["scan"])
                if e.mandatory or not e.review_only
            }
            for arm, r in x.items():
                assert r["release"] is False and fixed <= set(map(tuple, r["masks"]))
                for stage in ["confirm", "preview"]:
                    (row,) = [
                        k
                        for k in records
                        if k["id"] == i and k["arm"] == arm and k["stage"] == stage
                    ]
                    assert sum(
                        int(row[q]) for q in ["full", "open", "partial", "unverified"]
                    ) == int(row["private"])
                    if r["failed"]:
                        assert int(row["blocked"]) == 1 and stage not in r
                    else:
                        assert fixed <= set(map(tuple, r[stage]["boxes"]))
                        assert row["mandatory"] == row["mandatoryFull"]
        print(group, "verified", strict)
    assert families[0].isdisjoint(families[1])
    for p in raw5.iterdir():
        assert p.suffix in [".csv", ".json"] and not any(
            k in p.read_text()
            for k in [
                "NOK ",
                "@",
                "rawSpan",
                "text_span",
                "Users",
                "bounding_box",
                "candidate_id",
            ]
        )


if __name__ == "__main__":
    verify()
