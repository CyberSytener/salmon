"""Compare every output digest across all mixed benchmark repetitions."""
import json
import sys
from statistics import median
from pathlib import Path

root = Path(sys.argv[1])
summary = {}
for repeat in (0,1):
    metrics = {}
    rows = []
    for mode in ("old","new"):
        files = sorted(root.glob("run-"+mode+"*.json"))
        assert len(files)==3
        group = [row for p in files for row in json.loads(p.read_bytes()) if row["repeat"]==repeat]
        assert len(group)==3
        rows.extend(group)
        metrics[mode] = {key:median(row[key] for row in group) for key in ("seconds","cpu","modelCpu","peakMiB")}
        metrics[mode]["runs"] = [r["seconds"] for r in group]
    assert all(len(row["results"])==7+3*repeat for row in rows)
    signatures = {tuple((r["kind"],r["hash"]) for r in row["results"]) for row in rows}
    metrics["identical"] = len(signatures)==1
    metrics["savingsPercent"] = {key:round(100*(1-metrics["new"][key]/metrics["old"][key]),2)
                                  for key in ("seconds","cpu","peakMiB")}
    summary["overlap" if repeat else "unique"] = metrics
    print(metrics)
(root/"summary.json").write_text(json.dumps(summary,indent=2))
assert all(m["identical"] for m in summary.values())
