# SAAP Cycle 03 Integration Architecture

Implementation: [`outputs/redactor/saap_hooks.py`](../../outputs/redactor/saap_hooks.py) and [`outputs/redactor/perf_metrics.py`](../../outputs/redactor/perf_metrics.py).

## Execution Modes (`HookMode`)
1. **`DISABLED`** *(default for all 5 hooks)* — handler is not invoked; zero runtime overhead.
2. **`SHADOW`** — handler receives an isolated `deepcopy` of inputs; only numeric delta metrics and error codes (if any) are recorded; **production output is returned unchanged**.
3. **`REVIEW_ONLY`** — only additive findings are accepted, forcibly tagged `reviewOnly=True`, `mandatory=False`, `uiState="REVIEW_REQUIRED"`; any attempt to delete or weaken existing masks is ignored.
4. **`ENABLED`** — requires explicit `review_approved=True` at registration time; preserves all `mandatory=True` findings and blocks silent candidate drops (`HOOK_DROP_BLOCKED` → `REVIEW_REQUIRED`).

## Hook Slots
- `targeted_ocr_recovery`
- `address_detection`
- `evidence_arbitration`
- `mask_geometry_refinement`
- `performance_instrumentation`

## Local Performance Diagnostics
`GET /api/metrics/perf` exposes numeric aggregates only (`load`, `dispatcher`, `perf`: `pdf_parsing`, `ocr_primary`, `ocr_recovery`, `structural_analysis`, `rule_detection`, `dictionary_matching`, `pack_detection`, `model_inference`, `arbitration`, `export`, `verification`, `peakRssMiB`). There is no remote telemetry and no PII is recorded.
