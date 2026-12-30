# Norway Cycle 05

[Decision and Gemini handoff](DECISION.md) · [Protocol](PROTOCOL.md) · [Results](RESULTS.md) · [Adapter](ADAPTER.md)

## Local replay

Use a fresh scratch checkout with the existing [Cycle 04 Windows layout](../cycle04/README.md), system Python 3.12 and PyMuPDF 1.28.2. Restore the pinned 322be4a70244acd9e1036df7b788641b29064188 integration files in that scratch copy using the parent instructions. The research snapshot does not contain production sources. Keep the sibling no02-lab cache, pinned Rizzo checkout and isolated CPU interpreter. The inference path checks source cleanliness and model metadata plus six hashes from [versions.json](../cycle02/versions.json). No new required dependencies.

Work from evaluation/norway_intelligence/cycle05. Use an empty no05-lab beside the checkout, keep Python assertions on and stop on any nonzero exit. The scripts regenerate local artifacts and metrics. Local PDFs, OCR, model outputs, discarded-span metadata, decisions and private gold stay outside Git. Never publish those directories.

~~~powershell
$py = '../../../../no02-lab/env/Scripts/python.exe'
python -B -X utf8 regression.py
foreach ($g in 'dev','test') {
    python -B -X utf8 fixtures.py $g
    python -B -X utf8 prepare.py $g extract
    & $py -B -X utf8 prepare.py $g detect
    python -B -X utf8 run.py $g
}
python -B -X utf8 metrics.py dev test
python -B -X utf8 checks.py
python -B -X utf8 audit.py
python -B -X utf8 mandatory.py
python -B -X utf8 ../checks.py
~~~

The historical regression needs the original sealed no04-lab/test artifacts. Its initial checks compare the archived prediction, evidence and decision hashes. A fresh Cycle 04 rerun changes timings and output hashes. Use a separate scratch copy with its regenerated Cycle 04 seals to check logical parity, and label that run as a reproduction. The new panel and checks.py do not require historical output files. The original material is retained locally only.

## Files and checks

* fixtures.py renders separate templates and freezes source PDF and label hashes. prepare.py calls the existing page_lines path including Tesseract for image pages and the pinned four-thread ONNX classifier once per extracted text. The detector receives no labels, scenario indicator, language or family. The decision code uses only extracted lines, predictions, fixed evidence and native/scan status. Local file separation is procedural.
* regression.py checks the original five failures, all nonempty evidence and baseline masks, malformed offsets and confidence, missing output, zero-width content and Unicode whitespace. checks.py replays the old projector on the new panel and checks coverage totals, locked boxes, source hashes, cross-family separation, misleading labels and the UI grouping counterexample.
* metrics.py seals artifacts before opening test labels. The summary is derived from the page rows. LegacyInvalid marks pages containing discarded whitespace. Failures have no coverage credit. In a failed arm, numeric placeholders for unavailable decisions must never count as savings. No paired arm failed in this run. Timing-dependent seals are audit records for one run only.
* audit.py checks paired choices and the deceptive second private amount. mandatory.py replays C05 on historical evidence and verifies actual protected pixels. Prior checks use the existing Windows PDF fixture adaptations. No provider or product hooks are enabled.
