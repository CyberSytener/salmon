# A native row-binding gain and a scan coverage trade-off

The fresh holdout had 13 fictional workspaces in two renditions each: 14 positive, eight matched and four indeterminate renditions. The two forms share the same visible facts and are correlated. One malformed bank amount and one absent invoice service end contributed both indeterminate pairs. B is the locked Cycle 10 baseline. G binds native cells to account rows and holds raster inputs. R additionally admits a mapped native source after checking the full rendered page.

| Fresh holdout | B | G | R |
|---|---:|---:|---:|
| Supported discrepancy candidates / 14 | 10 | 6 | 9 |
| Missed discrepancies | 4 | 8 | 5 |
| Exact expected amount, booked amount, currency and delta / issued | 16/17 | 10/10 | 16/16 |
| Supported comparisons / 22 substantively resolvable renditions | 16 | 10 | 16 |
| False discrepancy alerts / unsupported comparisons | 1 / 1 | 0 / 0 | 0 / 0 |
| Incorrect machine match proposals | 0 | 0 | 0 |
| Reviewer confirmations / incorrect confirmed matches | 0 / 0 | 0 / 0 | 0 / 0 |
| Unresolved, no arithmetic | 9 | 16 | 10 |
| Exception queue, cases / cited locations | 23 / 230 | 22 / 138 | 22 / 232 |
| Valid source citations / total | 256/256 | 192/192 | 286/286 |
| Total CPU / wall time, ms | 3172 / 3184 | 391 / 393 | 750 / 745 |
| Median CPU / wall per rendition, ms | 94 / 91 | 16 / 15 | 31 / 25 |
| Peak Windows process working set, bytes | 174,112,768 | 59,998,208 | 138,670,080 |

R's 103 citations with a native-original link carry the original file's revision plus the raster revision and original-coordinate region. Those links are attributes of the listed citations. Per-case runtime includes local extraction, verification and evidence construction; excludes process startup, scoring and reviewer time. B performs OCR on scans, G/R avoid OCR. A smaller queue does not establish less hands-on work: R had one fewer queued case and two more cited locations than B. Every raster result remained queued. Exact native zero-delta candidates could leave the exception queue. No method recorded a reviewer confirmation.

| Fresh stratum (13 each) | B supported / discrepancies found | G supported / discrepancies found | R supported / discrepancies found |
|---|---:|---:|---:|
| Native | 8 / 5 | 10 / 6 | 10 / 6 |
| Raster | 8 / 5 | 0 / 0 | 6 / 3 |

## Case-level explanation

| Holdout case | R native / raster | Why it matters |
|---|---|---|
| 01 bank | +1,001.05 NOK / same held | Exact rendering and scoped closing-balance occurrence. |
| 02 bank | 0.00 EUR / same held | Matched control. |
| 03 bank | Unresolved / unresolved | Source prints 23.4O0,80. B produced a false +1,001.05 NOK on the raster. R retained the letter and withheld arithmetic. |
| 04 bank | +1,001.05 NOK / unresolved | JPEG compression invalidated exact rendering; the discrepancy still counts as missed. |
| 05 loan | +15,500.50 NOK / same held | Displaced principal uniquely bound to the proper installment. |
| 06 loan | 0.00 EUR / same held | Same displaced structure with matched liability. |
| 07 loan | Unresolved / unresolved | Midpoint principal failed the row-band margin. Both are missed discrepancies. |
| 08 loan | +15,500.50 NOK / unresolved | No local native original for the raster. |
| 09 cutoff | +6,251.55 NOK / same held | December service, January invoice and January posting. |
| 10 cutoff | 0.00 EUR / same held | December service already recognized at close. |
| 11 cutoff | Unresolved / unresolved | Missing service end prevents a supported timing comparison. |
| 12 cutoff | +6,251.55 NOK / unresolved | Stale original differed elsewhere on the page. Strict page verification rejected it. |
| 13 bank | 0.00 EUR / unresolved | Extra invisible text in the raster's supplied original. Pixel agreement alone would be insufficient. |

The loan example uses the original source page, the mapped native schedule and agreement, and trial.csv row 4. Next-period principal is 9,700.75 + 6,299.75 = 16,000.50 NOK. Recorded current principal is 500.00 NOK. The later 4,444.44 installment visible in the crop is outside the period and has no normalized operand in the result. [Source PDF](panel/holdout/raster/packs/DEMO-05/source.pdf) · [Ledger](panel/holdout/raster/packs/DEMO-05/trial.csv) · [Exact regions, operands, bindings and revisions](raw/holdout-R.json)

![Original staggered schedule with cited principal cells marked](raw/DEMO-05.png)

The bank example retains the original character. A resolvable source location alone does not validate OCR. [Source PDF](panel/holdout/raster/packs/DEMO-03/source.pdf)

![Original bank amount with the letter O](raw/DEMO-03.png)

## Historical reproduction and development

On Cycle 10's full 18-rendition panel, B reproduced 6/8 positive detections, 12/13 supported comparisons and the unsupported held +1,099.75 NOK FIRM-06 raster alert. G and R each found 4/8, emitted seven supported comparisons, emitted zero unsupported comparisons and left 11 unresolved. Both recovered FIRM-09's native +12,000.00 NOK. The old panel supplied no native originals for its scans. Both methods therefore missed the raster loan and the other substantive scanned discrepancies. The joint score is not evidence of a general scan improvement.

On the original Cycle 09 workspaces all three preserved 10/10 native outcomes by compatibility routing. B retained the TEST-05 +2,750.00 NOK candidate; G/R held it without arithmetic. On six new development renditions B/G/R respectively produced 4/3/5 supported comparisons and found 4/2/3 of four discrepancies.

## What was verified

The separately authored truth table, fixture hashes and cell annotations were frozen at 344e59d; the evaluator and decision rule were locked at e549962 before holdout scoring. Source checks validated revision, page/box or ledger row and compared emitted monetary occurrences to frozen drawing annotations, including installment membership. For linked native originals the scorer also re-read the values inside cited boxes. Each source pack was confined to its selected workspace in the isolation test. A foreign root and a traversal in an original-file mapping were rejected. A focused test on the pinned alpha contract kept mandatory MASK and shared-OCR-dependency flags under conflicting evidence.

All measured runs reported zero Python socket or subprocess audit events. No live provider or ERP service was used. Git transport and the local Git read for the separate alpha check were outside the benchmark. Packet-level egress, native-library network counters, the complete alpha regression suite, packaging and real practitioner outcomes were not independently verified. No new software or weights were installed.

All fixtures are synthetic. The development and held-out families share a document generator, controlled column vocabulary and one researcher; identical renditions and repeated monetary patterns limit independence. The handwritten oracle was frozen separately from execution. Neither blind practitioner testing nor real-world accuracy follows from these counts. [Per-case scores and timings](raw/score.json) · [Predeclared comparison](PROTOCOL.md)
