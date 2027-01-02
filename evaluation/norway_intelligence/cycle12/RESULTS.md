# Frozen results

The structural adapter recovered four supported bank differences of +1,920.50 NOK and four supported next-period loan differences of +9,000.50 NOK. Eight EUR matched controls produced exact zero deltas. All eight indeterminate cases remained unresolved. These are 24 synthetic bundles from eight layouts, using repeated monetary patterns, with one discrepancy, one match and one indeterminate per layout.

| Fresh panel | Cycle 11 native G | Global structural assignment |
|---|---:|---:|
| Supported comparisons / 16 resolvable | 0/16 | 16/16 |
| Correct discrepancy candidates / 8 planted | 0/8 | 8/8 |
| Missed discrepancies | 8 | 0 |
| Correct match candidates / 8 controls | 0/8 | 8/8 |
| Exact amount and currency / issued | 0/0 | 16/16 |
| Incorrect scoped row bindings / scoped row groups checked | 0/0 | 0/36 |
| Unsupported arithmetic / false discrepancy alerts / wrong match proposals | 0 / 0 / 0 | 0 / 0 / 0 |
| Unresolved cases | 24 | 8 |
| Valid file, page/region or row/field citations | 131/131 | 379/379 |
| Queued cases / queued citation records | 24 / 131 | 16 / 230 |
| Reviewer confirmations | 0 | 0 |
| Aggregate CPU / elapsed processing, ms | 234 / 233 | 313 / 323 |
| Median CPU / elapsed per bundle, ms | 15.6 / 8.9 | 15.6 / 14.6 |
| Peak Windows process working set, bytes | 58,003,456 | 58,138,624 |

The eight native matches left the exception queue. Discrepancy candidates and holds stayed queued. Each cited field is counted, including shared currency referenced across rows. Fewer cases came with more citation records; actual review time was unmeasured. Timing uses a fresh process per method, a fixed case order, and excludes startup, scoring and human review. Windows CPU timer granularity limits per-case comparisons.

## Family outcomes

Each layout's positive and matched control was supported by the structural adapter. G abstained on all three variants of every layout. Its fresh failures concentrated in row-band limits, unsupported multi-page input and repeated header identification. The baseline's zero is specific to this stress panel.

| Domain and family | Cases | Indeterminate result |
|---|---|---|
| Bank advice · staggered closing balance | SYN-01–03 | Statement currency differs from scope |
| Bank register · merged currency | SYN-04–06 | Competing monetary occurrences under an interrupted horizontal boundary |
| Bank folio · page continuation | SYN-07–09 | Competing revisions, no authority to select one |
| Bank summary · wrapped reference | SYN-10–12 | Statement period differs from scope |
| Loan coupon · staggered principal | SYN-13–15 | Competing principal readings without a complete cover |
| Loan calendar · merged currency | SYN-16–18 | Required installment cell absent |
| Loan folio · multi-page, repeated header | SYN-19–21 | Second page has a different reporting period |
| Loan advice · wrap and repeated header | SYN-22–24 | Competing schedule revisions |

Three failed column assignments had zero complete covers: the two competing-row cases and the missing principal. The stored trace reports incomplete cover for all three. Their printed causes differ. Across all cases the graph trace contained 175 columns with one complete assignment and three with none; none had two complete assignments. A separate development invariant exercises a real two-solution graph. The holdout demonstrates conservative abstention on the two printed ambiguous layouts, not successful diagnosis of their precise ambiguity. The historical exact midpoint in Cycle 11 DEMO-07 remained unresolved.

## Occurrence-level evidence

In SYN-19 the selected principal cells are on schedule.pdf page 2 at approximately (429.5, 190.4) and (429.5, 217.4) PDF points. They contain 5,800.25 and 3,700.25 NOK. The later installment repeats 5,800.25, and a distractor row has the same value. Neither is an operand. The linked agreement identifies the plan, and trial.csv row 3 records 500.00 NOK. The signed difference is 9,500.50 − 500.00 = **+9,000.50 NOK**. The scorer compares file, page, column, raw string, drawing position and row membership before crediting the result. [Schedule](panel/packs/SYN-19/schedule.pdf) · [Agreement](panel/packs/SYN-19/agreement.pdf) · [Trial balance](panel/packs/SYN-19/trial.csv) · [Predictions, evidence hashes, boxes and assignment traces](raw/holdout-global.json)

Drawing anchors came from the separate ReportLab fixture writer, and expected accounting outcomes were frozen in a separate truth file. The parser uses neither. One researcher authored the material, and the eight layouts share generator machinery; they are independent of the development PDF writer, not eight independent accounting vendors. All fresh monetary results used exact Decimal arithmetic. Source revisions and positions are traceable across the 36 emitted scoped row groups, including partial evidence on held cases. Human/workspace authorization, real issuer authenticity and general financial accuracy were not evaluated.

## Regression, isolation and reproducibility

All 38 historical native inputs had identical candidate, status, expected amount, recorded amount, currency, delta and citations under the two methods. This preserved 31 supported results and seven unresolved outcomes via compatibility routing. Thirty-five signatures were also compared directly with previously published Cycle 11 outputs. The remaining three were Cycle 10 development inputs rerun through G. The historical staggered native loan FIRM-09 retained +12,000.00 NOK. The historical midpoint remained held.

The development guard rejected foreign workspaces and prevented sibling or truth-file reads. A negative-control socket attempt was blocked. Both measured holdout runs recorded zero Python socket or subprocess events. The pinned alpha contract regression retained mandatory MASK and shared-OCR dependency flags under conflict. No packet-level measurement, independent native-library egress counter, full product regression or release certification was performed. Source control and public method-documentation access occurred outside evaluation.

The fixture/truth checkpoint is c6a8cc815f6631aa0b0dd606e00912fdce91e499 and the evaluator lock is 7c9c5435790d2e4abb924cfc54beca8314c2fa34. A separate local replay reproduced predictions, region citations and graph traces in all six split/method combinations. [Sanitized score and case outcomes](raw/score.json) · [Decision](DECISION.md)
