# SAAP handoff for Gemini · 30 December 2026

**Research only. Keep all five hooks DISABLED. No production candidate, merge or deployment.** This parentless snapshot contains the 123 files added under evaluation by Cycles 01–03. The commit IDs below identify the original local history. Retrieve the work from this branch, since the research commits are not its ancestors.

| Reference | Commit |
|---|---|
| Base main | 39b812ceb52257125ff63148d253d678913b20af |
| Cycle 01 | b7b4e389b59020d7de52f56a32a1ad51fe9b993e |
| Cycle 02 | fd21d5fa0a3c3c91903f0e5f22d349fc9dca5d49 |
| Cycle 03 roster | 4d4203307bf612a4949f3d2c5e9ecfad598c6987 |
| Methods frozen | b22848e326d32ed4f2f3d46251e98f88b29b32f6 |
| research/adaptive-algorithm-portfolio, Cycle 03 | f3cd5269171c7c5022e4e2b6ee0be49abee9269c |
| [feat/nda-privacy-gateway](https://github.com/CyberSytener/salmon/tree/2f76725e5faaa4e6a1cf26f021afe9a483e61e94) | 2f76725e5faaa4e6a1cf26f021afe9a483e61e94 |

## What the measurements support

* [01](evaluation/algorithm_selection/REPORT.md) · [table](evaluation/algorithm_selection/results.csv). Development replay on 1,000 documents, 2,786 targets. B cascade missed 14 with 107 extra masks and F1 96.35%. C union missed 4 with 327 extras. D–G all cost more field requests than B and lost F1. Inconclusive for speed or transfer.
* [02](evaluation/algorithm_selection/cycle_02/CYCLE_02_REPORT.md). A2 retained 4 misses and reduced C's extras to 98 on the same data. All four misses were addresses absent from both proposal sets. Label veto failed negative controls. O9 covered 28/28 on related IRS rasters while collateral dark pixels rose from 3,222 to 39,304. Stop C5, stacking and automatic veto. [No independent holdout](evaluation/algorithm_selection/cycle_02/HOLDOUT_MANIFEST.json). [633 overlapping occurrences](evaluation/algorithm_selection/cycle_03/LEAKAGE_REPORT.md) represented five strings across 358 documents. On the remaining 642 the new rule's miss advantage over B disappeared.
* [03](evaluation/algorithm_selection/cycle_03/CYCLE_03_REPORT.md) · [table](evaluation/algorithm_selection/cycle_03/comparison.csv). Sealed once, now spent. 349 English public layouts, five publishers, 15 series, 1,745 synthetic insertions in US/UK forms. P3 recovered 698 addresses in two formats, added 15 off-target masks and still missed all 349 names on CPU. Separate development recovery was 4/4 old addresses. Raster recovery gained 1/50 at 240 dpi, about 120 ms extra median. GPU subset of ten native pages did not replicate A2 savings. MG6 with known blanks on 20 pages reduced lost dark pixels from 95,734 to 7,735 at six misses. Overflow stress left 122 pixels exposed without warning. No accepted utility threshold or automatic shrinking. P6 remains research only.

[Data card](evaluation/algorithm_selection/cycle_03/DATASET_CARD.md) · [rights and exclusions](evaluation/algorithm_selection/cycle_03/SOURCE_REGISTRY.md) · [sealed IDs](evaluation/algorithm_selection/cycle_03/seal.json) · [schemas and CLI](evaluation/salmon_benchmark). Derived rasters share original IDs. Extra masks are a proxy, since printed contacts may merit protection. No independently validated Norwegian customer sample, no human-time conclusion, no guarantee against pretraining overlap.

## Compatibility at the pinned Gemini revision

[Evidence 1.0](https://github.com/CyberSytener/salmon/blob/2f76725e5faaa4e6a1cf26f021afe9a483e61e94/outputs/redactor/evidence_contract.py) separates Evidence, MaskDecision, UserResolution and VerificationRecord. Convert research records explicitly. Preserve stable IDs, detector/version, source, page, normalized box or span, and shared dependency_group per OCR pass. Leave confidence_calibrated unset without calibration. Preserve mandatory MASK, route nonmandatory conflicts to review, never suppress by label. Use opaque IDs and allowlisted codes in to_safe_log and to_ui_meta. No document text, paths or values in telemetry.

[Registry](https://github.com/CyberSytener/salmon/blob/2f76725e5faaa4e6a1cf26f021afe9a483e61e94/outputs/redactor/saap_hooks.py) · [server](https://github.com/CyberSytener/salmon/blob/2f76725e5faaa4e6a1cf26f021afe9a483e61e94/outputs/redactor/server.py#L606-L610) · [research decisions](evaluation/algorithm_selection/cycle_03/DECISION.md). Readiness describes possible future review. No handlers installed. The offline preview tuple is not a registry return type.

| Hook | Readiness and remaining work |
|---|---|
| address_detection | SHADOW_READY. Server calls findings hook. Convert proposals to list of finding dicts preserving baseline. Context carries page, ocrUsed and categories only. Line geometry is missing. |
| evidence_arbitration | SHADOW_READY for observation. Same findings/context input. Map hints to review metadata. PUBLIC_HINT cannot authorize IGNORE. Field inputs need an adapter. |
| targeted_ocr_recovery | REVIEW_READY for additive 240 dpi pilot only. Registry accepts context, expects Evidence-like results with ocr:recovery:240. No server call found. Enforce additive review in adapter since recovery passes through non-shadow results. |
| mask_geometry_refinement | RESEARCH_ONLY. No server call found. Known-blank alignment, overflow and pixel safety remain blockers. |
| performance_instrumentation | Numeric stage timings and peak RSS via PERF_TRACKER. No registry call found in server. Offline review_timer measures only duration and correction count. |

SHADOW discards proposed changes. Findings REVIEW_ONLY appends review items. ENABLED requires approval. Before any promotion test same-box mandatory preservation explicitly, since the enabled guard checks page and box membership only.

[PDF verifier](https://github.com/CyberSytener/salmon/blob/2f76725e5faaa4e6a1cf26f021afe9a483e61e94/outputs/redactor/pdf_verify.py) is called during export. Supply output bytes, expected page count and zero-based page map of normalized (box, polygon) pairs. It checks PDF structure, absence of text, attachments, metadata and interactive content, one upright page raster and exact black mask cores in extracted pixels. Keep native checks separate from font-dependent clip rendering. Score missed targets and collateral ink independently. Passing supplied masks cannot establish detection recall. Historical Cycle 03 scores used their own evaluator. Generic CLI uses 95% single-box area coverage.

## Reproduction

Windows PowerShell, Python 3.12, jsonschema. From this snapshot alone, smoke-test the synthetic fixture.

~~~powershell
python -B -m unittest evaluation.salmon_benchmark.test_benchmark
foreach ($action in 'validate','inspect','run','compare','report') {
    python -B -m evaluation.salmon_benchmark $action
    if ($LASTEXITCODE) { throw $action }
}
~~~

For cycle tests use an empty scratch directory alongside the authorized local small-qwen cache. From the snapshot root export the pinned base from the same remote into scratch, without switching branches. Requires the dependencies in [01 instructions](evaluation/algorithm_selection/README.md), including OCR data. Cycle 02 test_fold_disjoint reads the private development cache.

~~~powershell
git fetch --no-tags origin main
$base = '39b812ceb52257125ff63148d253d678913b20af'
$dest = New-Item -ItemType Directory -Path ../saap-replay -ErrorAction Stop
git archive --format=zip -o "$dest/base.zip" $base evaluation outputs/redactor work/tessdata
python -m zipfile -e "$dest/base.zip" "$dest"
Copy-Item evaluation/algorithm_selection,evaluation/salmon_benchmark "$dest/evaluation" -Recurse
Set-Location "$dest/evaluation/algorithm_selection"
python -B -m unittest test_saap
Set-Location cycle_02
python -B -m unittest metric_tests test_evidence test_acquire test_controller
Set-Location ../cycle_03
python -B -m unittest test_cycle
~~~

For actual experiments follow the command blocks in 01 instructions and the linked 02 and 03 reports in disposable copies. Preserve original results. Full replay requires authorized local caches, forms, OCR, CUDA and adapters. Cycle 03 restore.py pins original hashes and may fetch public forms. Changed bytes invalidate reconstruction. Use a separate output-free copy as specified in the report. Never reseal the spent set for a new decision.

Handoff checks passed with local dependencies (6 benchmark, 9/11/6 cycle tests, all five CLI modes). Gemini smoke checks in isolation preserved mandatory MASK on category conflict, accepted a black test rectangle and rejected an uncovered one. No full CI, GPU rerun or new benchmark claimed.

## Next experiment · independent Norwegian benchmark

1. Freeze a fresh permission-reviewed nb/nn corpus with new layout families and value families, realistic fictional values, public negatives, multiline addresses, names, scans, photos, invoices and mixed PDFs. Independently adjudicate actions. Keep suppliers, sources, template derivatives, translations and near duplicates disjoint across development and sealed test. Check training overlap and record unknowns.
2. Freeze manifest digest, model and adapter hashes, quantization, prompts, decoding, budgets, OCR, policy, hardware, seeds and stopping rules before unblinding. Compare rules alone, real offline 0.6B, 1.7B and 4B runs with identical rules and inputs, plus a separately labelled hybrid cascade. No cached substitutes. Record any unavailable model as missing.
3. Isolate detector processes from annotations and scoring. Provide only opaque IDs, document content and identical permitted extracted inputs. Never supply gold values, target lists, labels, boxes, expected counts or answer-derived filenames. Seal prediction hashes before the separate scorer reads gold. Verify predictions are independent of a shuffled scoring sidecar.
4. Randomize paired run order and separate cold and warm runs. Report critical FN, new misses, extra masks, typed F1, zero-miss pages, reviewer effort, overflow, native PDF verification failures, lost ink, p50/p95, RAM and VRAM by language and modality with family-cluster intervals. Require review of any new critical miss or verification failure. No automatic promotion.

## Publication scope

Pattern and file-type review covered the 44-commit research ancestry, including earlier revisions. Legacy binary and LFS contents have no blanket clearance. The isolated export omits parent history, weights, original documents, filled forms, raw annotations, private caches and production files. Included source locators, hashes, slot geometry and synthetic fixtures convey no right to redistribute underlying assets. No new license granted.
