# Replay Cycle 13

From evaluation/norway_intelligence/cycle13 on Windows, use the existing Python 3.12.10 environment with psutil 7.2.2 and PyMuPDF 1.28.2. Allocation uses standard-library CSV, Decimal and bounded enumeration. It imports the existing revision helper from Cycle 10. PyMuPDF is already in that module's import path and is used by the historical regression. No model, OCR, solver installation, service or credentials are required.

~~~powershell
$out = Join-Path $env:TEMP 'salmon-cycle13-replay'
python -B checks.py
python -B regression.py
foreach ($split in 'dev','packs') {
    foreach ($method in 'A','B') {
        python -B measure.py $split $method --out $out
        if ($LASTEXITCODE) { throw "Measurement failed" }
    }
}
python -B score.py --out $out
if ($LASTEXITCODE) { throw "Scoring failed" }
~~~

Compare score.json with raw/score.json excluding timing and process memory. checks.py runs dev-only positive/negative, two-plan, search exhaustion and isolation checks. regression.py runs the original Cycle 12 global workers in temporary directories and compares complete findings with their frozen outputs. To replay the focused product contract check, use a local Git repository containing frozen alpha 52203d5d826c459045f7cbdf5fd9f093d06fe81d.

~~~powershell
python -B ../cycle11/alpha_check.py C:\Users\Exempel\Desktop\salmon\no08-research
~~~

## Reading a proposal

Each fictional folder supplies a scope manifest, invoice opening balances, receipts, credits and optional advice. CSV rows count the header as row 1. Each evidence key resolves to its source filename, full SHA-256 revision, row and original fields; scope.json is cited at file/field level. Every proposed application has event ID, invoice ID, positive application amount, currency and direct citations. allocation_context gives the complete set of jointly relevant inputs, including other constrained payments and competing invoices. Invoice and event residuals include their own source references. The sign of an unused credit remains negative.

CLEAR, GAP and HOLD are local machine states. HOLD contains no applications, and null residual maps indicate that post-application balances have not been established. Exactly duplicated input occurrences keep both citations. Never interpret an unresolved revision as an approved amendment or use an unapplied balance as a posting.

The scorer alone reads truth.tsv and freeze.json. Replay committed inputs; fixtures.py documents construction and refuses to overwrite the frozen holdout. Predictions and metrics contain only fictional identifiers. The allocation profile deliberately starts from structured source rows; Cycle 12 PDF extraction was preserved and tested separately.

[Protocol](PROTOCOL.md) · [Decision](DECISION.md) · [Results](RESULTS.md) · [Raw outputs](raw)
