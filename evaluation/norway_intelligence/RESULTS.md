# Cycle 01 measurements

Detection counts use localization. Typed precision and recall are in [quality.csv](raw/quality.csv). N3gpu includes rules and packs. A complete export covers every target, including all people.

| Mode | TP | FP | FN | Precision | Recall | F1 | No detection miss | PERSON localized | PERSON full | Full targets | Partial | Clean pages |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| N0 | 517 | 0 | 918 | 100.0% | 36.0% | 53.0% | 10/121 | 0/597 | 0/597 | 515/1435 | 2 | 10/121 |
| N1 | 1424 | 662 | 11 | 68.3% | 99.2% | 80.9% | 118/121 | 591/597 | 589/597 | 1417/1435 | 10 | 115/121 |
| N2 | 1352 | 131 | 83 | 91.2% | 94.2% | 92.7% | 72/121 | 519/597 | 518/597 | 1346/1435 | 7 | 70/121 |
| N3gpu | 1208 | 45 | 227 | 96.4% | 84.2% | 89.9% | 63/121 | 447/597 | 450/597 | 1210/1435 | 7 | 62/121 |
| N4 | 1424 | 676 | 11 | 67.8% | 99.2% | 80.6% | 118/121 | 591/597 | 589/597 | 1417/1435 | 10 | 115/121 |
| N5 | 508 | 207 | 927 | 71.0% | 35.4% | 47.3% | 10/121 | 456/597 | 452/597 | 502/1435 | 23 | 10/121 |
| N6 | 1424 | 663 | 11 | 68.2% | 99.2% | 80.9% | 118/121 | 591/597 | 589/597 | 1417/1435 | 10 | 115/121 |

![Export coverage](coverage.png)

## Operating cost

| Mode | Detector p50 / p95 ms | Total p50 / p95 ms | Peak process MiB | REVIEW pages | Off-target masks | Extra masks on 10 negatives |
|---|---:|---:|---:|---:|---:|---:|
| N0 | 3.4 / 6.19 | 520.58 / 2148.58 | 243 | 0.0% | 0 | 0 |
| N1 | 490.7 / 982.46 | 1122.33 / 2807.14 | 3982 | 0.0% | 645 | 39 |
| N2 | 701.65 / 1262.32 | 1357.89 / 3089.13 | 3982 | 0.0% | 125 | 13 |
| N3gpu | 7367.56 / 13904.96 | 8286.33 / 14584.09 | 10669 | 0.0% | 32 | 0 |
| N4 | 649.96 / 1134.15 | 1263.1 / 2945.93 | 3982 | 0.0% | 657 | 40 |
| N5 | 66.96 / 127.18 | 608.9 / 2227.38 | 139 | 0.0% | 191 | 11 |
| N6 | 494.84 / 989.63 | 1124.22 / 2832.36 | 3982 | 0.0% | 645 | 39 |

![Cost](cost.png)

## PERSON strict export coverage by subgroup

| Mode | nb | nn | en | mixed | native | scan | form | synthetic |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| N0 | 0/383 | 0/74 | 0/118 | 0/22 | 0/542 | 0/55 | 0/479 | 0/118 |
| N1 | 379/383 | 74/74 | 114/118 | 22/22 | 542/542 | 47/55 | 471/479 | 118/118 |
| N2 | 341/383 | 64/74 | 100/118 | 13/22 | 479/542 | 39/55 | 429/479 | 89/118 |
| N3gpu | 278/383 | 62/74 | 94/118 | 16/22 | 422/542 | 28/55 | 353/479 | 97/118 |
| N4 | 379/383 | 74/74 | 114/118 | 22/22 | 542/542 | 47/55 | 471/479 | 118/118 |
| N5 | 291/383 | 59/74 | 86/118 | 16/22 | 416/542 | 36/55 | 356/479 | 96/118 |
| N6 | 379/383 | 74/74 | 114/118 | 22/22 | 542/542 | 47/55 | 471/479 | 118/118 |

## Additional breakdowns

[Per-page counts](raw/documents.json) · [Name cases and paired intervals](raw/slices.json) · [CPU and GPU panel](raw/cpu.json) · [Gateway](raw/gateway.json) · [Measurement caveats](README.md)
