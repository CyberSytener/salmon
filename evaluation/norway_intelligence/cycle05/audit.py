"""Descriptive audit of frozen artifacts only."""

from metrics import *
from run import base_hits

gold = read(work / "test.gold")
rows = list(csv.DictReader((raw5 / "pages.csv").open()))
stats = Counter()
for i, meta in read(here5 / "test.json")["ids"].items():
    case = read(work / (i + ".arms"))
    for arm in ["raw", "c04", "c05"]:
        r = case[arm]
        assert not r["failed"]
        # Only the deliberately deceptive bonus layout has two private amount entries.
        amounts = [b for cat, b in gold[i] if cat == "privateAmount"]
        if len(amounts) == 2:
            with pdf.open(work / (i + ".pdf")) as doc:
                ink = np.asarray(s.page_image(doc[0], 2400).convert("L")) < 150
            for stage in ["preview", "confirm"]:
                o = r[stage]
                state = raster(work / o["path"], ink, o["boxes"])(amounts[-1])
                stats[arm + "_" + stage + "_" + state] += 1
    delta = case["c05"]["decisions"] - case["c04"]["decisions"]
    stats["more" if delta > 0 else "fewer" if delta < 0 else "equal"] += 1
    if not any(not cat.startswith("public") for cat, b in gold[i]):
        lines = dict(read(work / (i + ".lines"))["lines"])
        stats["controlsWithPackIdentifier"] += int(
            any(
                e.detector_id == "pack:no-accounting"
                and e.category == "identifier"
                and not e.review_only
                for e in base_hits(i, lines, meta["scan"])
            )
        )
print(stats)
save(raw5 / "paired.json", stats)
