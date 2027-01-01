# Cycle 08 reproduction

[Decision](DECISION.md) · [Frozen protocol](PROTOCOL.md) · [Measurements](RESULTS.md) · [Sanitized rows](raw/)

From evaluation/norway_intelligence/cycle08 run `python -B -X utf8 audit08.py` to verify published totals and compute percentiles with the standard library. A passing audit verifies the reported adverse results, including the unheld miss.

For a complete offline run use the existing Windows Python 3.12 Salmon research environment and assertions enabled. Create a clean sibling no08-pin detached at 56be41b362887000ec59b48e41a472998fa1bdb2 with Git LFS smudging disabled. Use the existing local sibling no07-lab containing Cycle 07 captures for regression.py. No captures are required for the fresh runs. Do not publish the lab directories. No new packages, provider accounts, local model or network inference are needed.

~~~powershell
python -B -X utf8 regression.py
foreach ($arm in 'A','B','C','D') {
    python -B -X utf8 evaluate.py $arm
    if ($LASTEXITCODE) { throw 'Incomplete arm' }
}
python -B -X utf8 audit08.py
git log -1 --format=%H -- DECISION.md
~~~

The [baseline harness](policy08.py) calls the pinned Gateway replacement collector and actual pseudonym substitution, with amount masking on and model inspection omitted. It restores applied aliases to recover positions and checks reconstruction. Product registration collapses whitespace while substitution searches the original representation. A registered alias alone does not prove a source occurrence was replaced. This test does not run Gateway approval, execute or transport.

[Financial evidence](financial.py) scans original Python strings up to 8,192 characters and 1,024 per line. It stores half-open code-point offsets, line, SHA-256 revision, Decimal and evidence reason. Only matched numeric text is normalized. B uses nearby currency markers, C adds short labels, preceding labels and pipe-delimited column headers. OCR O/zero and ambiguous separators remain uncertain. This is a bounded heuristic. Cross-line adjacency, unsupported formats, currencies and unseen labels remain risks.

The simulated review workspace is separate from isolated Gateway baseline workspaces. D reuses Cycle 06 Context, Occurrence, Order and validate, with one text page, no PDF geometry and a local preview purpose. The registry is a trusted fixture. No identity service or live grant store is implemented. The scorer runs after the plan. Its field positions and confidentiality categories never enter detection. All added unresolved occurrences hold the request. An existing mask cannot be removed. No provider binding changes were made.
