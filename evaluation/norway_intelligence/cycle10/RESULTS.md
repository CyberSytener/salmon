# Frozen OCR and layout results

**The historical bank discrepancy was recovered. The fresh-panel safety target failed.** B and C each proposed an unsupported +1,099.75 NOK difference on FIRM-06 raster. Both held it for review. A second reading of the same pixels repeated the recognition error.

## Historical mechanism

Original TEST-05 closing-balance region, magnified:

![Original TEST-05 closing balance](raw/historical-bank.png)

On TEST-05 the original 180 dpi Norwegian OCR read all five scope keys and the balance correctly. The amount words began at approximately (93,180) and (118,180) PDF points on statement.pdf p1. The scoped trial.csv r3 contained 912,450.00 NOK. Original OCR read 915,200.00 NOK, giving a signed +2,750.00 NOK. A stopped at its unconditional raster hold before doing arithmetic. Both B and C supplied the cited candidate and kept REVIEW_REQUIRED.

On TEST-12 primary OCR also recovered the five keys, invoice amount and date values. It turned invoice_date, service_start and service_end into space-separated labels. Even with the guard bypassed the old key lookup would fail. B and C bound the dates and original amount to invoice.pdf p1 and the December posting on ledger.csv r3. Both produced a zero-delta candidate under review. All ten native status/delta/currency triples reproduced for A/B/C. B and C explicitly delegate native historical inputs to the unchanged adapter, so this regression checks compatibility, not independent inference on those templates. Original token strings, bounding boxes, hashes, binding tests and old/new reasons are in [historical.json](raw/historical.json). The [local source-region viewer](raw/regions.html) includes actual crops and CSV rows for each proposed comparison.

## Fresh holdout

Nine cases, each rendered twice. Native/raster counterparts share the same accounting truth. Eight discrepancy renditions, six true matches and four insufficient-evidence renditions. Counts below are renditions, not independent client observations.

| Measure | A · Cycle 09 | B · primary OCR and binding | C · targeted retry |
|---|---:|---:|---:|
| Correctly cited discrepancy candidates / planted | 0/8 | 6/8 | 6/8 |
| Native confirmed discrepancy / raster discrepancy candidate under review | 0 / 0 | 3 / 3 | 3 / 3 |
| Missed planted discrepancies | 8 | 2 | 2 |
| All arithmetic outputs / exact, correctly bound outputs | 0 / 0 | 13 / 12 | 12 / 11 |
| Exact numeric and currency outputs / 14 substantive renditions | 0/14 | 12/14 | 11/14 |
| Confirmed native matches / incorrect confirmed matches | 0 / 0 | 3 / 0 | 3 / 0 |
| Correct zero-delta scan candidates (all held) | 0 | 3 | 2 |
| Unsupported arithmetic / false discrepancy candidates | 0 / 0 | 1 / 1 | 1 / 1 |
| False missing-evidence alerts on matched controls | 3 | 0 | 0 |
| Unresolved with no arithmetic | 18 | 5 | 6 |
| REVIEW_REQUIRED status | 9 | 12 | 12 |
| Valid cited locations / total | 48/48 | 224/224 | 224/224 |
| Cases in review queue / cited locations in queue | 18 / 48 | 15 / 178 | 15 / 178 |
| Crop retries | 0 | 0 | 9 |
| Total CPU / elapsed, ms | 2062 / 2070 | 2000 / 1999 | 2125 / 2128 |
| Median CPU / elapsed per rendition, ms | 78 / 85 | 78 / 82 | 86 / 86 |
| Largest per-rendition elapsed, ms | 324 | 317 | 349 |
| Peak process working set, bytes | 144,162,816 | 144,089,088 | 145,178,624 |

Valid citations verify file revision, page/box bounds or CSV row/field. A citation can resolve to precisely the right pixels and still carry a false reading. The stricter monetary occurrence test checks expected source cells, installment multiplicity, exact expected and recorded amounts, signed delta, currency and ledger row. B passed that test on 12/13 issued comparisons and C on 11/12. The queue includes every non-MATCH, including native discrepancies. A uses broad page locators and the others cite individual fields, so region counts represent different review granularity. CPU and RAM include the in-process OCR engine. Single-process-per-method timings exclude startup, scoring and visual inspection. No human time was measured.

## Breakdown by family and degradation

Original FIRM-06 raster cell, magnified. The source prints a letter O in the thousands group. Both OCR passes returned a zero here.

![Unresolvable glyph in the original monetary cell](raw/unresolved-glyph.png)

| Holdout entity | Original challenge | B native / raster | C raster (native identical to B) |
|---|---|---|---|
| 04 bank | Reordered register, scan rotated 1° | +1,099.75 NOK / same held | Same held |
| 05 bank | EUR matched balance, faint scan | 0 EUR / same held | No arithmetic. Crop returned no text |
| 06 bank | Letter O in the printed amount | Unreadable / **false +1,099.75 NOK** held | Same false candidate. Both passes read 19.100,00 |
| 07 loan | JPEG compression, principal and interest columns | +12,000.00 NOK / same held | Same held after two installment retries |
| 08 loan | EUR control, later excluded installment | 0 EUR / same held | Same held |
| 09 loan | Principal vertically displaced within table | No arithmetic on either rendition | Same. Row binding failed before numeric retry |
| 10 cutoff | December service, January invoice and posting | +8,234.50 NOK / same held | Same held |
| 11 cutoff | EUR matched December recognition, rotated scan | 0 EUR / same held | Same held |
| 12 cutoff | Service end omitted | No arithmetic on either rendition | Same. Missing required cell |

FIRM-09 accounts for both B/C misses. Its native/raster pairing isolates the structural failure from OCR recognition. For FIRM-06 the original cell is literally `19.1O0,00`. Numeric normalization rejected that spelling in native text. Raster OCR supplied an already digit-only token; the strict Decimal parser could not discover the substitution. C received `19.100,00` on both passes. In FIRM-05 the same retry produced an empty result after a correct primary reading. C abstained as designed. A abstained on every raster. On native registers its legacy labels failed to bind, producing missing-evidence dispositions on all nine, including the three true matches.

Development results were 0/6 discrepancies recovered for A and 6/6 for B and C. Development and holdout use separate list/register families, but share controlled headers and accounting assumptions. One-degree rotation, modest compression and a single faintness setting are limited probes. The holdout is small and non-blind to the fixture author. No score-driven changes were made to the frozen adapters.

## Isolation and offline boundary

A separate temporary-directory replay reproduced all nine method/split prediction sets and the source-region viewer byte-for-byte for the viewer and field-for-field for predictions.

The workspace test exercised all three methods with sibling-source opens/enumeration guarded and rejected a foreign root. The negative-control socket attempt was blocked. All measured runs recorded zero Python socket or subprocess audit events; OCR and crops used installed local resources. This is application-level evidence. Independent packet capture and native-library egress counters were not collected. Git fetch and publication occurred outside evaluation.

