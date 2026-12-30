# Norway Cycle 02 · Gemini handoff

**P0 Gateway remains open. No configuration approved for automatic disclosure.** Study and test open implementations before designing a new detector. Require a measured gap, compatible terms and offline failure tests before integration.

Parent [Cycle 01](https://github.com/CyberSytener/salmon/commit/ff7d347b0c616065a77e53f9d45c84f397c90c39) is regression evidence only. Integration [322be4a70244acd9e1036df7b788641b29064188](https://github.com/CyberSytener/salmon/tree/322be4a70244acd9e1036df7b788641b29064188) uses [SAAP handoff 62752001e86fa4d70c68979561d22faaba2ece1c](https://github.com/CyberSytener/salmon/tree/62752001e86fa4d70c68979561d22faaba2ece1c). Research branch only. Evidence, approval digest, mask verifier and built-in packs unchanged. All hooks DISABLED. No weights trained, production edits, MG6, router changes or merges.

[Reproduction and dataset](README.md) · [Reuse matrix](MATRIX.md) · [All languages and categories](raw/summary.csv) · [Wire audit](raw/wire.csv) · [Pins and sizes](versions.json)

## Gateway · INCONCLUSIVE

Each cell counts mock requests with at least one whole value or recognizable fragment. Denominators exclude negative prompts. Amount loss includes negatives. Every Salmon document request returned REVIEW and the harness explicitly simulated approval with the exact hash to exercise dispatch. These are residuals after simulated review. No autonomous transmission was observed or tested.

| Local path | Pilot /6 | Documents /21 | Free text /30 | Public amounts lost, documents /24 and free /36 | Document p50 ms |
|---|---:|---:|---:|---:|---:|
| Salmon stock |6|21|30|0 + 0|2.8|
| Salmon callback + 4B |4|17|24|0 + 0|1319.6|
| PasteGuard components |6|18|23|0 + 0|352.8|
| PrivAiTe + OPF Q4 |2|12|6|4 + 0|76.9|
| PrivAiTe + MiniLM int8, supplemental |1|0|4|21 + 9|6.4|

Stock recorded zero live inspections in 66 requests. [Gateway](https://github.com/CyberSytener/salmon/blob/322be4a70244acd9e1036df7b788641b29064188/outputs/redactor/nda_gateway.py#L1385-L1406) passes strings to [model_chunks](https://github.com/CyberSytener/salmon/blob/322be4a70244acd9e1036df7b788641b29064188/outputs/redactor/server.py#L369-L382), which expects text and spans. The research callback supplied empty spans and recorded 66 live inspections. On free text it left 34 whole targets. MiniLM left two whole targets and two fragments. All three competitor configurations restored 66/66 single-message echoes. Reversibility can coexist with leakage.

Next P0 work should independently test blocking on unavailable inspection, approval after content changes, nested tools, RAG, streaming, alias collisions and ambiguous names. Preserve Evidence provenance and per-request mappings. Retest MiniLM on a fresh corpus with amount preservation and explicit human review. No production fix in this branch.

## Detection · ADAPT Rizzo for further evaluation

Native text, 24 pages, 21 positives. Common includes PERSON, EMAIL and PHONE. Extended adds street address. Documents count those without a common miss including three negatives. Public words are touched non-target tokens on the extended track, common only for Presidio.

| Method | PERSON nb / nn / en out of 14 each | Common /84 | Extended /105 | Docs /24 | Common char P / R / F1 | Public words | p50 / p95 ms |
|---|---|---:|---:|---:|---|---:|---|
| N6 |14 / 14 / 14|84|105|24|.739 / 1 / .850|63|92 / 163|
| Presidio |13 / 13 / 7|75|n/a|16|.941 / .918 / .929|11|10 / 11|
| GLiNER |14 / 14 / 13|83|104|23|1 / .990 / .995|0|123 / 135|
| OPF |11 / 9 / 14|74|91|16|1 / .896 / .945|4|78 / 88|
| Rizzo |14 / 14 / 14|84|105|24|1 / 1 / 1|3|60 / 72|

Rizzo warrants another blind CPU evaluation. Its narrow Norwegian sample ties N6 for coverage and preserves more context. N6 frequently marks a whole sentence. GLiNER has slightly higher extended character F1 (.9958 versus .9955) with one missed name. No general Norwegian model selection follows from these related templates. N6 uses GPU plus rules, competitors use CPU.

## OCR · KEEP SALMON for this workload

Same N6 across engines. Pilot has 30 targets including 12 names. Final has 105 including 42 names.

| OCR | Text / names / located | Strict full / partial | Public words | p50 / p95 ms | Peak OCR MiB |
|---|---|---|---:|---|---:|
| O0 pilot |25 / 10 / 25|30 / 0|18|151 / 195|122|
| O1 pilot |26 / 8 / 26|16 / 14|18|2810 / 2967|748|
| O2 pilot |26 / 8 / 26|28 / 2|18|337 / 553|398|
| O3 pilot |26 / 10 / 26|30 / 0|18|402 / 474|403|
| O0 final |77 / 31 / 77|105 / 0|70|155 / 168|151|
| O3 final |79 / 31 / 79|105 / 0|70|349 / 494|434|

O3 gained two strings without improving name recovery or coverage. Both had three masks disjoint from all targets. Median combined times were 426 and 599 ms. Simple scans can be masked via context even when transcription fails.

## PDF products · INCONCLUSIVE

All 102 N6 exports passed the submitted-mask verifier including 14 partial O1 targets and two partial O2 targets found independently. Native N6 covered 105/105 with zero disjoint masks. Rizzo native ONNX plus its PDF writer produced 24 outputs including masks on public text. Its residual check and independent extracted-text search found zero remaining targets. This leaves raster appearance, hidden objects and OCR unresolved. No equivalent black-ink score for replacement text. Full UI, DocCloak and doc_redaction pipelines remain unmeasured.

Local checks passed for hashes, splits, packet counts, coverage totals, Evidence, Gateway packs, V01–V05 and streaming alias restoration using the parent Windows fixture adaptations. No V06/V07 claim.
