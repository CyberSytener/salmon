# Salmon Norway · Cycle 01

[Decision and Gemini handoff](DECISION.md) · [Data card](DATASET.md) · [Full test](raw/test.json) · [CPU vs GPU](raw/cpu.json) · [Gateway](raw/gateway.json) · [Document-level counts](raw/documents.json)

## Local reproduction

The publication is an orphan research snapshot. Use an isolated sibling folder of the existing local model directories. From the snapshot root export the dependency files from the pinned integration base into the scratch copy. No branch switch or merge is needed. The commands below assume a fresh scratch copy, Python 3.12.10 on Windows and an authorized local cache. Do not use Python -O.

~~~powershell
git fetch --no-tags origin integration/saap-release-safety
$base = '322be4a70244acd9e1036df7b788641b29064188'
git archive --format=zip -o base.zip $base outputs/redactor packs work/tessdata evaluation/small-qwen
python -m zipfile -e base.zip .
Set-Location evaluation/norway_intelligence
$env:NO01_RUN_DIR = Join-Path $env:TEMP ("no01-"+[guid]::NewGuid())
python -B rebuild.py
python -B validate_pages.py
python -B freeze.py
python -B -X utf8 checks.py
python -B extract.py
& ../../../norway-lab/Scripts/python.exe -B fields.py
& ../../../research-workspace/work/training-cuda/Scripts/python.exe -B -X utf8 compact.py
python -B choose.py
python -B live.py --cpu
# Only after a documented CPU timeout, retry missing IDs separately.
# python -B live.py --cpu --retry
python -B live.py
python -B live.py --extend
python -B export.py N0 N1 N2 N3 N3gpu N4 N5 N6
python -B batch.py N0 N1 N2 N3gpu N4 N5 N6
python -B seal_outputs.py
python -B audit.py
python -B score.py
python -B analyse.py
python -B tables.py
~~~

Stop on any failure. Results in NO01_RUN_DIR/raw are separate from published metrics. Use a new directory for each run. Existing timings and run locks are not portable. To regenerate only charts from the included metrics leave NO01_RUN_DIR unset and run analyse.py. Raw documents here mean counts per page, without text or PDF files.

* Use the integration tree's four pinned runtime packages plus psutil 7.2.2 and matplotlib 3.11.2. The separate existing environments use spaCy 3.8.21 with nb_core_news_sm 3.8.0 and torch 2.8.0+cu128, transformers 4.53.3, peft 0.16.0, accelerate 1.8.1. No production install changes.
* The parent folder holds norway-data (URL-hash cache), small-qwen (0.6B, 1.7B, their manifests and corresponding -adapter folders), repo/work/models (product GGUF), research-workspace/work/eval-llama-cuda (llama-server), training-cuda under the same work folder and norway-lab. Paths are in common.py, freeze.py and live.py. The historical comparison in audit.py additionally needs the local SAAP Cycle 03 tree, previous Salmon Norway dataset inventory and small-qwen/data.json. Its absence blocks historical overlap checks only.
* For an authorized rebuild without the cache, rebuild.py --fetch uses requests and BeautifulSoup via collect.py to fetch pinned public blank URLs. Changed or missing bytes fail reconstruction. Detector runs are offline. The 4B server listens on loopback ports 18936 or 18937 with an ephemeral key and exits after the pass. Only the mock response provider is selected in Gateway. No cloud API is used.
* Rebuild verifies the already frozen benchmark. Do not rerun discovery, build a new selection or reuse this test set for tuning. Local diagnostics, PDF exports, OCR, predictions and annotation sidecars stay outside Git.

## What each mode measures

A single production page_lines pass per source supplies identical text, OCR and normalized word spans. N0 runs scan_page with indirect review and merges hits from the three builtin packs using their applicability rules. N1 and N2 classify extracted fields using live BF16 LoRAs, seven digit logits, batch size 16 and the existing prompt. N4 repeats 0.6B and calls 1.7B on policy.escalate, then policy.decide. N5 keeps spaCy PER only. N6 adds selected predictions to N0 while retaining baseline masks. Its reported latency sums component stages and union time. N3gpu and N3 are the shipped quantized 4B LoRA through scan_page plus the N0 pack baseline on GPU and CPU respectively. These are pipeline comparisons with different preprocessing after shared extraction. N3 includes rules, so results do not isolate model size.

Each detector sees only the source or extracted lines. Gold and model code run separately on the same local account, without an OS access-control barrier. The scorer checks SHA-256 locks and repeats matching with reversed sidecar key order. Expected counts, gold values, coordinates and annotation labels are never passed as hints.

## Reading the metrics

* Detection uses greedy one-to-one matching by covered fraction of gold rectangle, minimum 50%. Overall localization ignores type. Category TP requires correct type on the assigned hit, FN includes wrong type and FP includes unmatched or mistyped predictions. For PERSON also inspect localized and full irrespective of predicted type. Each review-only suggestion is excluded from masks. Review rate is the fraction of pages with such suggestions. The production review decision is distinct.
* The export path feeds normalized boxes into the pinned export_pdf and rechecks pdf_verify on the result. The scorer independently reopens the raster and checks every source pixel darker than 150 inside each target. Full requires every such pixel inside the painted area and exactly black. Partial requires some but not all. This prevents untouched black letters from passing. Clean exports include negative pages. See raw/slices.json for positive pages only, multiple people, name slices and results excluding UDI.
* Off counts extra masks touching no inserted target. Missing normalized literals in the shared text indicate extraction errors, not OCR character error rate. See scan and native separately. Failure flags are pipeline exceptions. Resource and latency fields are bytes and milliseconds, deviceMiB is whole-device usage sampled after a request. PyTorch VRAM and RAM include both resident compact models. Server RAM covers llama-server, N6 RAM is the larger component peak, export RAM is per worker. No isolated per-model VRAM comparison is implied.
* dt, parse, export and total are p50/p95. Total adds measured stages per page. Export includes the embedded verifier. The second verification is timed separately. Some jobs ran concurrently. The 19-page 4B panel uses one server slot and 8192 context tokens. Extended GPU measurements use four clients sharing a server with 4096 tokens per slot. Use the panel for single-request latency. Parallel PDF export used five workers. Timings exclude loading and represent this host only. Family bootstrap uses 5,000 paired resamples with seed 42. In pairedDeltaVs4B rows are 2.5/97.5 percentiles, columns are PERSON strict recall and page success differences. Small and unbalanced clusters limit inference.
