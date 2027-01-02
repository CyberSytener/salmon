# Diagnostic bounds

Run python -B oracles.py. All choices preserve rules. Text costs are document-distinct stage inputs. Gold is available only to the evaluator. Each action set minimizes FN then FP then wrong category then requests. B 14/107 (7347 requests), C 4/327 (13242).

| Bound | FN | FP at that FN | Requests | FN/FP saved vs B | vs C |
|---|---:|---:|---:|---|---|
| H1 choose one of five original routes per document | 4 | 10 | 6179 | 10/97 | 0/317 |
| H2 retain only correct optional keys from C and select best offered kind | 4 | 0 | 13242 | 10/107 | 0/327 |
| H4 H1 restricted to at most B's field budget on that document | 8 | 7 | 6136 | 6/100 | -4/320 |

H2 still has one wrong category. H4 uses a retrospective cap, no claim of latency optimality. H3 partial on a different domain only. Intersect archived B and blank-template delta failures for 42 IRS targets. Zero common misses versus two B failures, no exact minimum FP, missing complete candidate timings and comparable C outputs. No additional source for general. Acquisition cannot be inferred from the text bound. See adaptive experiment for direct export validation and benchmarks for empirical Pareto comparisons. No fictitious latency assigned to an omniscient choice.
