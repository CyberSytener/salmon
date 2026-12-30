# Cycle 05 paired results

All 54 test pages are included, with 45 native and nine scanned. Each language stratum has 18 pages. The 45 positive documents contain 234 private fields. Public values include one fee, deadline, organization and registration per page. There were **zero processing or export failures in all three normalized arms**. No page is authorized for disclosure.

[Page metrics](raw/pages.csv) · [Summary](raw/summary.csv) · [Paired audit](raw/paired.json) · [Regression](raw/regression.json) · [Mandatory pixels](raw/mandatory.json)

## Privacy and public utility

F/P/O are full, partial and open private fields. Gap counts private fields whose remaining ink is outside both applied masks and the union of queued review masks. Public columns count untouched value regions. Confirm-all is a simulation of adding every queued mask, with no human decisions. The preview can contain readable private material.

| Track | Arm | Stage | F/P/O | Gap | Fee | Due | Org | Reg | Changed controls |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| Native | Raw | Both |199/0/2|2|12|1|8|0|6/6|
| Native | C04 | Preview |98/0/103|8|41|45|45|0|6/6|
| Native | C05 | Preview |101/0/100|0|45|45|45|0|6/6|
| Native | C04 | Confirm |193/0/8|8|12|1|8|0|6/6|
| Native | C05 | Confirm |201/0/0|0|0|0|2|0|6/6|
| Scan | Raw | Both |32/1/0|1|3|0|2|0|3/3|
| Scan | C04 | Preview |11/0/22|3|9|9|9|0|3/3|
| Scan | C05 | Preview |3/0/30|0|9|9|9|0|3/3|
| Scan | C04 | Confirm |30/0/3|3|3|0|2|0|3/3|
| Scan | C05 | Confirm |33/0/0|0|0|0|1|0|3/3|

C05 preview left 130 fields open, all recoverable by applying the queue. Of 45 positive pages only one already had complete coverage. After simulation all 45 had full coverage. C04 left 11 confidential amount gaps, including all nine bonuses carrying a deceptive public fee label. Raw left two private amount gaps and one partial name. Simulated C05 recovered all nine bonuses but lost all fees and deadlines. Public organizations preserved fell from ten to three versus simulated C04. All nine controls had a locked accounting-pack identifier. The experiment did not remove their registration masks.

## Review effort

Mean, median and p95 are per document including zeros. Decision counts are distinct unresolved value regions after excluding locked findings. Groups reflect the queue presented by the planner. A gap outside review can make the count artificially low.

| Track | Arm | Decisions total | Mean / median / p95 | Groups total | Mean / median / p95 | Preview blocked |
|---|---|---:|---|---:|---|---:|
| Native | Raw |5|0.11 / 0 / 1|5|0.11 / 0 / 1|5/45|
| Native | C04 |206|4.58 / 5 / 7|247|5.49 / 5 / 8|45/45|
| Native | C05 |245|5.44 / 5 / 8|272|6.04 / 6 / 10|45/45|
| Scan | Raw |0|0 / 0 / 0|0|0 / 0 / 0|0/9|
| Scan | C04 |41|4.56 / 5 / 7|48|5.33 / 7 / 8|9/9|
| Scan | C05 |56|6.22 / 8 / 8.6|61|6.78 / 8 / 9.6|9/9|
| All | C04 |247|4.57 / 5 / 7|295|5.46 / 5.5 / 8|54/54|
| All | C05 |301|5.57 / 6 / 8.35|333|6.17 / 6 / 10|54/54|

The 25% reduction target required at most 185 decisions. C05 increased decisions 21.9% and groups 12.9%. Eight pages had fewer decisions, 15 tied and 31 had more. Development went from 29 to 25 decisions on six pages. The direction reversed on the held-out layouts. Simulated outstanding items are zero by construction. The blocked column only describes pending review or failure. The release flag is always false, including raw and confirm-all.

## CPU and normalization

| Track | Extraction p50 / p95 ms | ONNX p50 / p95 ms | Raw total | C04 total | C05 total | Inference peak MiB |
|---|---|---|---|---|---|---:|
| Native |2.84 / 3.38|84.67 / 94.21|86.23 / 95.68|86.32 / 95.72|86.33 / 95.83|572.3|
| Scan |215.06 / 265.15|86.35 / 97.65|87.86 / 99.17|87.93 / 99.22|87.97 / 99.27|572.1|

Totals in ms include the shared model, validation, projection, rules and arm decision, excluding extraction, startup, export and scoring. Timings use wall time. Peak is the inference worker's cumulative Windows working set. The export process peaked at 116.5 MiB. Identical exports on a page share timing. The nine synthetic scans are too few to characterize scanner variability.

The original projection rejected 20 new pages (17 native, three scans). All paired arms used the common whitespace correction, dropping 23 whitespace-only spans. In Cycle 04 regression, six such spans caused five failures. All 478 remaining findings matched prior evidence including offsets and confidence. The new panel had 84 fixed boxes but zero contract-mandatory flags. A separate C05 replay on historical cases preserved 144 fixed boxes and verified all 45 mandatory regions against original ink in both stages.

All exports passed the submitted-mask invariant. Scoring used the original raster, independent gold rectangles and actual embedded output pixels under padded mask geometry. An incomplete private field remains a failure even when the submitted mask passes. This test does not establish comprehensive PDF safety.
