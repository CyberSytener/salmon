# Baseline b7b4e38

Independent reconstruction and the unchanged benchmark reproduce all control pairs and category F1 (baseline_reproduction.json). HEAD and branch checked, main working copy contains separate edits. All 21 first-cycle files retained. Run python -B error_overlap.py and python -B metric_tests.py here.

Unit is document, line, exact value. Equal strings on different lines are distinct. Within-line repeats collapse without offsets. No duplicated field or gold keys, no repeated gold across lines in general. A wrong kind counts as one FP and FN only for classification. Detection ignores kind. All targets treated as critical. Review retains the measured prediction. Opaque IDs hash collection and ordinal positions only.

7357 uncovered occurrences, 6621 document-distinct inputs, 2214 globally distinct. 298 unique escalations. One top-class difference between selective and full medium batches, so B must use selective cache. Stage counts are logical requests, not wall time. Feature extraction measured separately. H can choose rules alone on a document and optimizes errors then requests, using gold only retrospectively.

No gold or filename enters Cycle 01 structural features. The language fold is inferred from text and correlated with template. Cross-language training excludes identical header signatures but cannot exclude translated templates. Reconstructed run.py filter on data.json finds 633 repeated training-field occurrences, no document entirely composed of seen fields. The weights have no verifiable full pretraining lineage. Thus this is development even after exclusion.
