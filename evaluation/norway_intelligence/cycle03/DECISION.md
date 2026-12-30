# Salmon Norway Cycle 03 · Gemini decision

**Rizzo-PII — ADAPT. MiniLM — ADAPT.** Both decisions are limited to optional evidence for human review. Keep the existing default, mandatory findings, Community Packs and approval boundary. Neither configuration demonstrated both privacy and document utility. No release or autonomous disclosure recommendation.

[CPU and license inventory, contract proposal](ADAPTER.md) · [Reproduction and definitions](README.md) · [Gateway matrix](GATEWAY.md) · [Document rows](raw/documents.csv) · [Document categories by language](raw/documents-categories.csv) · [Latency and utility](raw/documents-summary.csv) · [Wire rows](raw/wire.csv) · [Wire categories](raw/wire-categories.csv)

## Document comparison

Final split only. Each candidate received identical native text, geometry, CPU rules and three Community Packs. All projected spans were eligible under the frozen merge. Precision and recall require exact projected category and token boundaries. Full ink coverage allows broad masks. Clean positives exclude the 12 controls.

| CPU path | Strict TP / FP / FN | Precision / recall | Full / partial / open fields | Clean positives /60 | Full names /120 | Detection p50 / p95 ms | Worker MiB |
|---|---|---|---|---:|---:|---|---:|
| N6 FP32 |116 / 276 / 304|29.6% / 27.6%|351 / 0 / 69|3|114|2477 / 2841|4849|
| Rizzo FP32 ONNX |378 / 190 / 42|66.5% / 90.0%|413 / 2 / 5|54|113|78 / 87|572|
| GLiNER reference |194 / 3 / 226|98.5% / 46.2%|200 / 0 / 220|0|118|152 / 184|3691|

| CPU path | Full names nb / nn / mixed, each /40 | Extra disjoint masks | Public words touched | Fees lost /72 | Deadlines lost /72 | Controls changed /12 |
|---|---|---:|---:|---:|---:|---:|
| N6 |38 / 38 / 38|34|439|0|0|12|
| Rizzo |36 / 39 / 38|155|176|72|72|12|
| GLiNER |39 / 40 / 39|0|3|0|0|0|

Rizzo's aggregate advantage came from amounts and dates. It fully covered 60 private amounts and 60 birth dates versus four and 53 for N6. It also covered every public fee and deadline. N6 often covered whole lines, explaining why it touched more public words despite fewer disjoint masks. GLiNER had the best name coverage but its narrow label set does not cover the full policy. Strict precision reflects scope and projected categories, including mislabeled or duplicate masks.

Rizzo missed five names entirely and partially masked two in six documents. All 216 test exports passed the submitted-mask verifier. Only the independent source-ink comparison revealed the outstanding coverage risk. No positive page in any arm achieved both full coverage and zero public-word loss under the strict utility metric. These results apply to single-page native synthetic layouts. They establish neither general PDF safety nor OCR performance.

Rizzo reduced measured median detection time about 32-fold relative to this CPU FP32 N6 implementation. Median time including extraction, export and verification was 232 versus 2628 ms. The comparison is specific to Torch FP32 and ONNX CPU, with some concurrent workloads. A quantized N6 deployment was not measured. Test Rizzo suggestions for missing private fields and ambiguous names, while sending contextual dates and amounts to review. Validate that narrower proposal on fresh families before adoption.

## Gateway comparison

MiniLM reduced requests with detectable direct identifiers to 20/60 from 50/60 for both Privacy Filter and the previous Salmon 4B callback. MiniLM preserved all public fee strings, removed every deadline and left 59 confidential amounts verbatim plus one fragment. **All 60 positive MiniLM requests still contained private material.** Use the candidate as an additional name signal only. Preserve existing financial and identifier protections. Independent mock audit details and cost are in [the Gateway report](GATEWAY.md).

The locally committed Gemini P0 fix could not be identified in the available repositories. At the final ref check, integration remained 322be4a70244acd9e1036df7b788641b29064188 and feat/nda-privacy-gateway remained 2f76725e5faaa4e6a1cf26f021afe9a483e61e94. No fixed-build regression or duplicate product work. Existing Evidence and Gateway pack checks, PDF V01–V05 with inherited Windows fixture substitutions, streaming aliases, hash joins and control totals passed.

## Boundaries and checkpoints

The test set comprises 72 synthetic documents and 72 paired prompts after six development cases. The 12 test families are disjoint from two development families. Fictional strings, shared templates, Norwegian-shaped invalid IDs, repeated names, automated label review without a second human and tiny language slices limit generalization. Cycle 01–02 supplied infrastructure and historical exclusions only. Do not reuse these cases as a fresh holdout. No evidence yet that targeted training is needed before testing existing context and review mechanisms.

* Approved research base [5387aa96cf50510bb3e9fda7a3a9b230650c4fe4](https://github.com/CyberSytener/salmon/commit/5387aa96cf50510bb3e9fda7a3a9b230650c4fe4)
* Frozen protocol [0d7df75e5c73b712f0170d434ab66f5a1e2551eb](https://github.com/CyberSytener/salmon/commit/0d7df75e5c73b712f0170d434ab66f5a1e2551eb)
* Gateway [aa42afe22cecfa2a47edd9b1c1434c8b711a9874](https://github.com/CyberSytener/salmon/commit/aa42afe22cecfa2a47edd9b1c1434c8b711a9874)
* Final measurement snapshot [3ad13dd169ca9dcdc944687cff751be1cd8d43fd](https://github.com/CyberSytener/salmon/commit/3ad13dd169ca9dcdc944687cff751be1cd8d43fd)
* The delivery SHA is the commit adding this report. Recover it with `git log --diff-filter=A -1 --format=%H -- evaluation/norway_intelligence/cycle03/DECISION.md` from the repository root.

No production edits, new dependencies in product code, weight updates, enables, merges or external document dispatch.
