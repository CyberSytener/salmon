# Replay Norway Cycle 14

Experiment E compares manually mapped CSV and structured XML using the same reconciliation logic. Read [DECISION.md](DECISION.md) for the format decisions and [RESULTS.md](RESULTS.md) for the holdout denominators, conformance failures and resource measurements.

## Environment and setup

Run from this directory in the research checkout. The recorded Windows environment used Python 3.12.10, psutil 7.2.2 and PyMuPDF 1.28.2. The historical PDF regression uses PyMuPDF. The following PowerShell commands install the two XML libraries into the ignored research cache and download the pinned public validation material.

```powershell
python -m pip install --only-binary=:all: --no-deps --target .cache/lib lxml==5.4.0 saxonche==12.9.0
python -B prepare.py --download
```

[assets.json](assets.json) and [group-assets.json](group-assets.json) record the sources and SHA-256 digests. Setup extracts OASIS UBL 2.1 schemas and compiles the May 2025 CEN and Peppol Schematron rules locally using SchXslt and SaxonC. With the cache populated, `python -B prepare.py` repeats preparation offline. The worker checks the prepared validation files against [runtime-lock.json](runtime-lock.json).

## Offline replay

Use a separate output directory to preserve the published measurements. For the alpha check, set `$alpha` to a local checkout at the frozen alpha SHA in [PROTOCOL.md](PROTOCOL.md).

```powershell
$out = Join-Path $env:TEMP 'salmon-cycle14-replay'
$alpha = 'C:\Users\Exempel\Desktop\salmon\no08-research'
python -B checks.py
python -B regression.py
python -B ../cycle11/alpha_check.py $alpha
foreach ($split in 'dev','packs') {
    foreach ($arm in 'csv','xml') {
        python -B measure.py $split $arm --out $out
        if ($LASTEXITCODE) { throw "Measurement failed for $split $arm" }
    }
}
python -B score.py --out $out
python -B admission.py --out $out
```

The frozen inputs are under `dev/` and `packs/`. [freeze.json](freeze.json) records fixture hashes and [truth.tsv](truth.tsv) records manually specified outcomes. [shapes.json](shapes.json) bounds accepted field layouts. All financial identifiers and amounts in the panel are fictional.

Read [raw/score.json](raw/score.json) for the frozen numerical comparison and [raw/admission.json](raw/admission.json) for the final disposition of each XML bundle. The latter also checks the official SAF-T grouping pairs. The three numerical SAF-T proposals failed this check. Per-field source revisions, indexed XML paths and values are in [raw/packs-xml.json](raw/packs-xml.json). Financial proposals require the packet's explicit scope and local mandate. Human confirmation and accounting posting are outside this experiment.
