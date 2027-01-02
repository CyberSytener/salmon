# Frozen results and local readiness report

The adaptation returned the expected substantive outcome on all ten native cases. Both scan cases went to review. The scan bank discrepancy was missed and the scan match required unnecessary review. No post-score changes to the classifier.

| Measure | Unlinked Cycle 08 baseline | Cycle 09 |
|---|---:|---:|
| Planted discrepancies detected | 0/4 | 3/4 |
| False gap alerts on true matches | 0/6 | 0/6 |
| Exact delta and currency on eligible cases | 0/10 | 8/10 |
| Correct substantive status, native / scan | 0/10 · 0/2 | 10/10 · 0/2 |
| Correct missing / conflict classification | 0/1 · 0/1 | 1/1 · 1/1 |
| Resolvable file hashes and page/row/field locations | 40/40 | 40/40 |
| Cases with all independently specified source locations | 12/12 | 12/12 |
| Review queue, cases / cited locations | 12 / 40 | 7 / 23 |
| Aggregate CPU / elapsed processing, ms | 406.25 / 444.90 | 421.88 / 421.68 |
| Median / largest per-case elapsed, ms | 11.65 / 178.15 | 11.33 / 179.48 |
| Peak Windows process working set, bytes | 106,471,424 | 106,573,824 |

Each method used one fresh process, one pass in a fixed order. Per-case processing includes reading sources and OCR, excludes startup, fixture validation, scoring and practitioner review. Native/OCR paths share libraries. Warm filesystem caches and Windows CPU timer granularity limit timing comparisons. Every machine run was under five minutes per bundle. Human verification time was unmeasured.

The baseline extracted 14 amount candidates and produced zero derived claims without an operand specification. Its four misses were TEST-01, 05, 06 and 09. The common intake harness supplied its source inventory and review disposition. Baseline citation coverage measures available evidence, not successful financial inference. Cycle 09 emitted eight numerical comparisons, all exact. Unresolved rows emitted no currency or delta.

## Local source-linked queue

Each row uses the client folder linked by its case ID. The original PDFs have one page. CSV row numbers include the header. Every case also cites the workflow field in its own scope.json. Full file-revision hashes and case timings are in [adapted.json](raw/adapted.json).

| Case | Outcome | Evidence and interpretation |
|---|---|---|
| [01](packs/TEST-01) | DISCREPANCY | [Statement p1](packs/TEST-01/statement.pdf) NOK 915,200.00 less [trial r3](packs/TEST-01/trial.csv) 912,450.00 gives **+2,750.00 NOK**. |
| [02](packs/TEST-02) | MATCH | [Statement p1](packs/TEST-02/statement.pdf) and its [identical copy p1](packs/TEST-02/copy.pdf) tie to [trial r3](packs/TEST-02/trial.csv). Delta 0.00 NOK. |
| [03](packs/TEST-03) | AMBIGUOUS | [Statement p1](packs/TEST-03/statement.pdf) and [revised p1](packs/TEST-03/revised.pdf) disagree by NOK 1.00. Confirm which version supports [trial r3](packs/TEST-03/trial.csv). |
| [04](packs/TEST-04) | MATCH | [Statement p1](packs/TEST-04/statement.pdf) ties to [trial r3](packs/TEST-04/trial.csv) at the 2025 close. Delta 0.00 EUR. |
| [05](packs/TEST-05) | REVIEW_REQUIRED | Verify [scanned statement p1](packs/TEST-05/statement.pdf) against [trial r3](packs/TEST-05/trial.csv). Frozen visual truth contains a +2,750.00 NOK discrepancy. |
| [06](packs/TEST-06) | DISCREPANCY | [Agreement p1](packs/TEST-06/agreement.pdf) identifies [schedule p1](packs/TEST-06/plan.pdf). Next-period principal totals 240,000.00 against zero on [trial r3](packs/TEST-06/trial.csv). Delta **+240,000.00 NOK**. |
| [07](packs/TEST-07) | MATCH | [Agreement p1](packs/TEST-07/agreement.pdf), [schedule p1](packs/TEST-07/plan.pdf) and [trial r3](packs/TEST-07/trial.csv) support 0.00 EUR difference. |
| [08](packs/TEST-08) | MISSING_EVIDENCE | [Agreement p1](packs/TEST-08/agreement.pdf) names P01. The scoped bundle contains [trial r3](packs/TEST-08/trial.csv) but lacks that schedule. Request it before comparing. |
| [09](packs/TEST-09) | DISCREPANCY | [Invoice p1](packs/TEST-09/invoice.pdf) dates the service to December and the invoice to January. [Ledger r3](packs/TEST-09/ledger.csv) records the expense in January. Potential cutoff difference **+85,000.00 NOK** under the fixture assumptions. Check for accruals and reversals before judgment. |
| [10](packs/TEST-10) | MATCH | [January invoice p1](packs/TEST-10/invoice.pdf) describes December service already recognized on [ledger r3](packs/TEST-10/ledger.csv). Delta 0.00 NOK. |
| [11](packs/TEST-11) | MATCH | [January invoice and service p1](packs/TEST-11/invoice.pdf) and [January posting r3](packs/TEST-11/ledger.csv) support 0.00 EUR at the preceding close. |
| [12](packs/TEST-12) | REVIEW_REQUIRED | Verify [scanned invoice p1](packs/TEST-12/invoice.pdf) against [ledger r3](packs/TEST-12/ledger.csv). Frozen visual truth is a match. |

Both local OCR passes returned text (121 and 201 characters). Neither authorized an automatic comparison. Character counts do not measure OCR accuracy. The false-gap target passed on six controls, including one unresolved scan. This sample cannot establish a population false-alert rate.

## Containment

The missing-schedule isolation test guarded filesystem reads while other clients' schedules were present. It passed, as did rejection of a foreign root and the socket guard self-test. Both benchmark processes recorded zero Python socket or subprocess attempts. Native OCR was in-process with preinstalled local language data. The environment restricted networking. No provider or local HTTP service was invoked. No OS-level packet capture or independent native-library byte counter was collected, so zero external bytes is not independently verified. Remote Git fetch and publication were outside the benchmark. The working paper and raw metrics contain only fictional identifiers and source locations.

