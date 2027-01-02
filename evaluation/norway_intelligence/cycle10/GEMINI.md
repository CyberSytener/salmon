# Gemini handoff

**Decision: REJECT A, B and C for the complete frozen objective.** Freeze 0cb7e7d. Evaluator locked at 1811846 before holdout. Historical TEST-05 OCR got the bank amount and keys right; policy blocked arithmetic. B/C recover +2,750.00 NOK with source evidence under review. TEST-12 also needed OCR label normalization. All ten native regressions preserved via legacy compatibility routing.

Fresh holdout: nine native/raster pairs. B/C each found 6/8 discrepancies and missed the two staggered loan renditions. No incorrectly confirmed matches. Both produced one unsupported held bank alert because O became 0; the same-engine crop repeated it. C additionally abstained on a faint matched balance. This fails the zero-unsupported-arithmetic gate. No human time or packet-level egress measurement. See RESULTS.md, raw/score.json and the self-contained raw/regions.html evidence viewer. Research only; no production or policy changes.

