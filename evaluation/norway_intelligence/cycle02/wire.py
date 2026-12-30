from paths import *
import csv, re
from collections import Counter

assert (
    digest(base / "free.json")
    == "2b9dba4442914f7913d720480fcc3a35b3502d687487cb69841cc81d3a9b503a"
)
methods = ["stock", "adapted", "pasteguard", "privaite", "mini"]
seal = {}
for i, d in inputs("free"):
    for m in methods:
        p = local / (i + "." + m)
        seal[p.name] = digest(p)
save(raw / "free-predictions.json", seal)
assert digest(local / "free.gold") == read(base / "free.json")["labels"]


def norm(s):
    return "".join(c for c in s.casefold() if c.isalnum())


rows = []
for split in ["pilot", "final", "free"]:
    g = read(local / (split + ".gold"))
    for m in methods:
        for i, d in inputs(split):
            packet = read(local / (i + "." + m))
            (body,) = packet["packets"]
            text = norm(json.dumps(json.loads(body), ensure_ascii=False))
            price = re.search(r"NOK (\d+)", d["text"])[1]
            targets = g[i] if split == "free" else [r[1] for r in g[i]]
            whole = partial = 0
            for v in targets:
                if norm(v) in text:
                    whole += 1
                elif any(
                    norm(x) in text
                    for x in (
                        v.split("@")[:1]
                        if "@" in v
                        else [norm(v)[-6:]] if v.startswith("+") else v.split()
                    )
                    if len(x) >= 3
                ):
                    partial += 1
            rows.append(
                dict(
                    split=split,
                    method=m,
                    id=i,
                    lang=d["lang"],
                    targets=len(targets),
                    whole=whole,
                    partial=partial,
                    leak=int(whole + partial > 0),
                    priceLost=int(price not in body),
                    restored=packet.get("restored"),
                    live=packet.get("live"),
                    decision=packet.get("decision"),
                    ms=round(packet["dt"], 2),
                )
            )
        a = [r for r in rows if r["method"] == m and r["split"] == split]
        print(
            split,
            m,
            *[
                sum(r[k] for r in a)
                for k in ["targets", "whole", "partial", "leak", "priceLost"]
            ],
            sum(r["restored"] == True for r in a),
            sum(r["live"] == True for r in a)
        )
with (raw / "wire.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
