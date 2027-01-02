# Salmon Detector Evaluation

Five synthetic single-page PDF document families across Russian, English, and Norwegian (800 native text-layer PDFs and 200 rasterized scans, including negative operational-only controls). Ground-truth annotations record exact field strings and page bounding boxes. Datasets under `training/` and the eight pilot challenge fixtures are authored separately.

## Reproduction

The commands below use the embedded Python runtime from a portable Redactor build along with its `resources` directory and a CUDA-enabled `llama-server.exe` binary. Prepare the target GGUF checkpoints beforehand; every benchmark report records the SHA-256 digest of each evaluated GGUF.

```powershell
$py = 'C:\path\to\Redactor Windows\runtime\python\python.exe'
$env:REDACTOR_RESOURCES = 'C:\path\to\Redactor Windows\resources'
$env:OMP_THREAD_LIMIT = '1'
& $py -B evaluation/test_email_hyphens.py
& $py -B evaluation/documents.py eval-data
& $py -B evaluation/benchmark.py prepare eval-data
& $py -B evaluation/benchmark.py run eval-data eval-results/rules
& $py -B evaluation/benchmark.py run eval-data eval-results/deepseek --weights 'C:\path\to\deepseek-8b.gguf' --runtime 'C:\path\to\llama-server.exe' --reasoning-budget 0 --compact-kv
& $py -B evaluation/benchmark.py run eval-data eval-results/qwen --weights 'C:\path\to\qwen.gguf' --runtime 'C:\path\to\llama-server.exe' --reasoning-budget 0 --compact-kv
& $py -B evaluation/pilot_pair.py 'C:\path\to\Redactor Windows' eval-results/pilot --weights 'C:\path\to\deepseek-8b.gguf' --runtime 'C:\path\to\llama-server.exe' --reasoning-budget 0 --compact-kv
& $py -B evaluation/video.py eval-results/video
& $py -B evaluation/video.py eval-results/video --tracks-bundle 'C:\path\to\Redactor Windows'
```

## Ground Truth & Scoring Metrics

All evaluated arms share identical OCR outputs and category taxonomies, recording the OCR cache SHA-256 alongside results. Model-assisted arms union LLM detections with built-in deterministic rules. Passing `--sample` selects a deterministic 150-document subset via a fixed seed; full 1,000-document runs also report metrics on that 150-document subset for direct cross-model comparison.

A prediction counts as a true positive only when both the entity category and the complete case/whitespace-normalized string match within the annotated page region (one-to-one matching). Partial string matches count simultaneously as a false positive and a false negative. Precision with zero predictions is recorded as `null`. Per-document latency measures model inference wait across eight concurrent requests (excluding OCR and initial model load). These metrics measure entity-extraction accuracy; pixel-level mask geometry and control-text legibility are verified separately on exported artifacts.

## Video Redaction Verification

Two synthetic MP4 clips differ only inside a moving target region, audio stream, and container metadata tag. Verification runs through the production export path and compares all 48 decoded frames across each pair, raw MP4 container bytes, and auxiliary stream tables. On the two pilot videos, unattended opaque masks are decoded and checked for pixel removal inside annotated face and license-plate boxes, status-line legibility, and stream stripping (confirming signal removal for those test fixtures and regions).
