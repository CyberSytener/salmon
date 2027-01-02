# Frozen payment reconciliation results

B recovered all 21 documented settlement applications across 13 resolvable bundles. A recovered 14 across ten. The seven additional applications came from three bundles. Both methods held all eleven cases with insufficient, conflicting or ambiguous evidence.

| Measure, 24 holdout bundles | A · chronological greedy | B · bounded joint allocation |
|---|---:|---:|
| Correct applications / proposed (precision) | 14/14 | 21/21 |
| Correct applications / expected (recall) | 14/21 | 21/21 |
| Fully supported packets / 13 eligible | 10/13 | 13/13 |
| Correct signed residuals and currency / packets issued | 10/10 | 13/13 |
| Discrepancy signals / 6 planted residual cases | 4/6 | 6/6 |
| Missed residual signals / false signals | 2 / 0 | 0 / 0 |
| Incorrect applications / double use / unsupported calculations | 0 / 0 / 0 | 0 / 0 / 0 |
| Incorrect machine CLEAR / human confirmations | 0 / 0 | 0 / 0 |
| Unresolved / eligible cases among unresolved | 14 / 3 | 11 / 0 |
| Review queue / distinct source locations in queue | 18 / 74 | 17 / 68 |
| Valid source locations / inventoried | 99/99 | 99/99 |
| Total CPU / wall time, ms | 62.5 / 66.4 | 62.5 / 67.0 |
| Median elapsed per bundle, ms | 2.58 | 2.55 |
| Peak Windows working set, bytes | 51,535,872 | 51,298,304 |

A GAP is a supported nonzero due-invoice balance or unapplied cash/credit under the stated cutoff and manifest. It is a review signal. GAP and HOLD enter the review queue. B resolved three more packets, but two of those still needed residual review, so the queue fell by just one. No hands-on time or human decisions were measured. Timings include parsing, revision checks and local allocation, exclude process startup and scoring, and use one fresh process per method. Median measured CPU per packet was zero at Windows timer resolution. These data do not establish a speed advantage.

## What changed the outcome

| Bundle | Jointly supported proposal | Why A stopped |
|---|---|---|
| 05 | NOK 45.00 to A (10.00) and C (35.00). B retains 21.00 due. | The advice named three eligible invoices; only one whole-invoice subset fit. |
| 06 | NOK 50.00 from P to B and NOK 50.00 from Q to A. Both invoices clear. | The two invoice amounts were identical. Q's explicit reference consumed A's capacity. |
| 19 | P pays B and C in full. Q pays 7.00 toward A, leaving 20.00 NOK due. | Both A+C and B+C fit P locally. The direct payment Q excludes A+C from the complete plan. |

In bundle 19, bank row 3 is P for 40.00 NOK. Remittance row 2 permits whole invoices A, B and C. Invoice rows 3 and 2 support B (27.00) and C (13.00). Bank row 2 directs Q to A, whose 27.00 opening balance is on invoice row 4. Both settlement events are fully applied. The joint evidence context retains the sources of all three applications. [Bank rows](packs/TEST-PACKS-19/bank.csv) · [Remittance](packs/TEST-PACKS-19/remittance.csv) · [Invoice rows](packs/TEST-PACKS-19/invoices.csv) · [Cited predictions](raw/packs-B.json)

In bundle 11, both 40.00 + 60.00 and a single 100.00 invoice met the same WHOLE advice. B found two complete plans and returned HOLD with no applications or proposed net balances. Bundle 17 had zero feasible plans: two events each claimed the same invoice's full capacity. A copy of the *same* bank transaction in bundle 15 instead collapsed to one source occurrence, retaining both file locations. [Ambiguous case](packs/TEST-PACKS-11) · [Capacity conflict](packs/TEST-PACKS-17) · [Physical duplicate](packs/TEST-PACKS-15)

## Coverage and abstentions

* Direct settlement, partial settlement and two payments on one invoice resolved in 01–03. Both methods also resolved the explicitly authorized group in 04 and excluded the out-of-party equal-value distractor in 12.
* In 07 a negative credit of 15.25 and a receipt of 84.75 settled a 100.00 NOK invoice. In 08 the 45.00 EUR credit applied 40.00 and retained **−5.00 EUR**. In 18 the explicit split left 46.40 and 17.00 EUR on the two invoices and 3.30 EUR unapplied on the receipt. In 21 a 95.50 NOK receipt left 5.50 NOK unapplied.
* B held 09–10 for missing documentary references, 11 for competing complete plans, 13 for incompatible invoice currency, 14 for the settlement period, 16 for competing invoice revisions and 17 for overclaimed capacity. It also held 20 for invalid invoice dates, 22 for the wrong control account, 23 for a nonunique reference and 24 for invalid credit sign. Case 20 contains both issuance after payment and a due date preceding issuance; the latter check fired first, so this case does not isolate the event-date check.
* All discrepancies and misses are measured against the 13 bundles with a supported outcome. The eleven HOLD oracles have no justified post-application residuals. Their input observations remain available locally. No unconfirmed guess earns credit.

## Verification and limits

The scorer independently re-read file revisions and actual CSV rows, verified referenced identities, date/sign compatibility, instruction type, exact capacities, edge sets, currencies and residual maps. Direct citations and complete joint context were checked. Repeated copies of an occurrence never count as additional funds or independent evidence. Machine proposals carry null reviewer confirmation. All 99 inventoried source locations resolved for both methods, including the input evidence available before early holds.

The source/truth checkpoint was fb961b947b9e857098070984b6a33a44e940498f. The evaluator and both methods were locked at 12317dae7a2028f987a266179cf53f87bb102936 before holdout scoring. The handwritten oracle was separate from fixture generation and prediction; one researcher authored both. No blind practitioner adjudication, bank-format conformance or real-client testing was performed. Replaying into a temporary directory reproduced all four development/holdout prediction sets, including evidence and residuals.

The unchanged Cycle 12 global pipeline reproduced all 38 historical native findings and all 24 Cycle 12 panel findings, including revision-bound citations and assignment graphs. The pinned alpha contract regression retained mandatory MASK and shared OCR dependency flags under conflict. Source confinement, sibling/truth-file guards, foreign-root rejection and the socket negative control passed. Both benchmark processes reported zero Python socket or subprocess attempts. Git transport and local regression processes ran outside the measured allocation worker. Packet-level egress, full product integration and release acceptance were not independently verified. [Raw per-case scores](raw/score.json) · [Protocol](PROTOCOL.md)
