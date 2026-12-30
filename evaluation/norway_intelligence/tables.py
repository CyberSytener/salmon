"""Validate and summarize public counts, with no access to local predictions required."""

from common import *
import csv, statistics


def run():
    rows = read(raw / "documents.json")
    test = read(raw / "test.json")
    roster = read(here / "test.json")
    panel = read(here / "plan.json")["paired"]
    assert len(test) == 7 and len(roster) == 121
    assert len(set((r["mode"], r["id"]) for r in rows)) == len(rows)
    for r in rows:
        assert r["tp"] + r["fn"] == roster[r["id"]]["targets"]
        assert sum(c["localized"] for c in r["cats"].values()) == r["tp"]
        assert sum(c["tp"] + c["fp"] for c in r["cats"].values()) == r["tp"] + r["fp"]
        for c in r["cats"].values():
            assert (
                c["tp"] + c["fn"]
                == sum(c.get(k, 0) for k in ("full", "partial", "open"))
                == c["targets"]
            )
    for n in test:
        subset = [r for r in rows if r["mode"] == n]
        assert {r["id"] for r in subset} == set(roster)
        assert sum(r["tp"] for r in subset) == test[n]["all"]["all"]["tp"]
        assert (
            test[n]["all"]["all"]["targets"] == 1435
            and test[n]["all"]["name"]["targets"] == 597
        )
        assert (
            sum(test[n][k]["all"]["full"] for k in ("nb", "nn", "en", "mixed"))
            == test[n]["all"]["all"]["full"]
        )
        assert 0 <= test[n]["all"]["all"]["cleanExports"] <= len(subset)
    assert len(rows) == 7 * 121 + len([r for r in rows if r["mode"] == "N3"])
    print("Validated", len(rows), "page runs")
    columns = [
        "docs",
        "targets",
        "tp",
        "fp",
        "fn",
        "precision",
        "recall",
        "f1",
        "localized",
        "zeroRate",
        "full",
        "partial",
        "open",
        "strict",
        "cleanExports",
        "absentRate",
    ]
    with (raw / "quality.csv").open("w", encoding="utf8", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(["mode", "group", "category"] + columns)
        for n, groups in test.items():
            for group, cats in groups.items():
                for cat, a in cats.items():
                    writer.writerow([n, group, cat] + [a[k] for k in columns])
    report = [
        "# Cycle 01 measurements",
        "",
        "Detection counts use localization. Typed precision and recall are in [quality.csv](raw/quality.csv). N3gpu includes rules and packs. A complete export covers every target, including all people.",
        "",
        "| Mode | TP | FP | FN | Precision | Recall | F1 | No detection miss | PERSON localized | PERSON full | Full targets | Partial | Clean pages |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for n, groups in test.items():
        a = groups["all"]["all"]
        p = groups["all"]["name"]
        report.append(
            f"| {n} | {a['tp']} | {a['fp']} | {a['fn']} | {a['precision']:.1%} | {a['recall']:.1%} | {a['f1']:.1%} | {a['zero']}/121 | {p['localized']}/597 | {p['full']}/597 | {a['full']}/1435 | {a['partial']} | {a['cleanExports']}/121 |"
        )
    report += [
        "",
        "![Export coverage](coverage.png)",
        "",
        "## Operating cost",
        "",
        "| Mode | Detector p50 / p95 ms | Total p50 / p95 ms | Peak process MiB | REVIEW pages | Off-target masks | Extra masks on 10 negatives |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for n, groups in test.items():
        a = groups["all"]["all"]
        report.append(
            f"| {n} | {a['dt'][0]} / {a['dt'][1]} | {a['total'][0]} / {a['total'][1]} | {a['ram']/2**20:.0f} | {a['reviewRate']:.1%} | {a['off']} | {a['negativeFP']} |"
        )
    report += [
        "",
        "![Cost](cost.png)",
        "",
        "## PERSON strict export coverage by subgroup",
        "",
        "| Mode | nb | nn | en | mixed | native | scan | form | synthetic |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for n, groups in test.items():
        report.append(
            "| "
            + n
            + " | "
            + " | ".join(
                str(groups[k]["name"]["full"]) + "/" + str(groups[k]["name"]["targets"])
                for k in (
                    "nb",
                    "nn",
                    "en",
                    "mixed",
                    "native",
                    "scan",
                    "form",
                    "synthetic",
                )
            )
            + " |"
        )
    report += [
        "",
        "## Additional breakdowns",
        "",
        "[Per-page counts](raw/documents.json) · [Name cases and paired intervals](raw/slices.json) · [CPU and GPU panel](raw/cpu.json) · [Gateway](raw/gateway.json) · [Measurement caveats](README.md)",
    ]
    (raw.parent / "RESULTS.md").write_bytes(("\n".join(report) + "\n").encode())


if __name__ == "__main__":
    run()
