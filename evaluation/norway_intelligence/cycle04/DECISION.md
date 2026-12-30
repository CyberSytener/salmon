# Norway Cycle 04 · Rizzo evidence and contextual policy

**ADAPT for optional, review-gated research only.** The policy met the frozen improvement threshold on the 49 valid pages. It preserved more public amounts and deadlines without losing a mandatory mask or leaving an uncovered private field outside review. **Do not enable automatic release.** Almost every page needs review, all public controls changed and five pages failed model-output validation. The stricter utility gates in the supplied research report failed.

[Protocol](PROTOCOL.md) · [Matrix with language and status slices](raw/matrix.csv) · [Sanitized page metrics](raw/documents.csv) · [Reproduction](README.md) · [Evidence adapter](adapter.py)

## Primary comparison

Identical ONNX predictions, native lines, PDF geometry, CPU rules and three Community Packs. Of 54 new fictional pages, 49 passed projection without intervention. These include 41 positive pages and eight controls. Public values count as preserved only when no reference ink was masked.

| Valid pages only | Raw candidates | Pending preview | Simulated confirm-all |
|---|---:|---:|---:|
| Private fields full / partial / open |205 / 0 / 0|171 / 0 / 34|205 / 0 / 0|
| Complete positives /41 |41|24|41|
| Public amounts preserved /49 |0|49|41|
| Deadlines preserved /49 |0|49|41|
| Public organizations preserved /49 |0|49|30|
| Registration numbers preserved /49 |0|0|0|
| Mandatory fully covered /41 |41|41|41|
| Changed controls /8 |8|8|8|
| Outstanding review groups |0|163|0 by simulation|
| CPU detection and policy p50 / p95 ms |88.98 / 108.30|89.02 / 108.36|same policy|
| Peak inference worker MiB |573.9|573.9|573.9|

Pending had 17 open birth dates and 17 open private amounts. Each had a queued covering region. **Pending pages are blocked.** The 163 review groups spanned 47 pages, including 77 with contextual or category conflicts. Simulation accepted all queued masks without consulting gold. No person adjudicated cases and no time saving is claimed. Confirming everything recovered all private fields while retaining 83.7% of fees and deadlines, an 83.7 percentage point gain for each class. The accounting pack supplied a non-review registration mask on every control. This is a concrete utility conflict with the retained baseline. It is distinct from the mandatory identifier rule.

### Detector versus export

On valid pages Rizzo alone covered all 205 private character ranges, with 202 exact typed private spans. Across private and public targets 376 of 401 had exact typed bounds, from 429 predictions (87.6% precision, 93.8% recall). This measures endpoint and type match after whitespace trim. It does not measure whether masking is justified. All 131 fixed baseline regions were retained, including 41 mandatory. Every submitted-mask invariant passed. Independent source-ink comparisons yielded the table above.

### Blocked pages and sensitivity analysis

The frozen adapter stopped on whitespace-only BIO output. Six empty-after-trim labels occurred on five pages (three Nynorsk, two mixed). The diagnostic runner added after freeze records PROCESSING_FAILURE and keeps the release block. It reuses the same predictions and frozen policy, omitting only whitespace-only geometry from local diagnostic previews. No page was relabeled. No threshold changed. These five pages cannot count as successful product processing.

Across all 54 diagnostic pages, 411/441 typed spans were exact, including 222/225 private. Raw fully masked 225/225 private fields. Pending left 36 open, all queued, across 179 groups on 52 pages. Simulated results were 225 full, zero partial, zero open, 45/45 mandatory, 45/54 public amounts and 45/54 deadlines preserved. All nine controls changed. Of 216 public reference fields, 93 were touched in simulation. This already fails the public-utility objective by a wide margin. A field count differs from a pixel percentage.

## Evidence and boundary conditions

* [Rizzo v1.5.0](https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B/tree/8cc0815c52357cb9ff58cb08f139115a9d2e43c5) matched local Hub metadata at 8cc0815c52357cb9ff58cb08f139115a9d2e43c5. The clean [upstream source](https://github.com/Rizzo-AI-Academy/rizzo-pii/blob/2f3fc39d7cf24b7c704265813e8d733626363fc9/src/app/onnx_ner.py#L56-L145) was 2f3fc39d7cf24b7c704265813e8d733626363fc9. Six files including ONNX external data and tokenizer matched the [SHA-256 inventory](../cycle02/versions.json). The CPU classifier returns BIO groups, offsets and mean token confidence. No upstream application masking or alias logic was imported.
* The existing [Evidence contract](https://github.com/CyberSytener/salmon/blob/322be4a70244acd9e1036df7b788641b29064188/outputs/redactor/evidence_contract.py) supplies adaptation, mandatory precedence and conflict review. Each candidate preserves raw and trimmed offsets, normalized page box, native dependency group, uncalibrated confidence, tag and revisions. Missing output, invalid span and nonfinite score checks retained baseline protections and blocked processing. Pin failures stop the run. There is no provider client or release path.
* [Salmon N6](https://github.com/CyberSytener/salmon/blob/322be4a70244acd9e1036df7b788641b29064188/evaluation/small-qwen/engine.py#L27-L42) uses a causal backbone with one forward pass per field batch and reads digit logits. It does not generate answers autoregressively. Cycle 03 timing involves different runtime, precision, field batching and token workloads. It cannot isolate an architectural cause. No N6 rerun.
* [Upstream notices](https://github.com/Rizzo-AI-Academy/rizzo-pii/blob/2f3fc39d7cf24b7c704265813e8d733626363fc9/THIRD_PARTY_LICENSES.md) describe MIT source and model declarations and AGPL distributed application binaries. Redistribution remains unresolved for derived ONNX artifacts, the Gemma-derived tokenizer chain, exact training mixture, DeepMount rights and Ai4Privacy attribution and Llama-related terms. No weights or third-party code accompany this handoff.

## Next decision

Keep the model optional. First establish a reviewed whitespace-span handling rule and resolve whether publicly registered company numbers may be treated differently under pack policy. Retain mandatory protections. Test on separately authored layouts with multiple values per line and contradictory cross-line context. The current single-field synthetic templates share cue vocabulary with the policy. No evidence here warrants fine-tuning or claims about real scans.

Base 3ac879734cab42ba475131518b7c3b747854add8. Freeze 69628f340bdf4ed01125888da7ea615bc894da75. Measurements c870ccb1b9eca2eef209f78d288661d92851a6c2. The supplied Deep Research reference was read locally (SHA-256 eabc2a1de2675c5b365683eb727dc0b018dd2ef2b645d0f84d280082dccd1f20). Production, branches outside research, hooks and Gateway P0 were untouched.
