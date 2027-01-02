# Replay Cycle 09

From this directory on Windows use Python 3.12 with the already-installed PyMuPDF 1.28.2 and psutil 7.2.2. Point C09_TESSDATA to the existing local directory containing nor.traineddata (scored SHA-256 0451eb4f8049ae78196806bf878a389a2f40f1386fe038568cf4441226ba6ef2). Without it, scans still route to review and OCR counts and costs change. Keep network access disabled. No install or server startup is needed in the scored environment.

~~~powershell
$env:C09_TESSDATA = 'C:\Users\Exempel\Desktop\salmon\alpha-build-input\tessdata'
$out = Join-Path $env:TEMP 'salmon-cycle09-replay'
python -B isolation.py
python -B run.py baseline --out $out
python -B run.py adapted --out $out
python -B run.py score --out $out
~~~

Compare score.json to raw/score.json. CPU, elapsed and peak process memory vary. Use the committed PDF/CSV originals; fixtures.py documents their construction and refuses to replace an existing client folder. freeze.json verifies the complete source inventory before evaluation. truth.csv is opened only by the scorer. The hand-authored assertions, generator and frozen PDFs are in checkpoint 7f6f5d6. The scorer verifies citations against original files and expected location sets. Hashes identify revisions, not authenticity. Baseline findings use the same source inventory for comparison. Read RESULTS.md as the local working paper; raw/*.json contains only synthetic metrics, locations and findings.

