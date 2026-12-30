from common import *
from collections import defaultdict
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


def main():
    data = read(raw / "documents.json")
    groups = defaultdict(list)
    for row in data:
        groups[row["mode"]].append(row)
    summary = read(raw / "test.json")
    modes = sorted(summary)
    fam = sorted({r["family"] for r in data})
    rng = np.random.default_rng(42)
    resamples = rng.integers(0, len(fam), size=(5000, len(fam)))
    samples = {}
    by = {}
    for m in modes:
        rows = groups[m]
        assert len(rows) == 121
        a = np.array(
            [
                [
                    sum(
                        x["cats"]["name"].get("full", 0)
                        for x in rows
                        if x["family"] == f
                    ),
                    sum(x["cats"]["name"]["targets"] for x in rows if x["family"] == f),
                    sum(
                        sum(c.get("full", 0) for c in x["cats"].values())
                        == x["targets"]
                        for x in rows
                        if x["family"] == f
                    ),
                    sum(x["family"] == f for x in rows),
                ]
                for f in fam
            ]
        )
        r = a[resamples].sum(axis=1)
        samples[m] = np.stack(
            [r[:, 0] / np.maximum(r[:, 1], 1), r[:, 2] / r[:, 3]], axis=1
        )
        by[m] = {}
        for k in rows[0]["personSlices"]:
            total, hit = np.array([v["personSlices"][k] for v in rows]).sum(axis=0)
            by[m][k] = dict(n=int(total), localized=int(hit))
        for k, mask in [
            ("positive", [v for v in rows if v["targets"]]),
            ("multi", [v for v in rows if v["cats"]["name"]["targets"] > 1]),
            ("nonUDI", [v for v in rows if v["family"] != "udi"]),
        ]:
            by[m][k] = dict(
                docs=len(mask),
                clean=sum(
                    sum(c.get("full", 0) for c in v["cats"].values()) == v["targets"]
                    for v in mask
                ),
                persons=sum(v["cats"]["name"]["targets"] for v in mask),
                full=sum(v["cats"]["name"].get("full", 0) for v in mask),
            )
        by[m]["publicExtraPerNegative"] = [v["fp"] for v in rows if v["targets"] == 0]
        by[m]["wrongType"] = summary[m]["all"]["all"]["tp"] - sum(
            v["tp"] for k, v in summary[m]["all"].items() if k != "all"
        )
    for m in modes:
        by[m]["pairedDeltaVs4B"] = (
            np.percentile(samples[m] - samples["N3gpu"], [2.5, 97.5], axis=0)
            .round(5)
            .tolist()
        )
    save(raw / "slices.json", by)
    labels = [
        "N0  Rules + packs",
        "N1  0.6B",
        "N2  1.7B",
        "N3  4B + rules",
        "N4  Cascade",
        "N5  NB NER",
        "N6  Hybrid",
    ]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.5), sharey=True)
    for ax, key, title in zip(
        axes,
        ["name", "all", "clean"],
        ["PERSON ink covered", "All targets covered", "Pages without misses"],
    ):
        vals = [
            (
                summary[m]["all"][key]["strict"]
                if key != "clean"
                else summary[m]["all"]["all"]["cleanExports"] / 121
            )
            for m in modes
        ]
        bars = ax.barh(
            range(len(modes)),
            vals,
            color=[
                "#6b7889",
                "#127576",
                "#127576",
                "#354998",
                "#127576",
                "#6b7889",
                "#127576",
            ],
            height=0.57,
        )
        ax.bar_label(bars, labels=[f"{x:.1%}" for x in vals], padding=4, fontsize=9)
        ax.set(
            xlim=(0, 1.18),
            xticks=[0, 0.5, 1],
            yticks=range(len(modes)),
            yticklabels=labels,
        )
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.set_title(title, loc="left", size=12, weight="bold")
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.grid(axis="x", alpha=0.16)
        ax.set_axisbelow(True)
    axes[0].invert_yaxis()
    fig.suptitle(
        "Salmon Norway  /  Strict export coverage on 121 held-out pages",
        size=16,
        weight="bold",
    )
    fig.tight_layout(pad=1.7)
    fig.savefig(raw.parent / "coverage.png", dpi=160)
    fig, ax = plt.subplots(figsize=(9, 5))
    for m, label in zip(modes, labels):
        a = summary[m]["all"]["all"]
        x = a["dt"][0]
        y = a["fp"] / 121
        ax.scatter(x, y, s=80, color="#354998" if m == "N3gpu" else "#127576")
        ax.annotate(
            label, (x, y), xytext={"N1":(-68,6),"N6":(-71,-14),"N4":(12,5),"N3gpu":(-87,6)}.get(m,(7,5)), textcoords="offset points", fontsize=9
        )
    ax.set(
        xscale="log",
        xlabel="Median detector time (ms, log scale)",
        ylabel="Unmatched predictions per page",
        xlim=(1, 30000),ylim=(-.35,6.4),
    )
    ax.set_title(
        "Detector cost and extra masks  /  OCR and PDF export excluded",
        loc="left",
        weight="bold",
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(alpha=0.16)
    fig.tight_layout()
    fig.savefig(raw.parent / "cost.png", dpi=155)


if __name__ == "__main__":
    main()
