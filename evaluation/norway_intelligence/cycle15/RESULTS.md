# Frozen results

Fixture and protocol checkpoint `aab2364`; implementation/scoring checkpoint `3758cb6`. All 16 fictional packets used the same bounded shape family. Expected outcomes were written separately from the generator and did not call the adapter. One author created both. The common structure exercises semantic controls, without establishing general SAF-T conformance.

| Method | Exact outcomes / 16 | Correctly supported | Invalid admissions (all MATCH) | Holds | CPU ms | Peak working set MB |
|---|---:|---:|---:|---:|---:|---:|
| Frozen Cycle 14 numerical adapter | 12 | 4 | 4 | 8 | 109.4 | 65.9 |
| Cycle 14 plus its published pair-membership check | 14 | 4 | 2 | 10 | 78.1 | 69.4 |
| Cycle 15 | 16 | 4 | 0 | 12 | 78.1 | 69.9 |

The numerical adapter accepted an incorrect category/code combination, an unknown code, two valid pairs exchanged between accounts, and an otherwise balanced 1.30 document for 2027. The published membership check caught the first two. The corrected gate caught all four and preserved the two exact matches and two eligible discrepancies. F03 supplied two identical revisions and produced one zero difference. F08 supplied conflicting revisions and produced no amount. No false discrepancy alerts, unsupported arithmetic, duplicate counts or human-confirmed matches in the corrected output.

The eligible discrepancies were **+13.47 NOK** and **−7.03 NOK**, ledger closing balance minus statement balance. Discrepancy recall was **2/2 eligible** and **2/3 planted**. Both 1.40 documents passed their own XSD; F13's NOK 13.47 gap remained unresolved. Other holds covered missing master data, a mismatched period, a balanced journal with an unbound account, a missing external control mapping and an unknown version. Twelve packets would require review or additional evidence before comparison.

The scorer resolved **417/417** emitted Cycle 15 XML field locations across admitted and held packets, checking unique XPath, original text and document revision. It also resolved the cited commercial-list rows and verified the hashes of the statement and scope for every supported comparison. The peer was a single explicit CSV row. Its source is independent of the ledger within the fictional packet. A copied ledger is duplicate evidence. The four supported values, dates, identifiers, journal totals and peer records are in [raw/metrics.json](raw/metrics.json).

The official commercial list contains 532 distinct pairs in the pinned snapshot. Bank deposits 1920 and long-term bank debt 2220 occur under different categories. The supplied chart maps local IDs B-17 and L-04 independently to these pairs. The official source repository contains year-labelled 2024 and 2025–2026 directories, plus older undated lists. A 2027 list or an official extension of the 2026 list was not verified. [Pinned official snapshot](https://github.com/Skatteetaten/saf-t/tree/e254335340e5ece4626502a2276425be54edf69e).

Measurement used one Windows process with shared imports and caches. CPU covers prediction calls; peak memory is cumulative. Schema preparation, scoring and historical replay are outside the timed calls. Zero Python socket or subprocess events during the local comparison. No packet capture. The results give no estimate of human time savings.

Historical replay reproduced 38 previous findings and 24 Cycle 12 panel findings, both Cycle 13 methods' 24 predictions, all four Cycle 14 development/holdout prediction files and its final admission report. All eight historical SAF-T packets remained held under the new gate. The pinned alpha retained mandatory MASK and shared OCR dependency flags. As in Cycle 14, the historical XML subprocesses printed an unattributed shutdown diagnostic; both exited successfully and all comparison assertions passed.
