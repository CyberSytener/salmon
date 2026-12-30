# Norway Cycle 02

[Gemini handoff](DECISION.md) · [Competitive matrix](MATRIX.md) · [Raw summaries](raw/summary.csv)

## Dataset and scoring

All material is generated locally. No customer documents, genuine filled forms or cloud inference. [Initial lock](lock.json) SHA-256 1959bb3dda4e659162e5ac12a4ff4b351722f1b51cba98e3f60de66f9e653956 preceded scoring. Six pilot and 24 fresh final pages have different values and related layouts. Each language has two pilot pages, seven positive final pages and one negative. Helvetica native and JPEG scan pairs vary offsets, size, resolution, diacritics, labels and multiple names. No normalized full-value overlap with 1,255 distinct Cycle 01 values or between pilot and final. Small template family, repeated values within split and artificial mail and phone patterns limit generalization. This is not a family-disjoint real-world validation.

MiniLM was added after viewing document outcomes. [Additional wire lock](free.json) SHA-256 2b9dba4442914f7913d720480fcc3a35b3502d687487cb69841cc81d3a9b503a preceded that new run. 36 prompts include six public controls, paired names, quoted messages, arrows, signatures, email and public amounts. Some lines are language-neutral or mixed. Treat all three batches as spent. No tuning on final. Only source inputs were passed to detectors. Separate scoring reads local gold after recording output hashes. Local file separation is procedural, without OS isolation.

* JSON rows and CSV group by split, language and method. Missing counts mean zero for sparse OCR events and unavailable for unsupported tracks. Common excludes ADDRESS, extended covers all four fixture categories only. Presidio LOCATION is insufficient to certify street-address support. OPF LOCATION is an address proxy. Native text equals the supplied detector text. N6 projects masks onto native words with over 50% area overlap. A target needs every nonspace character covered by the union of selected spans. Per-class results filter labels, pooled results test coverage irrespective of type inside the pool. Contiguous address components may combine. TP/FN count entities, fp counts touched public words, never combine these units for F1. Character precision, recall and F1 use nonspace character sets throughout. Clean counts include negatives.
* OCR similarity uses SequenceMatcher on case-folded alphanumerics. Located requires reconstruction inside overlapping coordinates. Off counts disjoint masks, publicWords also captures excess inside broad masks. Full requires every dark source pixel inside the gold rectangle black under the padded mask in the embedded export image. Partial means some only. Check this separately from pdf_verify. Rizzo uses extracted-text residuals only.
* Wire scoring parses actual Salmon dispatch bytes and competitor adapter JSON. Full means a normalized complete value remains. Partial checks individual name or street words of at least three characters, mail local part or last six phone digits. Fragments can collide, shorter fragments and transformations can escape. Price loss tests the public digit sequence. No nested tools or live network. PasteGuard uses native TS masking and local restoration, PrivAiTe processes a deserialized echo. Competitor packets cover the message surface only.
* Times are wall milliseconds excluding model construction. CPU OCR and neural baselines, RTX 4060 for Salmon models. Some jobs overlapped. Peak Windows working set is cumulative per process, shared for OPF and Rizzo. Pipeline sums extraction, detection, export and verification. O3 includes O0 and another Tesseract pass plus Paddle retry below 70 confidence accepted at .8. Node startup is included for PasteGuard. No comparable incremental VRAM or CPU cycle estimates. Repeat in isolation before sizing hardware.

## Reproduction on Windows

Use a fresh scratch copy of the research branch and the integration archive commands in [Cycle 01](../README.md) through Set-Location evaluation/norway_intelligence. Skip all Cycle 01 data and inference steps. Use its existing authorized sibling model caches and Python environments. Windows Python 3.12, Node 22.17. Do not disable assertions. Use a separate parent directory to preserve any existing no02-lab/run. The scorers write scratch results over the scratch copy's raw files.

[versions.json](versions.json) lists package sets, Git heads, model revisions, file sizes and hashes. Under the parent of the snapshot create no02-lab. Clone pasteguard, PrivAiTe and rizzo-pii there with their original basenames and checkout listed commits without LFS. Create env there with the env package set. Install gl packages with --no-deps --target glpkgs beside env. Captured versions include a PyYAML constraint mismatch with Presidio, so a single strict resolver install may fail. Keep these environments isolated from production.

From Hugging Face download only listed files using the recorded repository and revision and the path after the local folder name. Keep microsoft/mdeberta-v3-base as the local tokenizer directory. Unzip the en_core_web_sm wheel under enmodel. Obtain the two root ONNX files from rapidocr/default_models.yaml for the pinned package by basename and SHA. The nb model lives under norway-lab as in presidio_run.py. Tessdata is in the integration archive. Salmon model hashes are in [weights.json](../weights.json). No training or license changes.

~~~powershell
Set-Location cycle02
$lab = '../../../../no02-lab'
$py = Join-Path $lab 'env/Scripts/python.exe'
$cuda = '../../../../research-workspace/work/training-cuda/Scripts/python.exe'
python -B -X utf8 make.py
python -B -X utf8 challenge.py
foreach ($split in 'pilot','final','free') {
    python -B -X utf8 gateway.py $split
    & $cuda -B -X utf8 gliner_run.py $split
    & $py -B -X utf8 competitors.py $split
    & $py -B -X utf8 mini.py $split
    if ($split -eq 'free') { continue }
    & $py -B -X utf8 presidio_run.py $split
    python -B -X utf8 ocr.py native $split
    python -B -X utf8 ocr.py O0 $split
    $modes = @('native','O0','O3')
    if ($split -eq 'pilot') {
        & $py -B -X utf8 ocr.py O1 pilot
        & $py -B -X utf8 ocr.py O2 pilot
        $modes = @('native','O0','O1','O2','O3')
    }
    & $py -B -X utf8 retry.py $split
    & $cuda -B -X utf8 n6.py model $split @modes
    python -B -X utf8 n6.py export $split @modes
    python -B -X utf8 score02.py $split @modes
}
python -B -X utf8 summary.py
python -B -X utf8 wire.py
python -B -X utf8 checks02.py
python -B -X utf8 ../checks.py
~~~

Stop on any unsuccessful process. Only local mock approval is exercised. Prediction hashes include timings and generated PDF bytes and identify this run only. checks02.py also checks historical overlap when local no01-fixed gold is present. The publication omits raw requests, text, PDFs, weights, virtual environments and third-party code.
