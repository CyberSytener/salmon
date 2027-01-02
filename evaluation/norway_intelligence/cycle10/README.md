# Offline replay

Use the research checkout at the published Cycle 10 commit on Windows. Python 3.12, PyMuPDF, Pillow and psutil were already installed. Set C09_TESSDATA to the local directory containing nor.traineddata. The scored file has SHA-256 0451eb4f8049ae78196806bf878a389a2f40f1386fe038568cf4441226ba6ef2. Run these commands from this directory with network access restricted. Each benchmark command starts a fresh process.

~~~powershell
$env:C09_TESSDATA = 'C:\Users\Exempel\Desktop\salmon\alpha-build-input\tessdata'
$out = Join-Path $env:TEMP 'salmon-cycle10-replay'
python -B isolation.py
python -B bench.py diagnose B --out $out
foreach ($split in 'history','dev','holdout') {
    foreach ($method in 'A','B','C') {
        python -B bench.py $split $method --out $out
        if ($LASTEXITCODE) { throw "Benchmark failed" }
    }
}
python -B score.py --out $out
python -B regions.py --out $out
~~~

Open regions.html locally to inspect original cropped source images and ledger rows. The viewer embeds all image data and loads no scripts, fonts or external assets. Prediction JSON contains original page coordinates in points, source-byte hashes, extracted strings and normalized amounts, scope keys, ledger dates, candidate deltas, reasons and retry outputs. Numerical inference is separate from the final readiness status. Legacy native comparisons retain their original page-level granularity. Raw metrics contain fictional identifiers only.

Compare statuses, deltas, counts and reasons to raw/score.json. Elapsed, CPU and peak RAM vary. The score command checks the frozen file inventory and source hashes before scoring. build.py documents fixture construction; replay the committed sources. truth.csv and annotations.json are used by scoring only. All material is synthetic. The development/rendering dependencies are local. No service, training or download is needed. Some Tesseract builds log small-component warnings during OCR; reported candidate and abstention results come from the returned evidence.

