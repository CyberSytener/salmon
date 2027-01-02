# Replay the SAF-T semantic comparison

Use Python 3.12 in the Cycle 15 directory with the existing Cycle 14 research cache and libraries. [Cycle 14 setup](../cycle14/README.md) documents the pinned research environment. This cycle adds no dependencies. Its setup step fetches only the official 1.40 schema on a cache miss and verifies the pinned SHA-256. During evaluation the previous schemas, libraries and lists are read locally. Run from a checkout containing the frozen packets. The optional fixture generator is unnecessary for replay.

```powershell
python -B prepare.py
python -B run.py --out .cache/replay
python -B history.py C:/Users/Exempel/Desktop/salmon/no08-research
```

Supply your own local Git repository containing the frozen alpha commit as the final argument to the history command. Compare the replay's cases, statuses, values, citations, event log and historical results with [raw/metrics.json](raw/metrics.json). CPU and memory counters vary by run. The gate reads the original source files and the explicit scope and statement in each packet; the runner makes no postings or other accounting decisions.

[Protocol](PROTOCOL.md) · [Results](RESULTS.md) · [Decisions](DECISION.md)
