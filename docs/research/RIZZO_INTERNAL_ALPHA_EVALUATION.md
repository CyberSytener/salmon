# Optional Rizzo-PII Internal Alpha Integration & A/B PDF Evaluation

- **Integration Branch:** `feat/rizzo-internal-alpha`
- **Frozen Product / Alpha Baseline:** `52203d5d826c459045f7cbdf5fd9f093d06fe81d` *(untouched)*
- **Licensing Checkpoint A Reference:** `b978a8aeea07694a3cd31c1186ca4f34702cfcb1` *(all unresolved licensing items retained; external redistribution deferred)*
- **Pinned Research Contracts:** Cycle 03 (`3ac879734cab42ba475131518b7c3b747854add8`), Cycle 05 (`1b3a77d1fd986572666dc4a038d78270b3c861ca`), Detector Contract (`52203d5d826c459045f7cbdf5fd9f093d06fe81d`)
- **Pinned Model & Adapter Inventory:** `rizzoaiacademy/rizzo-pii-0.3B` @ `8cc0815c52357cb9ff58cb08f139115a9d2e43c5` (`v1.5.0`, 6 SHA-256-verified files, `1,265,241,749` bytes); upstream BIO decoding contract `Rizzo-AI-Academy/rizzo-pii` @ `2f3fc39d7cf24b7c704265813e8d733626363fc9`

---

## 1. Architecture & Safety Boundaries

1. **Disabled by default with zero load overhead:** [`outputs/redactor/rizzo_detector.py`](../../outputs/redactor/rizzo_detector.py) sets `ENABLED_BY_DEFAULT = False` and imports only Python 3.12 standard-library modules at module load time. When disabled, no worker process is spawned, no ONNX session is opened, and neither `onnxruntime` nor `tokenizers` is imported.
2. **Isolated optional runtime & locally supplied hash-verified weights:**
   - Zero automatic downloads and zero changes to [`outputs/redactor/requirements.txt`](../../outputs/redactor/requirements.txt), [`evaluation/requirements-ci.txt`](../../evaluation/requirements-ci.txt), [`outputs/redactor/package_windows.py`](../../outputs/redactor/package_windows.py), [`outputs/redactor/portable_layout.py`](../../outputs/redactor/portable_layout.py), [`outputs/redactor/nda_gateway.py`](../../outputs/redactor/nda_gateway.py), [`outputs/redactor/saap_hooks.py`](../../outputs/redactor/saap_hooks.py), or the local LLM pipeline.
   - Weights are loaded strictly from a locally supplied directory (`REDACTOR_RIZZO_DIR` or `work/optional-models/rizzo-pii-0.3B`) after verifying exact file sizes and SHA-256 digests of all six pinned files.
   - Inference executes in a separate child Python process (`REDACTOR_RIZZO_PYTHON` or `sys.executable`) with `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `ORT_DISABLE_TELEMETRY=1`, and `socket.socket.connect` disabled inside the worker (`RIZZO_EGRESS_FORBIDDEN`).
3. **Post-baseline & post-Community-Pack execution order:**
   - Unlike the 5 disabled SAAP findings hooks inside `scan_page()` (which lack line/word geometry and execute *before* Community Packs), `rizzo_detector.augment_pdf_findings()` runs in [`outputs/redactor/server.py`](../../outputs/redactor/server.py) (`POST /api/scan/<token>/<page>`) and [`outputs/redactor/salmon_cli.py`](../../outputs/redactor/salmon_cli.py) (`redact-pdf --use-rizzo`) **strictly after** baseline rules, spatial/dictionary modules, and all active Community Packs (`salmon_packs.scan_lines_with_packs`) have been collected.
   - Every baseline and Community Pack finding is preserved bit-for-bit; `mandatory=True` and active non-review masks remain locked and cannot be removed, shrunk, or downgraded.
4. **Cycle 05 boundary, Unicode whitespace, & REVIEW-only routing:**
   - Validates ordered page text against word-span geometry covering all non-Unicode-whitespace characters before accepting predictions.
   - Distinguishes valid empty output `[]` (`status="ok"`) from unavailable output (`None`, missing/tampered weights, missing runtime, worker failure -> `status="unavailable"`), token overflow (`status="overflow"`), and malformed output (non-list, non-int/bool offsets, unknown tag, non-finite or out-of-`[0, 1]` confidence, cross-line span, broken geometry -> `status="malformed"`).
   - Discards intervals wholly within Unicode `White_Space` (excluding C0 `\x1c`–`\x1f`, zero-width markers, punctuation, digits, and letters) with privacy-safe `WHITESPACE_ONLY` drop records, while retaining both `rawSpan` and trimmed `text_span` / `lineSpan`, `sourceRevision`, `linesSha256`, `modelRevision`, and `adapterReference` on every `Evidence` item.
   - Every Rizzo suggestion enters **`REVIEW`** (`reviewOnly=True`, `mandatory=False`, `uiState="REVIEW_REQUIRED"`). Unresolved Rizzo candidates trigger the UI export confirmation dialog and fail closed (`rc = 2`, `UNRESOLVED_REVIEW`) in `salmon_cli.py redact-pdf --use-rizzo` unless `--include-review` is explicitly specified; missing/invalid Rizzo weights fail closed with `RIZZO_DEGRADED` (`rc = 2`).

---

## 2. Unresolved Licensing & Redistribution Status (Deferred Until External Distribution)

Per owner direction, Rizzo integration is restricted to **internal alpha evaluation** (`LICENSE_STATUS = "DEFERRED_INTERNAL_ALPHA_ONLY"`). All unresolved licensing blockers remain documented and active:
- Upstream `rizzo-pii-0.3B` model card and `onnx_ner.py` (`2f3fc39d`) declare `MIT`, whereas upstream distributed desktop application binaries are licensed under `AGPL-3.0`.
- Transitive redistribution clearance remains **unresolved** for derived ONNX weight exports, the Gemma-derived tokenizer chain, exact training-data mixture, DeepMount rights, Ai4Privacy attribution requirements, and Llama-derived terms.
- No Rizzo weights or runtime dependencies are committed to Git, packaged in `package_windows.py`, or approved for external redistribution. All frozen-alpha licensing blockers documented in Checkpoint A (`b978a8aeea07694a3cd31c1186ca4f34702cfcb1`) remain open gates prior to any external release.

---

## 3. Fresh Fictional Native & Scanned PDF A/B Evaluation (`evaluation/rizzo_ab_panel.py`)

- **Inference Mode Executed:** **`REAL_LOCAL_ONNX_SUBPROCESS`** (pinned `rizzo-pii-0.3B` @ `8cc0815c52357cb9ff58cb08f139115a9d2e43c5` staged out-of-tree with all 6 SHA-256 digests verified + isolated Python 3.12 venv with `onnxruntime==1.32.0`, `tokenizers==0.22.2`, `numpy==2.4.4`; non-loopback sockets blocked throughout execution).
- **Fresh Panel Composition (`12` single-page PDFs, zero template/string reuse from Cycles 01–08):**
  - `8` native vector PDFs (`6` positive + `2` pure-public negative controls; Bokmål, Nynorsk, English)
  - `4` 200-DPI rasterized image-only scanned PDFs (`3` positive + `1` pure-public negative control; processed through stock PyMuPDF Tesseract `rus+eng+nor` OCR)
  - Ground-truth inventory: **`72` private target fields** (`36` mandatory checksum/contact/pack fields + `36` unstructured full names, home addresses, birth dates, and confidential salary/settlement amounts) and **`48` public reference fields** (`12` public statutory fees, `12` public filing/response deadlines, `12` public municipal agency names, `12` public corporate `Org.nr` values).
  - Independent scoring: every redacted PDF was exported via `server.export_pdf()`, validated by `pdf_verify.verify_exported_pdf()`, and scored against ground-truth source dark-ink pixels (`gray < 185`).

### 3.1. Measured A vs B Results (Real CPU ONNX Subprocess, Linux x86_64)

| Metric | Arm A: Frozen Baseline (`rizzo=False`) | Arm B: Baseline + Rizzo (`rizzo=True`, Preview Active Only) | Arm B: Baseline + Rizzo (Simulated `Confirm-All` Review Queue) |
| :--- | :---: | :---: | :---: |
| **Inference mode** | Deterministic rules + 3 Community Packs | Real ONNX subprocess (active masks only) | Real ONNX subprocess (all `REVIEW` items confirmed in simulation) |
| **Model loaded / worker spawned** | `False` (`0` workers) | `True` (isolated subprocess) | `True` (isolated subprocess) |
| **Mandatory private fields covered (`full`)** | **`36 / 36` (`100%`)** | **`36 / 36` (`100%`)** | **`36 / 36` (`100%`)** |
| **Unstructured private fields (`full / partial / open`)** | `0 / 0 / 36` (`0%`) | `0 / 0 / 36` (**`0` unqueued gaps**; all `36` queued in `REVIEW`) | **`36 / 0 / 0` (`100%`)** |
| **All private fields (`full / partial / open`)** | `36 / 0 / 36` (`50.0%`) | `36 / 0 / 36` (`36` active + `36` queued in `REVIEW`) | **`72 / 0 / 0` (`100.0%`)** |
| **Native PDF private fields (`full / total`)** | `24 / 48` | `24 / 48` (+`24` queued) | **`48 / 48` (`100%`)** |
| **200-DPI Scan private fields (`full / total`)** | `12 / 24` | `12 / 24` (+`12` queued) | **`24 / 24` (`100%`)** |
| **Public statutory fees preserved** | **`12 / 12`** | **`12 / 12`** | **`0 / 12`** (`12/12` lost if unreviewed!) |
| **Public deadlines preserved** | **`12 / 12`** | **`12 / 12`** | **`0 / 12`** (`12/12` lost if unreviewed!) |
| **Public municipal org names preserved** | **`12 / 12`** | **`12 / 12`** | **`0 / 12`** (`12/12` lost if unreviewed!) |
| **Public `Org.nr` preserved (`no-accounting` pack active)** | `1 / 12` | `1 / 12` | `0 / 12` |
| **Total public reference fields preserved** | **`37 / 48` (`77.1%`)** | **`37 / 48` (`77.1%`)** | **`0 / 48` (`0.0%`)** |
| **Negative control pages modified** | `3 / 3` (`no-accounting` `Org.nr`) | `3 / 3` (identical to Arm A) | `3 / 3` (+fees/deadlines/orgs masked) |
| **Queued `REVIEW` items / distinct review decisions** | `0` / `0` | **`110` / `110` (`+110`, `+9.17` per page)** | `0` remaining after simulated confirm-all |
| **Whitespace-only BIO spans dropped safely** | `0` | **`2`** (`nat-pos-01`, `nat-pos-02`; `0` errors) | **`2`** |
| **Duplicate Rizzo hits suppressed by locked masks** | `0` | **`54`** | **`54`** |
| **Cold model load + 1.26 GB SHA-256 verification** | `0.0 ms` | **`~13,054 ms`** (one-time cold start) | same worker |
| **Warm Rizzo ONNX inference (`p50 / p95`)** | `0.0 / 0.0 ms` | **`298.6 / 380.0 ms`** | same scan |
| **End-to-end page scan latency (`p50`)** | **`11.5 ms`** | **`398.1 ms`** | same scan |
| **Main server process peak RSS** | `247.3 MiB` | `247.3 MiB` | `247.3 MiB` |
| **Isolated Rizzo worker peak RSS** | **`0.0 MiB`** | **`889.2 MiB`** (`1,136.5 MiB` combined) | **`889.2 MiB`** |
| **Local disk overhead** | **`0 B`** | **`1,265,241,749 B` (`1,206.63 MiB`)** | **`1,265,241,749 B`** |

### 3.2. Measured Limitations & Interpretation Boundaries
1. **No human time savings claimed:** `confirm-all` is strictly an automated upper-bound recall / public-loss simulation. No live human reviewer adjudication or review duration was measured.
2. **High public-information loss under indiscriminate confirmation:** Because `rizzo-pii-0.3B` classifies all `AMOUNT`, `DATE`, and `ORG` mentions without statutory public/private authority, blindly confirming every queued `REVIEW` candidate destroys `100%` of public fees (`0/12`), deadlines (`0/12`), and public municipal headers (`0/12`). Rizzo must therefore remain **disabled by default** and **strictly `REVIEW`-only**, with automatic disclosure/export changes prohibited.
3. **Multi-span tokenization of addresses and formatted amounts:** Rizzo splits single postal lines into separate `STREET`, `BUILDINGNUM`, `ZIPCODE`, and `CITY` boxes (and can split space-grouped Norwegian currency strings into multiple `AMOUNT` tokens), contributing to the `+9.17` added review decisions per page (`+110` across `12` pages).
4. **Pending Windows host validation:** All tests and real CPU ONNX measurements above were executed on Ubuntu 24.04 Linux (`x86_64`). Clean Windows 10/11 verification of the isolated subprocess runtime (`CREATE_NO_WINDOW`, Windows paths in `REDACTOR_RIZZO_DIR` / `REDACTOR_RIZZO_PYTHON`, and UI interactive review workflow) remains **`PENDING`** on a Windows x64 host.
