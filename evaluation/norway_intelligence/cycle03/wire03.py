from ctx import *
import re, csv, json
from collections import Counter


def norm(v):
    return "".join(c for c in v.casefold() if c.isalnum())


def status(v, k, text):
    if norm(v) in norm(text):
        return "whole"
    if k == "PERSON":
        parts = re.split(r"[- ]", v)
    elif k == "EMAIL":
        parts = [v.split("@")[0]]
    elif k == "PRIVATE_DATE":
        parts = [v[-4:]]
    elif k == "PRIVATE_AMOUNT":
        parts = [v.split(",")[0]]
    else:
        parts = [norm(v)[-5:], norm(v)[:6]]
    if any(
        re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", text, re.I)
        for x in parts
        if len(x) >= 2
    ):
        return "partial"
    return "absent"


rows = []
for group in ["dev", "test"]:
    lock = read(here / (group + ".json"))
    keys = ["mini", "privaite", "adapted"]
    ids = lock["ids"]
    seal = {i + "." + k: digest(work / (i + "." + k)) for i in ids for k in keys}
    save(raw / (group + "-wire-seal.json"), seal)
    gold = work / (group + ".gold")
    assert digest(gold) == lock["labels"]
    for i, g in read(gold).items():
        for k, mode in zip(keys, ["mini", "opf", "4b"]):
            r = read(work / (i + "." + k))
            (packet,) = r["packets"]
            data = json.loads(packet)
            text = "\n".join(
                msg["content"] for msg in data["messages"] if msg["role"] == "user"
            )
            assert text
            if mode == "4b":
                assert r["live"] and data["model"] == "salmon-mock-v1"
            counts = Counter()
            for cat, a, v, b in g["wire"]:
                if cat.startswith("PUBLIC"):
                    counts[cat + "_lost"] += int(v not in text)
                else:
                    state = status(v, cat, text)
                    counts[state] += 1
                    counts[cat + "_" + state] += 1
                    counts["targets"] += 1
                    counts["directLeak"] += int(
                        state != "absent"
                        and cat in ["PERSON", "ACCOUNT", "NO_ID", "EMAIL"]
                    )
                    if cat == "PRIVATE_AMOUNT":
                        counts["exactPrivate"] += int(v in text)
            meta = ids[i]
            rows.append(
                dict(
                    split=group,
                    id=i,
                    method=mode,
                    lang=meta["lang"],
                    family=meta["family"],
                    surface=meta["surface"],
                    leak=int(counts["whole"] + counts["partial"] > 0),
                    identifierLeak=int(counts["directLeak"] > 0),
                    negative=int(not counts["targets"]),
                    changedControl=int(
                        not counts["targets"]
                        and text != read(work / (i + ".wire"))["text"]
                    ),
                    ms=round(r["dt"], 3),
                    peakMiB=round(read(work / (group + "." + mode + ".peak")) / 2**20),
                    echo=r.get("restored", "NA"),
                    decision=r.get("decision", "NA"),
                    **counts
                )
            )
with (raw / "wire.csv").open("w", newline="") as f:
    w = csv.DictWriter(
        f,
        fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
        restval=0,
        lineterminator="\n",
    )
    w.writeheader()
    w.writerows(rows)
for mode in ["mini", "opf", "4b"]:
    a = [r for r in rows if r["split"] == "test" and r["method"] == mode]
    print(
        mode,
        {
            k: sum(r.get(k, 0) for r in a)
            for k in [
                "leak",
                "identifierLeak",
                "whole",
                "partial",
                "changedControl",
                "exactPrivate",
                "PUBLIC_AMOUNT_lost",
                "PUBLIC_DATE_lost",
            ]
        },
    )
