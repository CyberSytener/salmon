# A • PARTIAL GO for offline testing only

python -B arbitration.py. C candidate keys frozen. A1 replays policy.decide with the original selective scores, all resulting keys verified inside C. Mandatory rules bypass voting. Evidence uses opaque ordinals, raw uncalibrated class scores, metadata context and disagreement within one dependent parse. Unobserved checks, geometry and per-field time are null. No independent-vote assumption.

| Variant | FN | FP | Review |
|---|---:|---:|---:|
| A0 C | 4 | 327 | 0 |
| A1 B | 14 | 107 | 0 |
| A2 metadata veto for optional candidates | 4 | 98 | 0 |
| A3 weighted .55 small / .45 medium plus veto | 31 | 98 | 0 |
| A4 logistic | 11 | 66 | 0 |
| A5 depth 3 | 56 | 116 | 0 |
| A6 stacked | 58 | 66 | 0 |
| A7 calibration winner with abstention | 56 | 327 | 23.7% |

A2 uses existing policy.metadata plus the Russian equivalent for manual, after examining development errors. 229 fewer FP (-70.0%) than C and zero new misses here. Remaining 98 are single-word predictions. A blanket veto on single words would endanger names. Even public labels can contain private values. The negative control in test_evidence exposes this. Do not deploy the veto.

Outer tests leave each inferred language out. Next language calibrates the threshold to the minimum observed positive score. Third trains, excluding reconstructed base-train fields and exact candidate inputs in calibration or test. None of the optional positive-union candidates match reconstructed base training inputs, though many public inputs outside C do. A6 trains its meta-logistic model on four internal folds grouped by identical field input, not independent suppliers. Frozen LoRA predictions are not retrained OOF. This does not establish absence of pretraining leakage. A7 selects by calibration FN, FP, simplicity and keeps disputed candidates for review when metadata or low score triggers refusal. Review receives no correctness credit. Calibration winner fails to transfer in English. Scores, groups, thresholds and candidate counts in arbitration.json.
