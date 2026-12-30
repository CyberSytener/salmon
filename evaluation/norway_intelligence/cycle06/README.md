# Norway Cycle 06

[Decision](DECISION.md) · [Disclosure policy](CONTRACT.md) · [Pre-run protocol](PROTOCOL.md)

Research branch research/norway-document-intelligence. Verified base 1b3a77d1fd986572666dc4a038d78270b3c861ca. Frozen scenarios and independent orders 23e97b1f38d8c66f606e4582d708e1bda9c700b2. Prototype and threats c438b87c83c5ab92c077b82cc62db31909eedc2e. Paired results and historical replay 7a6e295256eb04fbe8f9e3a72ab0992a833e318f. Resolve the report commit with git log -1 --format=%H -- DECISION.md from this directory.

## Verify published data

Run `python -B -X utf8 audit_results.py` with standard Python and assertions enabled. It checks all 24 paired rows and safety totals without model files or private annotations. Missing count keys are zero. Public codes f, d, o, n and r mean fee, deadline, organization, public person and registration. Each arm uses the same underlying model pass.

## Local reproduction

Use the [Cycle 05 setup](../cycle05/README.md) in a scratch Windows checkout with LF files, restored integration snapshot 322be4a70244acd9e1036df7b788641b29064188 and existing sibling lab directories. Keep the pinned local Rizzo ONNX revision 8cc0815c52357cb9ff58cb08f139115a9d2e43c5 and source 2f3fc39d7cf24b7c704265813e8d733626363fc9. detect.py checks the previous six artifact hashes, revision metadata and clean source. Keep hooks disabled. No downloads or new dependencies. Run here in PowerShell and stop on errors.

~~~powershell
$py = '../../../../no02-lab/env/Scripts/python.exe'
python -B -X utf8 fixtures.py
& $py -B -X utf8 detect.py
python -B -X utf8 threats.py
python -B -X utf8 revision_test.py
~~~

The above tests need no scoring labels. The following local evaluation requires the original no06-lab/score.key and historical no04-lab and no05-lab artifacts for replay. The scoring key is a separate JSON map of page ID to ordered one-character labels, with x for protected values and public codes as above. It is checked by SHA-256 after decisions. Private annotations and lab files are excluded from publication. Independent relabeling is a separate reproduction. Do not bypass the digest or reissue grants to make a replay pass.

~~~powershell
python -B -X utf8 compare.py
python -B -X utf8 replay.py
python -B -X utf8 audit_results.py
python -B -X utf8 ../cycle05/checks.py
python -B -X utf8 ../checks.py
~~~

The scorer caches identical box sets per page and verifies each distinct local PDF with Salmon's verifier and the Cycle 05 source-ink pixel test on complete value rectangles. Full means every source ink pixel covered, open means none covered. Historical checks use original annotated regions. The test does not establish semantic completeness outside the inventory. Timing and peak working sets vary. Never publish local renditions, caches, predictions or weights.
