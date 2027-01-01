# SAAP & Norway Document Intelligence Integration Status & Release Safety Audit

**Date:** January 1, 2027  
**Verified product baseline (`origin/feat/nda-privacy-gateway`):** `14c892f7416e8037239329acafaf82f8134e07eb` (fast-forwarded from approved integration baseline `322be4a70244acd9e1036df7b788641b29064188`, plus Gateway P0 fix `ed53a1d90a9eb17d48aa3eb7e142378c416d1502` and CI dependency wheel license verification `14c892f7416e8037239329acafaf82f8134e07eb`; `origin/main` @ `39b812ceb52257125ff63148d253d678913b20af` untouched).  
**Codex SAAP Cycles 01–03 snapshot (`origin/handoff/saap-cycles-01-03`):** `62752001e86fa4d70c68979561d22faaba2ece1c` (isolated parentless commit, 123 files under `evaluation/algorithm_selection/**` and `evaluation/salmon_benchmark/**`).  
**Codex Norway Document Intelligence Cycles 01–06 (`origin/research/norway-document-intelligence`):** `b3bbcc2cf9ffa78fa6f985405512cb8230f5da54` (isolated orphan research branch under `evaluation/norway_intelligence/**`; **not merged** into `feat/nda-privacy-gateway` or `main`; all 5 hooks in [`outputs/redactor/saap_hooks.py`](../../outputs/redactor/saap_hooks.py) remain `DISABLED`).  
**Active parallel research:** Codex is independently executing **Norway Cycle 07** on confidential financial information and provider-boundary verification. Product Gateway, detectors, research artifacts, and experimental hooks remain frozen during that cycle.

---

## 1. Evidence Provenance: Directly Verified vs External Research Artifacts

### 1.1. Directly Verified in Git and/or by Executing Tests in This Environment
1. **Product branch `origin/feat/nda-privacy-gateway` (`14c892f7416e8037239329acafaf82f8134e07eb`):**
   - `outputs/redactor/{evidence_contract.py, saap_hooks.py, pdf_verify.py, salmon_packs.py, einvoice.py, nda_gateway.py, salmon_cli.py, server.py, hub.py, verify*.py}`.
   - `evaluation/{run_ci.py, requirements-ci.txt, gateway_leakage_bench.py, pilot_e2e_bench.py, detection_quality_bench.py}` and `tools/license_audit.py`.
   - Both pinned Linux CI suites (`--suite ci-regression`: **22/22 PASS**; `--suite detection`: **4/4 PASS**) and GitHub Actions (`Salmon CI` run `53183495883`) verified on `14c892f7416e8037239329acafaf82f8134e07eb`.
2. **Published Codex SAAP snapshot `origin/handoff/saap-cycles-01-03` (`62752001e86fa4d70c68979561d22faaba2ece1c`):**
   - Directly inspected and cross-checked all reports, decision records, tables, and JSON artifacts across SAAP Cycles 01–03 (`evaluation/algorithm_selection/**` and `evaluation/salmon_benchmark/**`).
   - Executed isolated SAAP unit and CLI checks: `salmon_benchmark` (**6/6 PASS** + 5 CLI modes), `test_saap.py` (**9/9 PASS**), `cycle_02` (**10/11 PASS**, `test_fold_disjoint` omits private `parsed.json`), and `cycle_03/test_cycle.py` (**6/6 PASS**).
3. **Published Codex Norway snapshot `origin/research/norway-document-intelligence` (`b3bbcc2cf9ffa78fa6f985405512cb8230f5da54`):**
   - Directly fetched and audited read-only via Git (`evaluation/norway_intelligence/{DECISION,RESULTS,DATASET,README}.md` and `cycle02`–`cycle06` `{DECISION,RESULTS,GATEWAY,ADAPTER,CONTRACT,PROTOCOL}.md` plus raw CSV/JSON artifacts) without merging the orphan branch or importing experimental weights/dependencies into the product tree.

### 1.2. Not Present in the Product Git Graph (External Local Codex Environment)
- Pre-handoff local commits on `research/adaptive-algorithm-portfolio` (`b7b4e38`, `fd21d5f`, `4d42033`, `b22848e`, `f3cd526`), private `small-qwen/parsed.json` caches, local `0.6B`/`1.7B` LoRA weights, Rizzo (`rizzo-pii-0.3B`) and MiniLM (`privaite-pii-minilm`) ONNX bundles, PrivAiTe/Presidio wrappers, downloaded external PDF blanks, and Windows RTX 4060 GPU runtimes are **not committed** to the repository. Their latency, memory, and accuracy figures are audited from the sealed JSON/CSV artifacts published at `62752001e86fa4d70c68979561d22faaba2ece1c` and `b3bbcc2cf9ffa78fa6f985405512cb8230f5da54`, not re-executed on local GPU hardware in this Linux CI VM.

---

## 2. SAAP Cycles 01–03 Summary (`62752001e86fa4d70c68979561d22faaba2ece1c`)

| Finding | Verified Git Artifact | Status & Interpretation Boundary |
|---|---|---|
| **SAAP Cycle 01 (dev replay, 1,000 docs / 2,786 targets):** cascade `B` — 14 FN / 107 FP (`F1 96.35%`); union `C` — 4 FN / 327 FP; routers `D–G` trailed `B` | `evaluation/algorithm_selection/REPORT.md`, `results.csv` (`6275200`) | **Artifact-verified; `INCONCLUSIVE`** (no independent holdout; ≥ 20% speedup and 5% budget unverified) |
| **SAAP Cycle 02 (arbitration `A2` & controller `C5`):** `A2` yielded 4 FN / 98 FP on dev, but 633 occurrences across 358 docs overlapped training strings; on the remaining 642 docs the FN gain over `B` vanished. `C5` produced 327 FP and `44.1%` REVIEW | `cycle_02/CYCLE_02_REPORT.md`, `cycle_03/LEAKAGE_REPORT.md` (`6275200`) | **Artifact-verified; `C5` and single-label veto rejected (`NO GO`)** |
| **SAAP Cycle 03 (349 US/UK English public forms, 1,745 synthetic insertions):** `P3` recovered 698/698 two-format addresses (+15 off-target masks), while CPU rules missed all 349 names (`0/349` zero-miss pages) | `cycle_03/CYCLE_03_REPORT.md`, `comparison.csv`, `seal.json` (`6275200`) | **Artifact-verified; holdout `SPENT`**. Applies only to 2 synthetic English address formats |
| **SAAP Cycle 03 Targeted OCR (`P2`, 240 dpi):** recovered 1/50 targets across 10 rasters at +120 ms median overhead; 300 dpi added zero recall | `cycle_03/CYCLE_03_REPORT.md`, `TARGETED_OCR.md` (`6275200`) | **Artifact-verified; `REVIEW_READY` for opt-in additive pilot only** |
| **SAAP Cycle 03 Mask Geometry (`MG6` with blank template, 20 pages):** cut non-target dark-pixel loss from 95,734 to 7,735, but field-overflow stress tests left **122 dark pixels exposed without warning** | `cycle_03/MASK_REFINEMENT.md`, `stress.json` (`6275200`) | **Artifact-verified; `RESEARCH_ONLY`** (automatic mask shrinking prohibited) |
| **SAAP Cycle 03 GPU subsample (10 native pages):** `EA1`/`EA2` and `P6` (5 FN, 80 off-target masks, `F1 51.43%`) did not reproduce `A2` gains over `P1` (6 FN, 77 off-target) | `cycle_03/CYCLE_03_REPORT.md`, `gpu_holdout.json` (`6275200`) | **Verified via committed JSON log; `P6` = `NO GO`, `EA` = `SHADOW` only** |

---

## 3. Norway Document Intelligence Cycles 01–06 (`b3bbcc2cf9ffa78fa6f985405512cb8230f5da54`)

To prevent conflating production guarantees with research harnesses, findings from `research/norway-document-intelligence` are partitioned into **Validated Findings**, **Experimental Prototypes**, and **Unresolved Blockers & Deferred Research**.

### 3.1. Validated Findings
1. **Gateway Layer 3 `model_chunks` Contract Defect Identified and Fixed in Product (`ed53a1d90a9eb17d48aa3eb7e142378c416d1502`):**
   - Norway Cycles 01 and 02 independently observed `0` live model inspections across `66` stock Gateway requests (`local_model_unavailable`) because `nda_gateway.py` passed `{line_no: str}` into frozen `server.model_chunks()`, which unpacks `{line_no: (text, spans)}` (raising a swallowed `ValueError` on lines of length `!= 2` and truncating 2-character lines to 1 character). Note that Cycle 02–03 reports still list Gateway P0 as open because they audited pre-fix SHAs (`322be4a` / `2f76725`).
   - **Product resolution (`ed53a1d`):** `nda_gateway.py` now adapts Layer 3 inputs as `{i + 1: (ln, [])}` without altering `server.model_chunks()`, preserves 2-character tokens (`"Ås"`, `"K9"`), validates local model JSON schema strictly, and fails closed whenever mandatory `use_local_model=True` fails (`STRICT_NDA` → `DENY`; other modes → un-dispatchable `REVIEW`; single-use `PREPARED` anti-replay across `execute_request`, `compare_providers`, and `handle_openai_chat` even when `requireApproval=False`). Residual unmasked contextual values inside blocked un-dispatched drafts are tallied separately from external dispatches (`0` external dispatches across 9 failure modes in `verify_gateway.py`).
2. **Submitted-Mask Verification Does Not Certify Detection Completeness (Cycles 01–05):**
   - Across `866` exports in Cycle 01, `102` in Cycle 02, `216` in Cycle 03, and `54` in Cycle 05, **100% of exported PDFs passed the submitted-mask pixel verifier**, confirming that requested boxes were burned in (`(0, 0, 0)`) and structural metadata/text layers were stripped. However, independent comparison against ground-truth source dark ink still exposed unmasked or partially masked targets whenever upstream OCR or detection missed spans (`44/133` scan targets in Cycle 01; `14` partial `O1` and `2` partial `O2` targets in Cycle 02; `5` open + `2` partial names for Rizzo in Cycle 03).
3. **Stock Salmon Tesseract OCR Retained (`Cycle 02: KEEP SALMON`):**
   - Evaluating alternative OCR configurations (`O0` stock Salmon Tesseract vs `O1`–`O3`) under identical `N6` detection (`105` targets including `42` names on the final split) showed `O3` extracted only `2` extra strings (`79` vs `77`) without improving name recovery (`31/42`) or strict coverage (`105/105`), while increasing median OCR latency from `155 ms` to `349 ms` and peak OCR RSS from `151 MiB` to `434 MiB` (`O1` yielded `14` partial masks at `2,810 ms` p50 and `748 MiB`). Stock Salmon OCR remains unchanged.
4. **Whitespace-Only BIO Span Normalization & Untrusted Document Assertions (`Cycle 05`):**
   - Six whitespace-only BIO intervals emitted by Rizzo caused `5/54` validation blocks in Cycle 04 and `20/54` rejections on Cycle 05 layouts. Filtering validated whitespace-only predictions (`23` empty-after-trim spans) reduced processing failures to `0/54` while keeping all `478` content-bearing Cycle 04 findings bit-identical and preserving `45/45` replayed mandatory regions.
   - Document text labels cannot grant public disclosure exemptions: when Cycle 05 presented `9` synthetic employee bonuses under a deceptive public fee label, Cycle 04's label heuristic left all `9/9` open after simulated review (`11` confidential amount gaps total), whereas Cycle 05 withheld authority from document assertions and routed all `9/9` to `REVIEW` (`0` unqueued private gaps across `45` native + `9` scanned pages).

### 3.2. Experimental Prototypes (Isolated on `research/norway-document-intelligence` — Disabled / Absent in Product)
| Prototype | Cycle & Corpus | Key Measured Results (`b3bbcc2c`) | Disposition |
|---|---|---|---|
| **`N6` (rules + packs + 0.6B field classifier)** | Cycle 01 (`121` pages: `111` positive, `10` negative; `1,435` targets / `597` people) & Cycle 03 CPU FP32 (`72` pages) | Cycle 01 GPU: `589/597` people full (`4` partial, `4` open), `1,417/1,435` targets (`110/110` native pages complete, **`5/11` scans**), vs `4B`+rules (`450/597` people, `62/121` pages), but emitted `663` unmatched masks (`39` on 10 negatives). Cycle 03 unquantized CPU FP32: `2,477 ms` p50, `4,849 MiB` RSS, `3/60` clean positives | **Candidate for opt-in supervised alpha profile only (`INCONCLUSIVE`)**; do **not** make default |
| **`Rizzo 0.3B` (`rizzo-pii-0.3B` v1.5.0 `8cc0815c`, CPU FP32 ONNX) + Evidence contextual policy** | Cycle 02 (`24` pages), Cycle 03 (`72` pages), Cycle 04 (`54` pages), Cycle 05 (`54` pages: `45` native + `9` scans) | Cycle 03 raw: `78 / 87 ms` p50/p95 (`572 MiB` RSS), `90.0%` recall / `66.5%` precision (`113/120` names, `5` missed + `2` partial), masked **`72/72` public fees & `72/72` deadlines**. Cycle 05 contextual `REVIEW`: `0` processing errors, `0` unqueued private gaps (`234/234` private fields covered after `confirm-all`), `86–88 ms` p50, **but `confirm-all` still masks `100%` of public fees/deadlines** | **Research-only (`ADAPT` under mandatory human review)**; not bundled or enabled; automatic release prohibited |
| **`MiniLM int8` (`privaite-pii-minilm` `e5f6a01d`, CPU ONNX Gateway audit)** | Cycle 02 (`66` prompts) & Cycle 03 (`72` paired prompts: `60` positive + `12` controls) | `9.1 / 10.5 ms` p50/p95 (`595 MiB` RSS with PrivAiTe/Presidio); reduced prompts with direct identifiers to `20/60` (vs `50/60` for `4B` callback and Privacy Filter Q4; left `2/120` names whole vs `89/120` for `4B`, plus `12` full + `5` partial account numbers), preserved `72/72` fees, lost `72/72` deadlines, and **left `59/60` confidential amounts verbatim (`60/60` requests retained private residue)** | **Research-only supplementary name signal (`review_only=True`, `mandatory=False`)**; cannot authorize outbound dispatch |
| **`Local Disclosure Contract v6` (revision- & geometry-bound local ledger)** | Cycle 06 (`6` synthetic native pages: `17` private fields, `25` public values) | Retained `19/25` public values (`6/6` fees, `6/6` deadlines, `6/7` orgs, `1/2` public persons, `0/4` locked registrations) vs `1/25` in C05 `confirm-all`, with `0/17` private exemptions and `4/4` fixed pack locks preserved; blocked `132` malformed/mismatched batches, `19` retargeting attempts, and `48` injected faults | **Local research prototype only**; release remains disabled (`6` synthetic pages with static trusted ledger) |

### 3.3. Unresolved Blockers & Deferred Research Tracks
1. **Authenticated Disclosure Authorization & Public-Registry Governance (`Cycles 05–06`, deferred):**
   - Cycle 06's `CONTRACT.md` binds per-occurrence `KEEP` (`MaskDecision.IGNORE`) orders to PDF `SHA-256`, half-open Unicode spans, normalized rectangles, workspace, audience, and policy version, but trusts a static pre-inference JSON ledger and fictional local principals without cryptographic user authentication, session/revocation management, concurrent edit safety, or a fresh scope check at export time.
   - Public corporate registration numbers (`Org.nr`) remain locked by the Norwegian accounting pack (`4/4` vetoed in Cycle 06; `9/9` negative controls altered in Cycle 05). Any future public-registry exemption requires separate pack governance, independently verified BRREG entity/role provenance (distinguishing public company numbers from private customer numbers), and occurrence-scoped operator authorization.
2. **OCR Coverage on Degraded Scans & Complex Layouts (`Cycles 01–02, 05`, deferred):**
   - In Cycle 01, `N6` achieved full coverage on `110/110` native vector pages but only **`5/11` scanned pages** (`44/133` scan targets lost during normalized OCR text extraction despite zero OCR runtime errors). Cycle 05 evaluated only `9` clean synthetic scans, and Cycle 06 tested `6` single-column native pages with closed one-value-per-row inventories. Multi-page scans, camera skew/noise, overlapping stamps, multi-value lines, and crossing spans require dedicated evaluation before claiming scan parity.
3. **Reviewer Workload & Human-Factors Measurement (`Cycles 04–06`, deferred):**
   - Eliminating deceptive-label leaks in Cycle 05 **increased** pending review decisions by **`+21.9%`** (`301` decisions / `333` groups across 54 pages; `5.57` mean / `6` median / `8.35` p95 per page) relative to Cycle 04 (`247` decisions), missing the `-25%` (`≤ 185`) workload target.
   - In Cycle 06, cutting pending review items from `22` to `7` across `6` pages required **`27` prior ledger instructions** (`23` keep attempts including `4` lock vetoes, `2` masks, `2` unresolved) and surfaced `8/32` multi-occurrence ambiguity groups. Actual human review latency, error rates, and net labor savings remain unmeasured.
4. **Rizzo & MiniLM Redistribution & Transitive Licensing (`Cycles 03–04`, deferred):**
   - **`rizzo-pii-0.3B` (`1,265.2 MB` local artifacts, `8cc0815c`):** model card and `onnx_ner.py` (`2f3fc39d`) carry `MIT` declarations while upstream distributed desktop binaries are `AGPL-3.0`, and redistribution rights remain **unresolved** for derived ONNX exports, the Gemma-derived tokenizer chain, exact training-data mixture, DeepMount rights, Ai4Privacy attribution, and Llama-derived terms.
   - **`privaite-pii-minilm` (`135.2 MB` int8 ONNX, `e5f6a01d`):** model card and PrivAiTe (`105dac77`) use `BSD-3-Clause` (requiring copyright, disclaimer, and non-endorsement preservation), but measured benchmark results relied on the PrivAiTe + English Presidio stack (`595 MiB` working set). Any standalone redistribution requires full transitive tokenizer/training-provenance clearance and fresh parity benchmarks without PrivAiTe/Presidio.
   - **Current product invariant:** zero Rizzo, MiniLM, PrivAiTe, or GLiNER weights or code are included in Salmon or its dependency manifests.
5. **Confidential Financial Information & Provider-Boundary Verification (`Active Codex Norway Cycle 07`):**
   - Cycles 03–05 highlighted acute sensitivity around unstructured financial figures (salaries, bonuses, settlement amounts, bank accounts): MiniLM left `59/60` confidential amounts verbatim (`GATEWAY.md`), Cycle 04 label heuristics exposed `9/9` mislabeled bonuses, and Cycle 05's conservative fallback preserved privacy at the cost of masking `100%` of public fees and deadlines unless individually adjudicated.
   - Codex is independently conducting **Norway Cycle 07** on financial confidentiality and provider-boundary verification. Product Gateway logic, detectors, and hooks remain frozen pending Cycle 07 review.

---

## 4. Verified Product Release-Safety Fixes (`feat/nda-privacy-gateway` @ `14c892f`)

1. **P0 — Fail-closed CLI PDF export (`outputs/redactor/salmon_cli.py`, `322be4a`):** blocks output creation (`rc = 2`, `ok = False`) whenever `ocrFailures > 0`, `modelFailures > 0`, or unresolved `reviewPendingCount > 0`.
2. **P0 — Workspace policy & dictionary drift block (`outputs/redactor/nda_gateway.py`, `322be4a`):** binds prepared requests to `policy_version` and `policy_hash`, blocking stale execution/comparison (`HTTP 409`, `POLICY_DRIFT` + `EXECUTE_BLOCKED` audit record).
3. **P0 — Gateway Layer 3 `model_chunks` contract & mandatory local-model fail-closed (`outputs/redactor/nda_gateway.py`, `ed53a1d`):** passes `{i + 1: (ln, [])}` to frozen `server.model_chunks()`, preserves 2-character lines, validates model JSON responses, fails closed on `use_local_model=True` errors (`STRICT_NDA` → `DENY`; other modes → un-dispatchable `REVIEW`), and enforces single-use `PREPARED` anti-replay blocking even when `requireApproval=False`.
4. **P1 — Dependency & CI wheel license verification (`tools/license_audit.py`, `14c892f`):** pins and verifies wheel metadata across all 4 core runtime packages and all 9 CI packages (`PyMuPDF`, `Pillow`, `numpy`, `opencv-python-headless`, `onnxruntime`, `cryptography`, `rapidfuzz`, `jsonschema`, `psutil`).
5. **P1 — Split CI suites & zero-skip Linux spatial regression (`322be4a`):** separates `--suite ci-regression` (`22` checks including `16/16` `verify_spatial.py` subtests with `LiberationSans-Regular.ttf` and `mock_pipeline_gate` benchmarks) from `--suite detection` (`4` unassisted detection & isolated SAAP checks).

---

## 5. Remaining Release Blockers Prior to Public Alpha and `main` Merge

1. **Norway Cycle 07 completion & supervised local-model packaging decision:** review Codex's Cycle 07 findings on confidential financial information and provider-boundary verification; retain `Qwen3-4B-Salmon-LoRA` in current portable packaging while keeping `N6` and CPU ONNX prototypes isolated until blind scan/financial/workload gates and licensing audits close.
2. **Project-owner repository license sign-off (`PENDING_OWNER_APPROVAL`):** root `LICENSE` and `packs/LICENSE` remain omitted pending owner decision on `PyMuPDF` (`AGPL-3.0` / commercial) compatibility, `FFmpeg Essentials` build flags, and calibration/support DPA terms.
3. **Clean air-gapped Windows portable VM acceptance (`SAL-021`) & independent external security review (`SAL-025`):** required before processing any real client NDA documents.
4. **Form-field geometric overflow (`MG6`):** `mask_geometry_refinement` must remain `DISABLED` (`RESEARCH_ONLY`) due to the 122-pixel field-overflow exposure measured in SAAP Cycle 03.
