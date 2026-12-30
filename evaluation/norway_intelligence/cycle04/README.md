# Norway Cycle 04 · research reproduction

[Decision](DECISION.md) · [Protocol](PROTOCOL.md) · [Matrix](raw/matrix.csv) · [Document counts](raw/documents.csv)

Use the [Cycle 03 layout](../cycle03/README.md) on Windows with assertions enabled. Prepare the integration archive from 322be4a70244acd9e1036df7b788641b29064188 in a scratch research checkout. Use system Python 3.12 and PyMuPDF 1.28.2 for stable PDF hashes. The sibling no02-lab must contain the isolated ONNX CPU environment, clean pinned rizzo-pii checkout, local rizzo-pii-0.3B.json Hub metadata and model files as in [the version inventory](../cycle02/versions.json). No Torch, GPU or cloud inference required. Run from evaluation/norway_intelligence/cycle04 with a fresh sibling no04-lab workspace outside Git. Stop on any failed process.

~~~powershell
$py = '../../../../no02-lab/env/Scripts/python.exe'
foreach ($g in 'dev','test') {
    python -B -X utf8 panel.py $g
    & $py -B -X utf8 detect.py $g
    python -B -X utf8 run04.py $g --diagnostic
}
python -B -X utf8 score04.py dev test
python -B -X utf8 checks04.py
python -B -X utf8 ../checks.py
~~~

Without --diagnostic the runner stops on invalid detector output. Six whitespace-only spans on five test pages triggered this behavior. The diagnostic flag allows only those empty-after-trim predictions to be counted separately and omitted from geometry. It retains the original blocked flag. Any other projection failure stops evaluation. No pending or simulated output is releasable. Reuse of stale intermediate files is unsupported. The scripts overwrite local diagnostics and raw research metrics. Retain source inputs, gold, detections and exported pages locally only. Seal hashes include variable timings and generated output bytes.

## Panel and measurement

Six development pages and 54 final pages use disjoint synthetic families and values. Each test family has five positives and one public control. Each language stratum has 15 positives and three controls. Mixed uses Norwegian titles and administrative terms with English labels. Families vary order and placement but share field cues, one value per line and fixed punctuation patterns. IDs use an invalid month. Accounts and registration numbers use the existing Norwegian check functions on artificial numeric ranges. They are neither issued-record lookups nor proof of real identities. Public registration numbers intentionally conflict with baseline protection. Ambiguous and contradictory labels have assigned synthetic privacy intentions. No human adjudication, scans, natural correspondence or independent template authors.

The detector consumes only extracted text. The adapter receives text, native line positions, source ID and predictions. Labels remain in a separate local file until scoring. This is process discipline, not filesystem isolation. No threshold changes after the freeze. The 0.8 cutoff uses uncalibrated scores. A public suggestion requires a complete allowlisted label and value pattern, no overlap with other evidence and no conflict. Low scores, ambiguous context, category conflict and incomplete names can require review. Context is local to one line. A missing span may produce no review item.

* Detector recall counts private fields whose full character range is covered by the union of predictions irrespective of type. Exact matches require typed half-open endpoints after trimming outer whitespace. FULLNAME, ID_DOC, IBAN, PIVA, ORG, AMOUNT and DATE map to person, ID, account, registration, organization, amount and date. Both public and private instances are detection targets. A semantically different label can cover text without earning exact credit.
* Raw masks every projected model candidate. Pending shows suggested masks plus existing protections. Review-only regions may remain visible in that blocked preview. Simulated adds every queued box, never consults labels and is a conservative what-if. Groups count merged review units, including conflicts on already masked values. Unprotected counts imperfectly covered private fields lacking a single queued region covering at least 99% of the box in pending. It is a geometric screen. Confirm the simulated pixel outcome too.
* Mandatory is the contract flag. Fixed includes every original non-review mask, including packs. The harness checks their inclusion separately. Full requires every dark source pixel within the reference region to be black under actual mask paint in the exported embedded image. Partial covers some, open covers none. Public preservation requires open. Controls change with any mask. The submitted-mask invariant is checked separately.
* Matrix lang values valid and blocked are status subsets of all, alongside language subsets. Absent event counts mean zero. dt is wall milliseconds for ONNX with truncation precheck, baseline, projection and decision. Export includes verification. Simulation shares policy timing. Peak MiB is cumulative inference process working set. Separate export process and model startup are excluded from per-page detection time. No human timing inference.
