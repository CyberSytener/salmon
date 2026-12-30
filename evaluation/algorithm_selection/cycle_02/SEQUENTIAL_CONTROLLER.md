# C • NO GO for the full controller

Run python -B replay.py and python -B controller.py. Each controller instance lasts one document. Mandatory rules and spatial checks execute outside the optional budget. The raster comparison retains both fresh scan_page and saved mandatory boxes. C0 replays cascade, C1 union, C2 union with metadata veto, C3 cascade plus localized retry, C4 veto plus retry. C5 skips general on high-confidence nonmetadata small positives, restores disputed optional masks for review, and attempts visual registration when disputed or lacking regions. No dictionary provided. No export authorization. Test exports use only local development fixtures.

Cache keyed by action and region or identical field. Maximum three optional actions per key region. ROI and model field regions are distinct. Budget 1200 ms per page for optional work, estimates 100 ms per crop and 670 ms for geometry, debited at maximum of estimate and observed cost. Model lookups in replay have zero estimated GPU cost and charge observed lookup time. This is a soft cap, not a GPU scheduling guarantee. Failure, insufficient budget or unrecognized geometry preserves mandatory checks and flags review. Unknown language or empty masks in text also flag review. C5 conflicts keep disputed candidates. No assumed human fixes.

| Mode | Text FN/FP | Text review | Raster covered / 28 | Extra boxes | Raster review / 8 | Lost ink |
|---|---|---:|---:|---:|---:|---:|
| C0 | 14/107 | 7.7% | 26 | 128 | 0 | 186944 |
| C1 | 4/327 | 6.6% | 26 | 137 | 0 | 204851 |
| C2 | 4/98 | 7.7% | 26 | 137 | 0 | 204851 |
| C3 | 14/107 | 7.7% | 27 | 128 | 0 | 186944 |
| C4 | 4/98 | 7.7% | 27 | 137 | 0 | 204851 |
| C5 | 4/327 | 44.1% | 28 | 137 | 8 | 239658 |

Text review includes empty-output checks added around all six policies. A2 in isolation has no delegation. On text C3/C4 have no raster to acquire. C5 paid in extra masks and review. On raster, primary fields and model scores are historical. Current rules and retry, geometry and verified exports run locally. C3/C4 use proposals from O0, not O1. The O5 result on both phones does not transfer unchanged to the complete controller. C5 reached full coverage only with review on every page. No evidence of benefit sufficient for that workload.

replay.json includes per-document feature plus planning share. It is large relative to memory lookups and says nothing about actual model latency. In raster_controller.json stage_ms excludes common OCR, export and verification. No claim of a sub-5% end-to-end C5 overhead from these figures.
