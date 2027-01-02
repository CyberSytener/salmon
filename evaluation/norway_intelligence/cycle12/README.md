# Replay native financial table binding

Run from evaluation/norway_intelligence/cycle12 on Windows with Python 3.12.10, PyMuPDF 1.28.2 and psutil 7.2.2. These packages were already installed. ReportLab 5.0.1 produced the frozen holdout PDFs; replay uses committed bytes and needs no PDF writer, OCR data, solver, model, service or download. No new product dependency or distributable was introduced.

~~~powershell
$out = Join-Path $env:TEMP 'salmon-cycle12-replay'
python -B checks.py
foreach ($split in 'dev','history','holdout') {
    foreach ($method in 'G','global') {
        python -B measure.py $split $method --out $out
        if ($LASTEXITCODE) { throw "Measurement failed" }
    }
}
python -B score.py --out $out
if ($LASTEXITCODE) { throw "Scoring failed" }
~~~

Compare score.json with raw/score.json, allowing for timing and memory differences. The scorer checks the full frozen inventory before grading. The per-method JSON includes document revisions, source regions, ledger rows, normalized monetary operands, queue disposition and reviewer-confirmation state. For each ruled column the structural trace includes candidate row edges and up to two complete mappings. A zero complete-cover count produces a hold. Source and account-row indices in traces are block-local and zero-based; actual PDF pages and CSV rows in citations are one-based.

The separate focused alpha regression needs a local Git repository containing the approved alpha commit. In the scored workspace it was run as follows.

~~~powershell
python -B ../cycle11/alpha_check.py C:\Users\Exempel\Desktop\salmon\no08-research
~~~

## Integrity

| Item | SHA-256 or Git revision |
|---|---|
| Research start | a6d71c0a0100a856d97c660e0fc34c0e2c5a3545 |
| Product and integration alpha | 52203d5d826c459045f7cbdf5fd9f093d06fe81d |
| Technical handoff | b187243fb46c11a8b99aebe7aa6b813af38b95a1 |
| Fixture freeze | c6a8cc815f6631aa0b0dd606e00912fdce91e499 |
| Evaluator lock | 7c9c5435790d2e4abb924cfc54beca8314c2fa34 |
| freeze.json | 758950a8274eeaf450ae1ea8770444afebc300049873396583f63bcb9bffe725 |
| annotations.json | d4b2263c857b84808e0da1e298dc22d5bd23435ba89a918782732f0792fcacdc |
| truth.csv (measured checkout bytes) | 64b5a6a18f573d5f415127be54164180367a4be254f9c13732a428b984f68086 |
| score.py (measured checkout bytes) | 367eb87f8a060938b4a87d3567cfa08ba59fb9a797daf1143e07bd9607bfb32a |

fixtures.py records the separate holdout drawing process and refuses to overwrite the frozen panel. dev.py uses the earlier PyMuPDF development material. The case truth, rendering anchors and frozen hashes are scorer inputs only. [Protocol](PROTOCOL.md) · [Results](RESULTS.md) · [Decision](DECISION.md) · [Sanitized measurements](raw)
