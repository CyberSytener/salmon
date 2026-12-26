"""Check for value overlap and compare adapters without printing source text."""

import json, re
from pathlib import Path


def normalized(value):
    return re.sub(r"\W", "", value.casefold())


def check_splits(data, rehearsal):
    seen = {
        normalized(v) for d in data["train"] + rehearsal for _, _, v, _ in d["fields"]
    }
    for group in ("registry", "blind"):
        values = {normalized(v) for d in data[group] for _, v, _ in d["gold"]}
        if seen & values:
            raise ValueError("Target overlap in " + group)
        seen.update(values)


def report(root):
    def read(name):
        return json.loads((root / name).read_bytes())

    data = read("dataset.json")
    check_splits(data, json.loads(Path("parsed.json").read_bytes())["train"])
    first = read("0.6B-metrics.json")
    mixed = read("0.6B-mixed-metrics.json")
    base = {**first["before"], **mixed["before"]}
    print("| Корпус | До | С подписями | Смешанное обучение |")
    print("|---|---:|---:|---:|")
    for group, before in base.items():

        def cell(row):
            if row is None:
                return "—"
            return f"{row['missed']} / {row['extra']} / {row['f1']:.2%}"

        print(
            f"| {group} | {cell(before)} | {cell(first['after'].get(group))} | {cell(mixed['after'][group])} |"
        )
    for name, trial in (("labels", first), ("mixed", mixed)):
        regressions = [
            group
            for group, row in trial["after"].items()
            if row["missed"] > base[group]["missed"]
        ]
        print(name, "increased misses:", regressions)


if __name__ == "__main__":
    report(Path("registry26"))
