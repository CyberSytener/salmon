# SALMON Norway — Financial Evidence Reconciliation: Technical Research Handoff

**Date:** 2027-01-02  
**Status:** Research recommendations only; no implementation, model selection, release approval or product merge.  
**Primary input:** ChatGPT Deep Research, *Technical Methods for Local Financial Document Intelligence and Accounting Reconciliation*, original export saved by the owner as `SALMON_Deep_Research_Financial_Document_Intelligence_2027-01-02.md` (70,539 bytes, 859 rendered lines). This document is a condensed engineering synthesis with independently checked key source links, not a verbatim copy. The exported report contains chat-specific citation markers; they are not portable repository URLs.

**Pinned context:**

- [Norwegian accounting workflows and pilot specifications](NORWAY_ACCOUNTING_WORKFLOWS.md) (base `8e750a7bd5a028c3edf1856432de6d7c5a60790f`).
- [Norway Cycle 10 decision](https://github.com/CyberSytener/salmon/blob/4edb0e3511bb45131d8395e4f669ecbf3956022a/evaluation/norway_intelligence/cycle10/DECISION.md).
- [Norway Cycle 11 decision](https://github.com/CyberSytener/salmon/blob/a6d71c0a0100a856d97c660e0fc34c0e2c5a3545/evaluation/norway_intelligence/cycle11/DECISION.md), [results](https://github.com/CyberSytener/salmon/blob/a6d71c0a0100a856d97c660e0fc34c0e2c5a3545/evaluation/norway_intelligence/cycle11/RESULTS.md), [replay](https://github.com/CyberSytener/salmon/blob/a6d71c0a0100a856d97c660e0fc34c0e2c5a3545/evaluation/norway_intelligence/cycle11/README.md).
- Frozen offline alpha: `52203d5d826c459045f7cbdf5fd9f093d06fe81d`.
- Separate financial candidate review branch: `15ee240d57635f80fb8eb59d90f1d909fbb5de5e`.

The research author accessed the accounting workflow document and Cycle 11 decisions/results but could not inspect the frozen alpha tree or the complete Evidence Contract and Knowledge Hub implementation. Proposed integration fields below are hypotheses to check against actual product code. Published library/academic benchmark figures are not SALMON accuracy estimates.

## 1. Executive technical direction

Treat a financial comparison as a **source-bound, constrained evidence problem**, not a generative text-parsing problem. Separate extraction, row/column/occurrence binding, semantic normalization, candidate matching, evidence validation, exact arithmetic, reviewer confirmation and disclosure authorization.

Reuse the existing layout pipeline and Evidence Contract. Do not create an unrelated extraction subsystem or add a mandatory model dependency. Prefer structured documents when authoritative for the specific extraction task. Preserve the fact that machine-readable data, plausible arithmetic, or repeated OCR agreement does not independently prove an accounting relationship.

Cycle 11 native row binding improved the supported native comparison count from 8/13 to 10/13 and recovered the historical loan discrepancy. A deliberately unresolved case placed a principal amount between competing rows. On a separate 26-rendition holdout, the best safe configuration issued 16 supported comparisons with zero unsupported ones but found only 9/14 planted discrepancy renditions. The Cycle 10 B baseline issued 16 correct comparisons among 17, finding 10/14 discrepancies and introducing an unsupported false alert. A supplied exact-render-matched native original helped some raster cases; ordinary scans without originals remained unresolved. These are bounded synthetic results, not a general guarantee. Human review time remains unmeasured.

**Next priority:** one bounded CPU-only experiment improving native row binding (Experiment A). Do not launch all five experiments simultaneously. The short-to-medium-term implementation order can be adjusted after each measured result; structured adapters and reviewer confirmation are parallel *research directions*, not separate production systems.

## 2. Candidate mechanisms

| Mechanism | Potential use in SALMON | Research disposition |
|---|---|---|
| Native PDF geometry, [pdfplumber](https://github.com/jsvine/pdfplumber) | Character/word boxes, line and rectangle geometry, inferred intersections/cells, debug overlay. Compare with current PyMuPDF-native extraction before introducing dependency. | ADOPT geometry principle; investigate the library in an isolated comparison. |
| [Camelot Network/Hybrid](https://camelot-py.readthedocs.io/en/latest/user/how-it-works.html) | Horizontal and vertical text-alignment networks, pruning, optional ruled-boundary evidence. Candidate generation for shifted/staggered rows, not independent ground truth. | ADAPT mechanism. |
| [SciPy linear assignment](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html) | Constrained one-to-one selection; exclude hard-incompatible edges, permit unassigned records. | ADOPT/ADAPT after bounded evaluation. |
| [OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver), [min-cost flow](https://developers.google.com/optimization/flow/mincostflow) | Grouped and partial allocations, credit notes, mutually exclusive revisions, structured constraint solving. CP-SAT uses integer constraints; convert exact decimals to scaled integers only where precision is known. | ADAPT; compare simpler deterministic search/flow first, cap solver time. |
| [Splink](https://github.com/moj-analytical-services/splink) | Candidate ranking for noisy names/references inside compatible account/entity/currency/period blocks. Probabilistic similarity is not documentary identity. | INVESTIGATE later; dependency licensing and reproducibility review. |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | Independent recognition hypothesis to complement existing Tesseract. Select a small local model, pin weight revision and licenses; quantify uncertainty, coverage and resource use. | INVESTIGATE as review signal only. |
| [Table Transformer](https://github.com/microsoft/table-transformer) | Learned structure fallback when cheaper geometrical methods demonstrably fail. OCR and monetary evidence remain separate. | INVESTIGATE later, assess domain shift and CPU cost. |
| [ERPNext bank reconciliation](https://docs.frappe.io/erpnext/user/manual/en/bank-reconciliation), [Odoo accounting documentation](https://www.odoo.com/documentation/) | Reference patterns for split/partial payment allocation, explicit residuals and unmatched items. | ADAPT concepts, not vendor accounting rules or source code without license review. |
| Exact Decimal / typed occurrences | Deterministic financial calculations, explicit currency, entity, account, instrument, period, and scale. | ADOPT, reuse existing arithmetic contracts. |
| Generated financial values or automatic OCR corrections | Do not let a plausible string, LLM output, amount equality or repeated OCR transform a contested occurrence into an accepted operand. | AVOID as verified evidence. |

Checked primary sources support pdfplumber's coordinate extraction (best for born-digital PDFs), Camelot's alignment and hybrid algorithms, and CP-SAT/flow mechanisms. Exact package versions, weights, dependency closures and suitability for Norwegian documents still need experimental and license validation; do not package any research dependency in the frozen alpha.

## 3. Norwegian machine-readable data

Use version-aware parsers and raw source paths, not a universal heuristic that treats all XML or CSV as conforming.

- [Skatteetaten SAF-T Financial documentation](https://www.skatteetaten.no/en/business-and-organisation/start-and-run/rutiner-regnskap-og-kassasystem/saf-t-financial/documentation): primary documentation states that version 1.40 is required from 1 January 2027 for current reporting periods, prior versions 1.20/1.30 remain valid for earlier financial years, and version 2.0 is voluntary. Pin relevant schema versions and official fixtures; preserve fields unsupported by current parser. Do not silently infer accounting treatment from schema conformance.
- [Peppol BIS Billing 3.0](https://docs.peppol.eu/poacc/billing/3.0/): invoice/credit note, references, currency and invoice/service-period evidence. Period fields alone cannot prove the proper accrual or cutoff decision.
- [ISO 20022](https://www.iso20022.org/): identify actual camt.053 statement namespace/version, account, currency and transactions. Prefer structured export to OCR where available.
- [Skatteetaten a-melding](https://www.skatteetaten.no/en/business-and-organisation/employer/the-a-melding/), [NAV employer services](https://www.nav.no/arbeidsgiver): current versioned payroll and settlement specifications require fresh verification before implementation. Historic A07/K27 names may not be stable current file formats. Payroll remains secondary due to confidentiality, identity and effective-period complexity.

## 4. Evidence integration design

Proposed minimal semantics, subject to checking existing contracts:

- **Occurrence:** stable document/revision identity, exact page/region or structured XML/CSV path, raw value, typed normalized value, currency, entity/account/instrument/period, extraction provider and dependency group, alternatives, uncertainty, source evidence.
- **Binding:** candidate relationships among header, table row, semantic column and monetary occurrence; ranking and competing alternatives. A value can participate in at most the allowed number of allocations. Preserve all viable alternatives until there is sufficient evidence, rather than inventing missing values.
- **Comparison:** typed operands with source identity and arithmetic eligibility. Deny incompatible currencies without authorized conversion, unknown scales, conflicting entities/periods, stale or duplicate versions, and ambiguous bindings. Use exact Decimal or explicitly scaled integer arithmetic.
- **Reviewer confirmation:** user confirms one revision-bound occurrence against a source crop, competing rows and surrounding context. Confirmation tied to authenticated identity, document/raster hash, page/region, exact value and evidence version. Invalidate after incompatible revision or policy change. No confirmation of all equal-valued occurrences.
- **Result:** distinguish MATCH, DISCREPANCY, MISSING_EVIDENCE, AMBIGUOUS, UNRESOLVED, UNSUPPORTED_ARITHMETIC and CONTRADICTORY_EVIDENCE. Separate candidate suggestions from accepted results.
- **Knowledge Hub:** index source-linked findings and references; avoid treating indexed OCR text as an authoritative amount without its uncertainty and revision. A retrieved value must resolve to the authoritative evidence record before arithmetic.
- **Disclosure:** local evidence acceptance does not authorize export, reidentification or external AI. Preserve mandatory masks and all release/egress gates.

A useful structural candidate algorithm builds a sparse row/column graph with overlap, date/header ancestry, neighboring alignment, table/page continuation and coverage of semantic fields. Exclude inconsistent currency/loan/period or already-consumed occurrence edges. Compare the best assignment against the nearest competing feasible assignment. A cost margin is an abstention signal, not a mathematical proof that the printed information is correctly interpreted. Never resolve a tied midpoint case solely because of proximity or expected totals.

For payment matching, exact references and documentary identity outrank amount similarity. Enforce no allocation above source payment or outstanding amount, correct credit sign, legal entity/account/currency/period, and mutually exclusive revisions. A valid solver solution under assumed constraints is only a candidate when the assumptions are unsupported. If grouped alternatives remain plausible, retain residuals and route to review.

## 5. Five experiments (isolated research only)

Use pinned Cycle 11 as the stable historical baseline. Freeze development, truth, evaluator and thresholds before fresh holdout scoring; isolate entire document template/generator families, fonts, and rendering/corruption pipelines. Preserve negative controls and cases where the answer is genuinely unknowable. No product mutation or automatic disclosure. Run each experiment independently; publish bounded increments.

| Priority / cycle candidate | Hypothesis and baseline | Fresh test cases and acceptance boundary |
|---|---|---|
| **A — native table row binding (first)** | Test global structural assignment on native coordinates. Compare existing Cycle 11 row-band method vs existing geometry enriched with alignment/table edges, optionally pdfplumber and Camelot-style features. | Independent bank and loan layouts: staggered/wrapped/merged rows, exact midpoint, repeated headers, multipage continuation, competing amounts, revisions, wrong currency/period, clean controls. Increase supported native comparisons with zero incorrect occurrence bindings, false alerts or unsupported arithmetic. Preserve historical outcomes. CPU; no training. |
| **B — grouped payment allocation** | Compare greedy exact reference/amount/date matching vs deterministic constrained allocation (simple search or flow, then CP-SAT only where needed). | One-to-one, one-to-many, partial payments, credit notes, multiple payments, missing remittance, same-amount distractor, conflicting party/account/currency/period, revised duplicate. Score allocations, residuals, unresolved, false alerts and source references. Do not count amount-only coincidences as verified matches; fail on double use or incorrect allocation. |
| **D — source-crop confirmation** | Evaluate reviewer binding for disputed scans or row assignments against existing unresolved queue. | Mixed native/raster, O/0 ambiguity, competing rows, stale revisions, equal occurrences, reordered pages, revised row, clean controls. Confirm only exact occurrence/revision; measure actual time, disagreement, error rate, resolved cases and rejected stale grants. Simulated review is plumbing validation, not proof of human time savings. |
| **E — version-aware format adapters** | Compare current CSV/manual mappings with narrow native SAF-T/EHF/camt adapters through the same evidence contract. Add payroll only after core adapters. | Official schema versions with fictional values, invalid/unknown versions, missing fields, duplicate revisions, wrong currency/period and unrelated documents. Verify schema, exact fields and source paths; no invented defaults or inferred equivalence. |
| **C — genuine independent OCR** | Existing OCR vs lightweight distinct PaddleOCR recognizer, with disagreements surfaced and selective abstention. Existing SALMON OCR uses PyMuPDF/Tesseract: another Tesseract invocation is **not** a separate recognizer. | Independent fonts, formats, corruptions (O/0, I/1/l, B/8, S/5, separators, skew, blur, noisy tables), agreeing-but-wrong outputs and misleading totals. Measure accepted value error, coverage, risk/coverage, review burden, CPU/RAM. No arbitrary automatic glyph substitution or unverified arithmetic. Treat confidence and engine agreement as indicators only. |

The original research orders the five experiments A–E by expected value and cost, and separately recommends a broader architecture rollout beginning with structured evidence. The practical research sequence above prioritizes the current native-binding blocker, then chooses the next experiment based on the observed failure class. All five are hypotheses, not promised improvements.

For A specifically, use at least four independent unseen template families per bank/loan domain if feasible; compare a no-new-dependency baseline to an optional research-only library arm. Require citations to the intended occurrence, not merely a plausible region. Test the historical case where principal was between rows and retain abstention if it is not uniquely bound. Do not retune the frozen holdout after observing its errors. If the gate fails, publish INCONCLUSIVE/REJECT rather than widening the release scope.

## 6. Evaluation and handoff

Always report counts and denominators separately: supported exact comparisons; correct discrepancy candidates; false alerts; unsupported arithmetic; incorrectly bound or confirmed matches; missing evidence; ambiguity and unresolved; exact citations; review cases, groups/regions and actual reviewer time; CPU and peak memory. Record app-level network attempts separately from independent network-egress evidence. Ensure workspace isolation and frozen mandatory-mask regression. Zero observed failures on a small synthetic holdout is a test criterion only.

Report base/product/research full SHAs, versions and hashes, primary-source links and license considerations, frozen fixtures and evaluation SHA, code diffs restricted to the new cycle, metrics, rejected/accepted components and remaining uncertainty. Push completed checkpoints while quota remains. Do not claim real customer effectiveness, legal/accounting certification, production-ready financial comparison, or safe external disclosure. No LLM-generated financial totals, autonomous accounting postings or changes to the frozen offline Windows alpha.

**Recommended next executor:** Codex research agent, Experiment A only. Work from the pinned Cycle 11 revision and this document; preserve other branches. The licensing remediation and Windows acceptance are independent product release gates.
