# Address expansion • PARTIAL GO / SHADOW_READY

All four H1 omissions had a bare three-token value. House number followed the street name, without a field label. The value was intact. Both models chose public with top scores above 0.87, the smaller above 0.99. Missing label, no postcode and uncommon token order are plausible explanations. No causal attribution to model internals. No literal address, filename, source or gold coordinate enters the rule.

address.py checks common street types, number placement, unit suffix, post boxes, Norwegian endings, postal line format and English or Norwegian labels. Nearby aligned postal lines can extend a proposal. Keep the original masks. A yes/no label does not establish confidentiality. A complete line may overmask. Test 7/7 positives, 0/10 hard negatives. Existing scan_page and spans provide baseline and projections. Structured fields in development lack geometry, so AD2 cannot add spatial context there.

| General | FN | Extra |
|---|---:|---:|
| AD0 Cycle 02 B | 14 | 107 |
| AD1 structural | 6 | 107 |
| AD2 with geometry | 6 | 107 |
| AD3 with context | 6 | 107 |
| AD4 union plus structural and conservative retention | 0 | 327 |

All original four restored by AD1. The other four recovered from B were already detected by another base route. On the 642 documents excluding known training overlap B and AD1 both had 1/18. Union already had 0/160 on that subset. These clean results do not independently establish an improvement.

New layouts, CPU native words only. P0 missed 1047 of 1745. P3 missed 349 with all 698 inserted address values covered, extra boxes increasing 32 to 47. All pages still missed their person. Worst family recall 40% to 80%. Additional boxes were concentrated in OPM (+8), DOL (+6), HMCTS (+1). Templates varied but the two English input formats were fixed across pages. New-layout coverage says little about unseen street vocabulary. Next study should hold out value generators and origins independently and test Norwegian and multiline formats with true contextual labels.
