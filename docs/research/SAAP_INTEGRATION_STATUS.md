# SAAP Integration Status & Release Safety Audit

**Date:** December 30, 2026  
**Product branch baseline (`origin/feat/nda-privacy-gateway`):** `2f76725e5faaa4e6a1cf26f021afe9a483e61e94` (includes `origin/main` @ `39b812ceb52257125ff63148d253d678913b20af` via `22a032d`).  
**Codex SAAP research snapshot (`origin/handoff/saap-cycles-01-03`):** `62752001e86fa4d70c68979561d22faaba2ece1c` (isolated parentless commit, 123 files under `evaluation/algorithm_selection/**` and `evaluation/salmon_benchmark/**`).  
**Stabilization integration branch:** `integration/saap-release-safety` (`main` untouched and unmerged).

---

## 1. Evidence Provenance: Directly Verified vs Reported External Codex Artifacts

### 1.1. Directly Verified in Git and/or by Executing Tests in This Environment
1. **Product branch `origin/feat/nda-privacy-gateway` (`2f76725e5faaa4e6a1cf26f021afe9a483e61e94`):**
   - `outputs/redactor/{evidence_contract.py, saap_hooks.py, pdf_verify.py, salmon_packs.py, einvoice.py, nda_gateway.py, salmon_cli.py, server.py, hub.py, verify*.py}`.
   - `evaluation/{run_ci.py, gateway_leakage_bench.py, pilot_e2e_bench.py}` and `tools/license_audit.py`.
2. **Published Codex snapshot `origin/handoff/saap-cycles-01-03` (`62752001e86fa4d70c68979561d22faaba2ece1c`):**
   - Directly inspected and cross-checked all reports, decision records, tables, and JSON artifacts across Cycles 01–03:
     - Cycle 01: [`evaluation/algorithm_selection/REPORT.md`](../../evaluation/algorithm_selection/REPORT.md), [`DECISION.md`](../../evaluation/algorithm_selection/DECISION.md), `results.csv`, `results.json`, `pdf.json`, `challenge.json`.
     - Cycle 02: [`evaluation/algorithm_selection/cycle_02/CYCLE_02_REPORT.md`](../../evaluation/algorithm_selection/cycle_02/CYCLE_02_REPORT.md), [`DECISION.md`](../../evaluation/algorithm_selection/cycle_02/DECISION.md), `HOLDOUT_MANIFEST.json`, `comparison.csv`, `summary.json`, `arbitration.json`, `cpu.json`, `gpu.json`, `live.json`.
     - Cycle 03: [`evaluation/algorithm_selection/cycle_03/CYCLE_03_REPORT.md`](../../evaluation/algorithm_selection/cycle_03/CYCLE_03_REPORT.md), [`DECISION.md`](../../evaluation/algorithm_selection/cycle_03/DECISION.md), [`PRODUCTION_READINESS.md`](../../evaluation/algorithm_selection/cycle_03/PRODUCTION_READINESS.md), [`LEAKAGE_REPORT.md`](../../evaluation/algorithm_selection/cycle_03/LEAKAGE_REPORT.md), `comparison.csv`, `seal.json`, `summary.json`, `review_adapter.py`, `shadow.py`, `review_timer.py`.
     - Benchmark schemas and CLI: [`evaluation/salmon_benchmark/`](../../evaluation/salmon_benchmark/) (`schemas.py`, `core.py`, `*.schema.json`).
   - **Direct SAAP test execution in the isolated environment:**
     - `evaluation.salmon_benchmark.test_benchmark`: **6/6 PASS**; all 5 CLI commands (`validate`, `inspect`, `run`, `compare`, `report`) — **PASS**.
     - `evaluation/algorithm_selection/test_saap.py`: **9/9 PASS**.
     - `evaluation/algorithm_selection/cycle_02` (`metric_tests`, `test_evidence`, `test_acquire`, `test_controller`): **10/11 PASS** (`test_fold_disjoint` requires the private `../small-qwen/parsed.json` cache excluded from the snapshot, as noted in the handoff README).
     - `evaluation/algorithm_selection/cycle_03/test_cycle.py`: **6/6 PASS**.

### 1.2. Not Published in Git (Reported External Local Artifacts from Codex)
Because `62752001e86fa4d70c68979561d22faaba2ece1c` was published as an isolated parentless snapshot without parent history or binary caches:
- Original local commits on `research/adaptive-algorithm-portfolio` (`b7b4e389b59020d7de52f56a32a1ad51fe9b993e`, `fd21d5fa0a3c3c91903f0e5f22d349fc9dca5d49`, `4d4203307bf612a4949f3d2c5e9ecfad598c6987`, `b22848e326d32ed4f2f3d46251e98f88b29b32f6`, `f3cd5269171c7c5022e4e2b6ee0be49abee9269c`) are **not present in the Git object graph** and are referenced solely from Codex's handoff revision table.
- Private `small-qwen/parsed.json` cache, local `0.6B` / `1.7B` LoRA adapters, downloaded US/UK public PDF blanks for `restore.py`, and the `training-cuda` (RTX 4060) environment are **not committed**; GPU timings and 349-form scores were audited from the committed JSON/CSV logs rather than re-executed on a GPU in this Linux VM.

---

## 2. Verified SAAP Results Summary & Applicability Boundaries

| Finding | Verified Git Artifact | Status & Interpretation Boundary |
|---|---|---|
| **Cycle 01 (dev replay, 1,000 docs / 2,786 targets):** cascade `B` — 14 FN / 107 FP (`F1 96.35%`); union `C` — 4 FN / 327 FP; routers `D–G` trailed `B` on F1 and query count | `evaluation/algorithm_selection/REPORT.md`, `results.csv` (`6275200`) | **Artifact-verified; decision `INCONCLUSIVE`** (no independent holdout; ≥ 20% speedup and 5% budget unverified) |
| **Cycle 02 (arbitration `A2` & controller `C5`):** `A2` yielded 4 FN / 98 FP on dev, but 633 occurrences (5 strings across 358 docs) overlapped training data; on the remaining 642 docs the FN gain over `B` vanished. `C5` produced 327 FP and `44.1%` REVIEW | `cycle_02/CYCLE_02_REPORT.md`, `cycle_02/DECISION.md`, `cycle_03/LEAKAGE_REPORT.md` (`6275200`) | **Artifact-verified; `C5` and single-label veto rejected (`NO GO`)** |
| **Cycle 03 (single-use unsealed set: 349 US/UK English public forms, 15 series, 1,745 synthetic insertions):** `P3` recovered 698/698 two-format addresses (+15 off-target masks), while CPU rules missed all 349 names (`0/349` zero-miss pages) | `cycle_03/CYCLE_03_REPORT.md`, `cycle_03/comparison.csv`, `seal.json` (`6275200`) | **Artifact-verified; holdout `SPENT`**. Applies only to 2 synthetic address formats on English forms, not Norwegian documents |
| **Cycle 03 Targeted OCR (`P2`, 240 dpi):** recovered 1/50 targets across 10 rasters at +120 ms median overhead; 300 dpi added zero further recall | `cycle_03/CYCLE_03_REPORT.md`, `TARGETED_OCR.md` (`6275200`) | **Artifact-verified; `REVIEW_READY` for opt-in additive pilot only** |
| **Cycle 03 Mask Geometry (`MG6` with known blank template, 20 pages):** reduced non-target dark-pixel loss from 95,734 to 7,735 at identical 6 FN, but field-overflow stress tests left **122 pixels exposed without warning** | `cycle_03/CYCLE_03_REPORT.md`, `MASK_REFINEMENT.md`, `stress.json` (`6275200`) | **Artifact-verified; `RESEARCH_ONLY`** (automatic mask shrinking prohibited) |
| **Cycle 03 GPU subsample (10 native pages):** `EA1`/`EA2` and `P6` (5 FN, 80 off-target masks, `F1 51.43%`) failed to reproduce `A2` mask-reduction gains over `P1` (6 FN, 77 off-target) | `cycle_03/CYCLE_03_REPORT.md`, `gpu_holdout.json` (`6275200`) | **Verified via committed JSON log (not re-run on GPU locally); `P6` = `NO GO`, `EA` = `SHADOW` only** |
| **CI Pipeline & Isolation Gates (`gateway_leakage_bench.py` 1,050 probes; `pilot_e2e_bench.py` 1,000 docs):** `0` prohibited and `0` cross-tenant disclosures, `Decimal` 28/28 | Direct execution in Linux CI (`integration/saap-release-safety`) | **Execution-verified; class `mock_pipeline_gate`** (`measuresDetectionRecall=False` — validates isolation, RBAC, payload inspection, and decimal math rather than live LLM recall) |
| **Unassisted Detection Quality (`detection_quality_bench.py`):** 100% coverage of structured IDs, contacts, and spatial fields on vector and scanned pages without gold hints; unlabelled free-text names/addresses without a live LLM are explicitly scored as misses | Direct execution in Linux CI (`integration/saap-release-safety`) | **Execution-verified; class `detection_quality_unassisted`** (`mockModelUsed=False`, predictions SHA-256 sealed prior to reading gold sidecar) |

---

## 3. Contract Compatibility Audit (`feat/nda-privacy-gateway` ↔ `handoff/saap-cycles-01-03`)

1. **`evidence_contract.py` (Evidence 1.0) ↔ SAAP Cycle 03:**
   - Entity separation (`Evidence`, `MaskDecision`, `UserResolution`, `VerificationRecord`), `confidence_calibrated=None`, shared OCR `dependency_group` tagging, and PII-free logging (`to_safe_log()`) are fully aligned.
   - Cycle 03 research prototypes (`review_adapter.preview` returning `(existing, optional, hints, review_flag)`) **do not directly match** `saap_hooks.REGISTRY` handler signatures (`dict -> list[dict]`) and require an explicit adapter before any future wiring. Currently no handlers are registered and all 5 hook slots default to `HookMode.DISABLED`.
2. **Closed safety gap in `saap_hooks.py`:**
   - During handoff review, `ENABLED` mode checked only whether `(page, box)` existed in `proposed_keys`, which could theoretically allow a hook handler to emit the same bounding box with `mandatory=False` or a weakened category.
   - **Fixed:** `HookRegistry.run_findings_hook` now forcibly preserves `mandatory=True`, `reviewOnly=False`, and `uiState="MANDATORY_MASK"` on any `(page, box)` matching a mandatory finding (covered by regression tests in `verify_saap_and_packs.py`).
3. **Hook invocation points in `server.py`:**
   - `address_detection` and `evidence_arbitration` invoke `saap_hooks.REGISTRY.run_findings_hook(...)` (both `DISABLED` by default).
   - `targeted_ocr_recovery` and `mask_geometry_refinement` are intentionally not wired into `server.py`, matching `PRODUCTION_READINESS.md` (`REVIEW_READY` additive pilot and `RESEARCH_ONLY`, respectively).
4. **`pdf_verify.py` ↔ `verify_spatial.py`:**
   - `export_pdf` verifies every exported PDF natively via `pdf_verify.verify_exported_pdf`.
   - Linux skips in `verify_spatial.py` were eliminated without weakening test assertions by preferring metric-compatible `LiberationSans-Regular.ttf` (`fonts-liberation`) ahead of narrower `DejaVuSans.ttf`, enabling all 16 subtests of `test_languages_and_directions` (4 languages × 4 directions + `get_pixmap(clip=target) == 0`) to pass identically on Linux and Windows.

---

## 4. Resolved P0 Release Blockers and CI Hygiene

1. **P0-1 — Fail-closed CLI PDF export (`outputs/redactor/salmon_cli.py`):**
   - *Defect:* `salmon_cli.py redact-pdf` wrote an output PDF and exited with `ok: True` (`rc = 0`) even when `ocrFailures > 0`, local model status degraded (`model_status != "ok"` under `--use-model`), or unresolved `reviewOnly` items remained (`reviewPendingCount > 0` without `--include-review`).
   - *Fix:* whenever `ocrFailures > 0`, `modelFailures > 0`, or `reviewPendingCount > 0`, export halts prior to writing an output file (`rc = 2`, `ok = False`, block reasons `OCR_FAILURE` / `MODEL_DEGRADED` / `UNRESOLVED_REVIEW`, zero PII in JSON output). Covered in `verify_alpha_workflow.py`.
2. **P0-2 — Stale-package block on workspace policy or dictionary drift (`outputs/redactor/nda_gateway.py`):**
   - *Defect:* `execute_request` and `compare_providers` checked only the `row["decision"]` snapshot saved at `prepare_request` time, allowing a previously prepared payload to dispatch after a workspace policy was tightened (e.g., switched to `STRICT_NDA` / `LOCAL_ONLY`, `requireApproval` enabled, `allowedProviders` restricted, Community Pack enabled, or custom NDA term added).
   - *Fix:* every prepared request in `gateway_requests` binds cryptographically to `policy_version` and `policy_hash` (incorporating digests of NDA custom terms, exceptions, and `matter_different_people` resolutions). Any policy or dictionary mutation changes `policy_hash`; executing or comparing a stale request raises `SecurityError` (`HTTP 409`, `POLICY_DRIFT`), marks the request `STALE_POLICY`, and appends an `EXECUTE_BLOCKED` audit-chain entry.
3. **Separation of mock-assisted CI regressions vs unassisted detection suites + pinned dependencies:**
   - All CI dependencies are pinned in [`evaluation/requirements-ci.txt`](../../evaluation/requirements-ci.txt) synchronized with `outputs/redactor/requirements.txt` (`PyMuPDF==1.28.2`, `Pillow==12.3.0`, `numpy==2.4.4`, `opencv-python-headless==5.0.0.93`, `onnxruntime==1.32.0`, `cryptography==50.0.2`, `rapidfuzz==4.0.1`, `jsonschema==4.26.0`, `psutil==7.2.2`).
   - `evaluation/run_ci.py` and `.github/workflows/ci.yml` execute two explicit suites: `--suite ci-regression` (pipeline, security, Linux `verify_spatial.py`, and `mock_pipeline_gate` benchmarks with `measuresDetectionRecall=False`) and `--suite detection` (unassisted `detection_quality_bench.py` + isolated `salmon_benchmark` and `algorithm_selection` checks).

---

## 5. Remaining Blockers Prior to Public Alpha and `main` Merge

1. **Local LLM packaging decision (`4B` vs `0.6B/1.7B` cascade) and blind Norwegian evaluation:**
   - Portable runtime scripts (`start.ps1`, `salmon-4b.json`, `package_windows.py`) continue to ship `Qwen3-4B-Salmon-LoRA`, while the `0.6B/1.7B` cascade remains experimental pending blind Norwegian evaluation (`nb`/`nn`). Without a model, CPU rules alone miss unlabelled free-text names (confirmed in SAAP Cycle 03 `0/349` and `detection_quality_bench.py`).
2. **Project-owner legal approval of repository license and third-party notices (`PENDING_OWNER_APPROVAL`):**
   - Root `LICENSE` and `packs/LICENSE` remain omitted pending owner sign-off on `PyMuPDF` (`AGPL-3.0` / commercial) compatibility, `FFmpeg Essentials` build flags, and DPA posture for calibration/support services.
3. **Clean air-gapped Windows VM acceptance of the portable bundle:**
   - Linux CI verifies `package_windows.py` manifest completeness (`missingAppFiles == []`) and cross-platform core logic, while full portable bundle acceptance with `llama.cpp` and GGUF weights requires an offline Windows VM run.
4. **Form-field geometric overflow risk:**
   - SAAP Cycle 03 stress tests demonstrated that text overflowing template boxes can leave 122 dark pixels exposed under shrunk masks; `mask_geometry_refinement` must remain `DISABLED` (`RESEARCH_ONLY`).
