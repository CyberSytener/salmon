# Financial evidence results

## Fresh panel

32 synthetic snippets, 29 confidential source amounts, five derived amounts and six independently selected public occurrences. Every arm completed all 32. No provider was invoked.

| Arm | Private exact / full | Partial only | No coverage | Private misses including partial | Derived exact / pending | Public exact / full | Public open on unheld requests |
|---|---:|---:|---:|---:|---:|---:|---:|
| A product | 3 / 4 | 3 | 22 | 25 | 0 / 0 | 0 / 1 | 5 |
| B + currency normalization | 10 / 10 | 3 | 16 | 19 | 0 / 0 | 1 / 1 | 5 |
| C + context and provenance | 28 / 28 | 0 | 1 | 1 | 5 / 5 | 6 / 6 | 0 |
| D + local permissions | 28 / 28 | 0 | 1 | 1 | 5 / 5 | 6 / 6 | 3 |

Full means a single original-text interval contains the entire numeric span. Exact requires the same boundaries. A includes only actual substitutions. B–D include additional candidate intervals even on held documents. Combined source, derived and public exact counts are 3, 11, 39 and 39 out of 40. Currency-inclusive masks can provide full coverage without exact numeric boundaries. These are detection figures, not anonymization rates.

| Arm | Additional decisions / line groups | Held / 32 | Unheld with private source amounts lacking full masks, in occurrences | Unresolved derived values without a hold | Processing failures |
|---|---:|---:|---:|---:|---:|
| A | 0 / 0 | 0 | 25 | 5 | 0 |
| B | 6 / 6 | 6 | 19 | 5 | 0 |
| C | 34 / 34 | 25 | 1 | 0 | 0 |
| D | 29 / 29 | 22 | 1 | 0 | 0 |

A and B left five selected public occurrences untouched without validating field grants. C held all five. D honored five matching selections, with three surviving the request hold. A product lock prevented the sixth keep. No held snippet earned utility credit. No output was released. No pending region fell wholly outside a labeled financial span. The four numeric controls added no review. No human-effort estimate follows from this panel.

All nine product substitution regions remained intact per arm, including the explicit email control. This count includes discretionary masks. The harness treats every baseline substitution as locked. No broader mandatory-rule coverage claim is implied. No new private KEEP occurred. The unheld miss in case 15 remains a blocker.

## Historical replay and provenance

Both adapters reproduced the same results on the original local Cycle 07 bodies. With masking on, currency normalization recovered the NBSP balance and tab-separated salary. The bare table balance required context. Together these gave 3/3 exact spans. With masking off, each invoice body contained the amount once in retrieved evidence and five more times in calculated text. Currency normalization found 1/5 copies and contextual evidence found 5/5. The invoice value was absent in the corresponding masked bodies.

[Product computation](https://github.com/CyberSytener/salmon/blob/56be41b362887000ec59b48e41a472998fa1bdb2/outputs/redactor/nda_gateway.py#L1752-L1910) aggregates by currency and subtracts linked payments. A positive remaining amount past its due date contributes to overdue figures. In the single unpaid invoice fixture, invoice total, unpaid total, overdue total, overdue detail and original invoice amount all equal the retrieved source. The replay binds those five known positions to the one excerpt under those assumptions. It cannot infer arbitrary lineage from repeated numbers. The excerpt is a distinct exposure path.

For fresh cases, supplied structural references identify operands by document revision, line and offset. Decimal verification found three consistent results, a mismatch in case 25 and a missing operand in case 26. All five outputs retained review, including the consistent three. A missing operand is recorded explicitly. Each link preserves available source facts and evidence status. The prototype assumes compatible units in fresh calculation traces and cannot attest source authenticity.

A separate structured test returned a review signal for the exact NOK 240,000 less NOK 190,000 relation. Changing currency, period, scope, exactness, contribution identity or component count suppressed unique inference. This narrow control uses explicit facts and no free-text relation extraction.

## CPU and memory

| Arm | Process CPU ms p50 / p95 | Wall ms p50 / p95 | Peak working set MiB |
|---|---:|---:|---:|
| A | 0.1025 / 0.1465 | 0.1049 / 0.1523 | 90.17 |
| B | 0.1172 / 0.1660 | 0.1218 / 0.1659 | 89.84 |
| C | 0.1367 / 0.2051 | 0.1351 / 0.2088 | 90.35 |
| D | 0.1367 / 0.2095 | 0.1369 / 0.2087 | 90.42 |

Each arm ran in a separate Windows process. Each case used a fresh workspace, then two warm calls and a batch of 1,600 repeated calls with populated aliases. Linear percentiles over 32 per-case means include product replacements and research decision processing. D's median CPU difference from A was 0.0342 ms. Differences include measurement noise. Peaks include Python and Gateway imports. Excludes initialization, ledger construction, model, retrieval, transport and real review.

**Scoring correction.** The initial digit-based scorer included the zero in OCR currency N0K. The final scorer excludes the currency token in accordance with the protocol. The first 40-call timing batches also rounded CPU medians to zero. Only the scorer and batch length changed after initial measurement. The detector and cases remained frozen.
