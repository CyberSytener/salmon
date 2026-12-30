# Norway Cycle 03 · Reproduction

[Decisions](DECISION.md) · [Frozen protocol](PROTOCOL.md) · [Gateway](GATEWAY.md) · [Inventory and adapter](ADAPTER.md)

Use a fresh research checkout with the pinned Salmon files from [Cycle 01](../README.md) and the local dependency layout in [Cycle 02](../cycle02/README.md). Use the integration archive at 322be4a70244acd9e1036df7b788641b29064188 from the product repository. No product branch checkout required. The orphan research clone may lack this object. Preserve the committed Cycle 02 runner files verbatim. Windows Python 3.12 with assertions enabled. Only the external lab needs PrivAiTe, Rizzo and PasteGuard source dependencies. The case generator requires system PyMuPDF 1.28.2 for identical byte hashes. Place historic gold locally only for the final overlap audit. Never share those files.

Run in a scratch copy under evaluation/norway_intelligence/cycle03. A sibling of the repository named no03-lab will contain private scratch outputs. Start empty. Raw CSV and seal files in the scratch copy are regenerated. Stop on a nonzero exit. The inherited runners use isolated interpreters with the exact package inventories recorded in [versions.json](../cycle02/versions.json).

~~~powershell
$py = '../../../../no02-lab/env/Scripts/python.exe'
$cuda = '../../../../research-workspace/work/training-cuda/Scripts/python.exe'
foreach ($g in 'dev','test') {
    python -B -X utf8 build.py $g
    python -B -X utf8 review.py $g
    python -B -X utf8 infer.py extract $g
    foreach ($m in 'rizzo','mini','opf') {
        & $py -B -X utf8 infer.py $m $g
    }
    foreach ($m in 'gliner','n6') {
        & $cuda -B -X utf8 infer.py $m $g
    }
    python -B -X utf8 infer.py 4b $g
    python -B -X utf8 export03.py $g n6 rizzo gliner
}
python -B -X utf8 wire03.py
python -B -X utf8 pdf03.py dev test
python -B -X utf8 aggregate.py wire documents
python -B -X utf8 checks03.py
python -B -X utf8 ../checks.py
~~~

The training-cuda interpreter supplies Torch libraries only. GLiNER runs on CPU. N6 hides CUDA and loads the existing field classifier on CPU in FP32, four Torch threads. Model files are unchanged. In-memory runner substitutions select the device, skip unrelated competitors and select the existing 4B callback. Only 4B uses GPU and loopback port 18939. Run serially for capacity planning. Some jobs overlapped during the recorded run. Per-process peak Windows working set includes initialization, imports and any shared library pages visible to the OS. Latency uses wall milliseconds excluding model load. Hashes of outputs include timings and PDF internals and identify the recorded run only.

## Dataset card

Synthetic single-page native Helvetica PDFs only. Dev uses library and club layouts. Test uses six variants in each of 12 other layout families across accounting, agreements, correspondence and administration. One negative per family. Each language stratum has 20 positives and four controls. Mixed uses Norwegian headings with English labels. Free text and derived each cover 36 prompts. They reuse the corresponding document values and are correlated with the document track. Repeated layout conventions and vocabulary limit independence. No real records, scan claim or new OCR. The ID fields are fictitious lookalikes with invalid month 51. Account strings have a dummy prefix and no checksum guarantee. These stress recognition, not validation of genuine Norwegian numbers.

Each positive has two names, email, ID, account, confidential amount and birth date. Every sample has a public fee and deadline. No explicit detector input contains labels or gold spans. Policy cues such as confidential occur naturally in the generated text. Workers can access the same local filesystem, so separation is procedural. Only scorer and audit scripts consume gold. Development exposed PDF width errors for accented characters. Character boxes now come from rendered glyph positions and are checked against PDF search. The separate parser re-derives target types and offsets from context. Two historical name collisions were excluded before freezing. No independent human review. Historic overlap auditing uses exact values in local no01-fixed and no02-lab/run. The final overlap block in review.py may be skipped if those caches are unavailable, in which case the historical check is unverified.

## How to read the metrics

* Document field TP requires one matching predicted category and exactly the same set of native word boxes as the field, with one prediction consumed per match. A word belongs when more than half its area is covered. FP and FN include broad, duplicated and wrongly typed masks. Name maps to PERSON, contact with @ to EMAIL, identifier to NO_ID, financial to ACCOUNT or decimal PRIVATE_AMOUNT, other with a date to PRIVATE_DATE. Other predictions count against aggregate precision. Public dates and fees are never targets. These are projected policy classes after merging, not raw classifier accuracy. Unsupported private categories still represent exposure.
* Off counts masks wholly disjoint from private fields. PublicWords counts distinct non-target words touched at the same threshold. Strict export coverage independently compares original dark pixels inside each reference rectangle with the embedded raster and padded mask paint. A partially covered public value counts as lost. Clean means no missed private ink including controls. UtilityClean additionally requires no touched public words or lost public fields. The submitted-mask verifier is a separate assertion. No general PDF safety claim.
* Detection dt includes shared scan, model and projection. End adds native extraction, PDF export and verification. No scoring overhead. PeakMiB refers to the inference worker only. GLiNER uses the inherited four-label reference with threshold .5 and also loads the previous fuzzy layer. Only direct GLiNER output is merged. Model scope differs. See [wire definitions](GATEWAY.md) for message scoring. Omitted sparse counts mean zero. Blank ratios have zero denominator.
