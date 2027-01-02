# Reproduce Cycle 11

Use Windows, Python 3.12.10, PyMuPDF 1.28.2 and psutil 7.2.2 as in the scored checkout. The baseline uses the already-installed Norwegian Tesseract data through PyMuPDF. Its nor.traineddata has SHA-256 0451eb4f8049ae78196806bf878a389a2f40f1386fe038568cf4441226ba6ef2. Use a local copy, with networking restricted. No install is required in the scored environment.

From this directory run the following PowerShell commands. Output goes to a separate replay directory. Each split/method gets a fresh process.

~~~powershell
$env:C09_TESSDATA = 'C:\Users\Exempel\Desktop\salmon\alpha-build-input\tessdata'
$out = Join-Path $env:TEMP 'salmon-cycle11-replay'
python -B isolation.py
foreach ($split in 'legacy','cycle10','dev','holdout') {
    foreach ($method in 'B','G','R') {
        python -B measure.py $split $method --out $out
        if ($LASTEXITCODE) { throw "Benchmark failed" }
    }
}
python -B check.py --out $out
python -B examples.py --out $out
~~~

Compare score.json with raw/score.json, excluding latency, CPU and peak memory. Findings, amounts, reasons, citations and example crops reproduced on a second run across all twelve split/method combinations. To rerun the separate focused protection regression, point the script at an existing local Git clone containing the frozen alpha object.

~~~powershell
python -B alpha_check.py C:\Users\Exempel\Desktop\salmon\no08-research
~~~

The predictor reads the selected fictional client only. Local .origin files are ordinary PDFs explicitly mapped in scope.json. Direct evidence includes content revisions, page rectangles in PDF points, original/normalized monetary values and scoped CSV rows. A scan paired to a matching rendering records both sources. A held case can include partial extracted evidence without a candidate. reviewer_confirmation remains null. The frozen sources should be replayed directly; fixtures.py documents construction and refuses to replace the panel. The scorer alone needs the truth and annotations. [Case reports](RESULTS.md) · [Sanitized prediction files](raw) · [Decision](DECISION.md)
