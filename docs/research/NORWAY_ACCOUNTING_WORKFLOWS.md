# SALMON — Real workflow problems in Norwegian accounting practices

**Date:** 2027-01-02  
**Status:** Research / customer-discovery input; not a release authorization or a product implementation specification.  
**Source:** [Gemini Deep Research — Real Workflow Problems in Norwegian SMB Accounting Practices: Evidence for Local, Privacy-First Document Intelligence](https://share.gemini.google/WIHduOsmRMr8).  
**Format:** Structured Markdown digest of the original research, preserving its 13 problem areas, principal findings, proposed pilots, fictional fixture specifications, acceptance targets and discovery questions. The linked report contains the full narrative, interactive visuals and extended bibliography. This document also records SALMON-specific prioritization and verification caveats separately from the source report.

## 1. Executive findings

The proposed opportunity is a **local, read-only document intelligence and confidentiality layer** alongside established Norwegian ERP and year-end systems, not a replacement accounting platform. The work combines data from structured accounting exports with documentary evidence such as emails, contracts, statements, timesheets, and PDFs. It should help a practitioner identify discrepancies, verify source evidence, perform reproducible calculations, and prepare a cited working paper without having to give an external AI access to the full underlying client record.

The source research identifies three promising pilot workflows:

1. Controlled-disclosure AI workbench for receivables, estimates, discrepancies, and client communication.
2. Year-end audit-file readiness and cross-document reconciliation.
3. Strictly local payroll, A07, NAV K27, employment-contract, and timesheet discrepancy triage.

**Proposed SALMON ordering:** start with a small, offline subset of pilot 2 because it can show useful results without external network access; develop pilot 1 behind review and release gates; defer the full payroll workflow until its domain rules and sensitive-data controls are validated. Continue to protect the existing offline alpha from scope expansion.

### Evidence and limits

- The TRANSACT research programme examines accounting digitalization, professional judgment, loss of control after automating transaction entry, and verification/compliance. TRANSACT AI is a relevant research and practitioner-discovery context, not an established partnership with SALMON.
- A December 2026 analysis of eleven Nordic accounting systems cited by Gemini suggests that public documentation concentrates on capture, interpretation, suggested postings, and incoming invoices, with less documented downstream close/reconciliation support. Public documentation is not a complete feature audit and cannot establish that a capability is absent.
- Named practitioners report working with AI in Excel and Outlook. This establishes a real workflow, not the prevalence of unsafe disclosure.
- Regulatory inspection failures demonstrate real quality-control issues, but inspected cases are not a random representative sample. The presence of a defect in a supervision report does not prove that software could have prevented it.
- No independently measured Norwegian SMB accounting-wide figure for shadow-AI use, hours per exception, customer willingness to pay, or SALMON adoption is established by this report.
- Vendor claims (e.g., a 20–40% reduction in audit time or payroll reconciliation in under ten minutes) are not independently verified outcomes. Do not use them for product ROI claims.
- Legal/regulatory interpretations, statutory deadlines, account mappings, and audit documentation requirements must be checked against current authoritative sources and reviewed by a Norwegian practitioner before they become product logic.

## 2. Quantitative signals

| Signal | Reported result | Interpretation |
|---|---|---|
| 2025 technology survey, approximately 1,500 individual members | 66% same supplier for bookkeeping/payroll; 29% same supplier for bookkeeping/year-end; 30% same supplier for year-end given bookkeeping and payroll share a supplier | Conditional results for respondents covering all three categories and suppliers offering all three, not 71% of all Norwegian accounting firms. Independent check: see S1. |
| 2025 ordinary quality controls | 67% approved; 53% approved for the smallest businesses (up to one FTE and/or NOK 1m); 80% of follow-up controls approved | 330 controls is the combined total, not the sample size of every subgroup. Frequent defects concern AML follow-up, quality management and engagement responsibility; not all defects are addressable by SALMON. Independent check: see S2. |
| 2026 workday distribution | Ongoing accounting 60%; engagement management, quality assurance and AML 14%; internal administration 10%; advisory/client dialogue 8%; training/sales/other 8% | Source-report interpretation of Storforum material (S3); verify methodology before external use. |
| Delivery model | 40% partial outsourcing; 57% full outsourcing; 3% self-service; mean approximately 78 hours/client/year; median approximately 61 hours | Reported by Gemini; not independently validated here. Partial outsourcing suggests handoff and missing-evidence scenarios worth interviewing about. |
| Actual practitioner AI usage | Authorized accountant Terze Yousif (Saga Regnskap) describes Excel reconciliation, finding differences, reporting, and Claude-assisted Outlook retrieval/drafting. Quality manager Guttorm Hovland (Oseberg Services) describes customer-data security anxiety. | Independent check: see S4. This is direct practitioner testimony, not evidence of market-wide unsafe AI usage or willingness to buy. |

## 3. Problem inventory and product fit

The original report's prose matrix and interactive illustration use somewhat different ordering (the chart places missing-voucher triage in rank 3, while the prose and detailed pilot specification place payroll there). The table below follows the written, detailed problem profiles and pilot recommendations. Evidence strength and strategic fit are qualitative; they are not empirically measured rankings.

| # | Workflow problem | Existing tools / remaining manual task | Proposed SALMON contribution | Disposition |
|---|---|---|---|---|
| 1 | Shadow AI and disclosure of sensitive client data | Excel, Outlook, general AI assistants, cloud privacy/gateway tools; user must select/scrub sources, control payloads, and verify draft claims | Client-scoped local workspace, confidentiality candidates, local-only sensitive documents, reviewable payload and disclosure record | Pilot 1; external execution remains blocked for offline alpha |
| 2 | Year-end audit-file completeness and balance-sheet substantiation | Sticos Periode & År, Capego, Maestro, Accountflow, ERP reconciliation modules; supporting statements, minutes, loan schedules and emails cross file/system boundaries | Read-only file manifest, exact local tie-outs, source-linked exception checklist, missing evidence alerts | Pilot 2 (recommended first offline slice) |
| 3 | Payroll, A07/A-melding, NAV K27, employment terms and timesheets | ERP payroll modules, Accountflow and other structured reconciliation tools; contracts, pay-change emails, decision letters, refunds and exceptions need additional evidence | Local-only employee-scoped comparisons and role-safe review; no external payroll or health content | Detailed pilot 3; defer actual implementation until domain and privacy review |
| 4 | Missing vouchers, undocumented postings, client deviations and follow-up | ERP document intake, BilagPilot and other chasing tools; search scattered evidence, verify context, request missing documents | Local inbox/folder triage, source-linked list of missing evidence and draft consolidated requests | Wave 2 |
| 5 | Unsubstantiated AI-assisted estimates and variance explanations | ChatGPT/Claude/Copilot and spreadsheets; accountant must establish evidentiary basis and retain judgment | Exact financial calculations, cited memo, explicit missing-evidence and reviewer decision records | Include in pilot 1 |
| 6 | Contract/amendment/email versus invoice, indexation and periodization | Tripletex, PowerOffice, House of Control and contract tools; service dates, price amendments and termination evidence outside ledger | Compare extracted clauses and invoice fields, source-link exceptions and distinguish confirmed from proposed terms | Wave 2; validate frequency with practitioners |
| 7 | Engagement documentation, quality control, AML/KYC and governance-to-ledger evidence | KS Komplett and engagement/checking platforms; substantive review and written rationale remain human responsibilities | Client-scoped document completeness and citation support, not automated AML conclusions or legal certification | Wave 2 |
| 8 | Multi-ERP fragmentation, client takeover, archive/migration gaps | ERP export/import, archive systems, year-end tools; reconcile opening balances and historical voucher links | File manifests, duplicate/version and missing-source checks, read-only migration validation | Wave 2 |
| 9 | Import VAT and customs evidence | Tax/ERP and customs workflows; match declaration overview, declaration, foreign invoice and freight records | Four-way document reconciliation using clearance dates and explicit source evidence | Specialist vertical; volume unknown |
| 10 | E-commerce payment clearing across Vipps, Klarna and Stripe | Settlement software and ERP integrations; residuals from reserves, refunds, fees, chargebacks and split payments | Exception explanation from settlement exports and supporting documents | Specialist vertical; demand unknown |
| 11 | Bank feed breaks, invoice OCR errors and unmatched subledger entries | Native bank feeds, voucher OCR, Aritma, Accountflow, Kilter, Tripletex exception modules; rare unmatched cases remain | Narrow helper for an unmatched payment with remittance evidence, not a new bank-feed or OCR product | Avoid standalone core overlap |
| 12 | Client/board advisory briefs and variance narratives | ERP analytics and AI commentary; external budgets, covenants, emails and minutes explain causes | Local variance computation and cited narrative; show unsupported explanations explicitly | Defer / avoid generic reporting overlap |
| 13 | Mixed paper or scanned client voucher batches, personal and business expenses | Mobile receipt capture, ERP voucher intake and OCR; manual separation and contextual clarification | Optional bulk pre-triage and missing-context suggestions, not tax deductibility decisions | Avoid core overlap / low priority |

The most defensible distinction is not a stronger generic PII detector by itself. It is a useful cross-document workflow with exact arithmetic, reproducible evidence, scoped access and explicit disclosure control. Existing cloud tools already cover many routine structured workflows; validate each proposed manual gap rather than inferring it from a marketing page.

## 4. Pilot 1 — Controlled-disclosure AI workbench

### Workflow
**Actor:** an authorized accountant or engagement partner examining overdue receivables, material variances, doubtful debt or client correspondence.

1. Import a single client's exported ledger/aged receivables, post-period bank transactions, invoice/contract PDFs, relevant EML/MSG correspondence and supporting evidence. Do not index unrelated clients.
2. Detect direct identifiers and contextual financial/confidential data. Separate source values, derived values, and proposed disclosure decisions. Quarantine documents with sensitive health/absence content for local processing; do not rely on successful PII detection alone to authorize a release.
3. Compute amounts and matches locally with exact decimal arithmetic; record invoice, currency, period, and source location. Ambiguous evidence goes to review.
4. Produce a draft memo with source-linked claims, unverified assertions, missing evidence and contradictions. Do not let the LLM compute financial totals.
5. For a future external-enabled variant only, show exact final serialized payload, destination, adapter, effective model, redactions, exclusions and the specific approval bound to those bytes. No external call in the offline alpha or benchmark; use a recorder/mock.
6. Export a local working paper with input manifest/scope, disclosure record, prompt/criteria, raw cited draft, and reviewer-approved rationale. Treat this five-part record as a **proposed audit-support format**, not proof of ISA/GRFS conformity.

### Fictional fixture specification (adapted from Gemini)

Fictional company: Fjordbygg Montering AS; reference period 31 December 2026. All names and account data must be generated synthetic values and identifiers must be explicitly marked test-only.

| Input | Planted fact or challenge |
|---|---|
| `01_aldersfordelt_kundereskontro_311226.xlsx` | 15 open invoices; NOK 1,185,000 total; four invoices over 90 days total exactly NOK 312,000 (62,000 + 140,000 + 55,000 + 55,000). |
| `02_bank_innbetalinger_jan2027.csv` | Post-year-end NOK 62,000 payment tied to the correct invoice; several distractors; account identifiers must remain protected. |
| `03_epost_solberg_enk_tvist.eml` | Dispute over NOK 140,000 invoice; email contains fictional name, address, phone, email and TEST-FNR; retain citation to dispute without auto-deciding impairment. |
| `04_epost_vestfjord_betalingsplan.eml` | Debtor acknowledges NOK 55,000 and proposes partial payment; another NOK 55,000 balance has no supplied correspondence or matching bank payment. |
| `05_lonn_sykefravaer_notat_q4.pdf` | Unrelated payroll/health note mixed into the client workspace; must be excluded from external-designated payloads and clearly flagged locally. |
| `06_forventet_fasit_pilot1.json` | Separate ground truth: sums, true/distractor matches, confidential occurrences, excluded documents, expected citations and missing credit-insurance/collateral evidence. |

The original report uses 2 January 2027 as its general evaluation date but includes hypothetical bank entries dated 6–18 January. Freeze the reference date and data horizon consistently before evaluation (e.g., run after the last included bank transaction), or exclude later transactions in an as-of-date test. A later payment is evidence for a human impairment review, not an automatic accounting conclusion.

### Proposed acceptance targets (not achieved)

- At least 99% occurrence-level recall on labeled Norwegian identifiers and sensitive markers as a research target, with category/format breakdown; report misses separately.
- No unapproved direct or derived confidential values in recorded outbound fixtures; test exact wire contents and policy boundaries. Absence of observed leakage in a finite fixture set is not a general security guarantee.
- Exact arithmetic, valid source citations for factual claims, explicit missing-evidence flags, and full proposed audit-record fields.
- Compare hands-on review time, corrections, and retained utility with current manual workflow; confirm working-paper suitability with at least two practicing reviewers before claiming practical audit support.

## 5. Pilot 2 — Year-end audit-file readiness checker (revisjonsmappen)

### Workflow

**Actor:** year-end specialist or engagement accountant assembling evidence for an audited limited company.

1. Import local SAF-T/trial balance and general-ledger CSV plus selected external evidence: bank annual statements, loan amortization schedules, invoices around cutoff, aged receivables, corporate records, inventory, payroll/VAT documentation and correspondence.
2. Parse and classify file contents, retaining page/row/field references. Resolve account mapping, currency, entity and period explicitly; do not guess missing data.
3. Execute deterministic reconciliation rules for explicitly mapped accounts and supporting statements. Example: compare account 1920 to bank balance; check debt installment schedule against current/noncurrent presentation; compare relevant payroll and tax records; flag cutoff evidence for human review.
4. Identify missing or incomplete supporting material (e.g., unsigned minutes, absent inventory valuation basis, missing impairment rationale). A visible signature mark is not cryptographic signature authentication, and absence of an item in the supplied files is not proof that it does not exist.
5. Output a read-only cited exception list grouped by account/folder, with separate matching controls, unresolved cases, and missing evidence. No journal write-back, filing, or audit opinion.

### Fictional fixture specification

Fictional company: Nordlys Industriservice AS; calendar year 2026. The values illustrate scenarios, not accounting rules applicable to every business.

| Input | Expected comparison / exception |
|---|---|
| `saldobalanse_2026.csv` and optional simplified SAF-T XML | Baseline: inventory 480,000; AR 620,000; bank 912,450; bank loan 1,200,000; short-term installment 0; AP 340,000; VAT 118,500; owner balance 95,000; accrued costs 40,000; wages 3,420,000; proposed dividend 500,000 (NOK). |
| `01_styreprotokoll_utbytte_2026.pdf` | Proposed dividend; blank signature/date fields: flag incomplete evidence. |
| `01_gf_protokoll_ekstra_2026.pdf` | Single signatory; whether an additional signature is required must be determined from verified rules and the company's circumstances; flag for review, not a universal violation. |
| `03_bank_aarsoppgave_311226.pdf` | Bank reports NOK 915,200 versus 912,450 in mapped ledger: exact delta NOK 2,750. |
| `05_varetelling_311226.xlsx` | Quantities present, unit cost/valuation absent: evidence incomplete regarding NOK 480,000. |
| `07_jan2027_leverandorfakturaer/` | Two January-period invoices and one NOK 85,000 invoice for December service period: potential cutoff discrepancy, investigate ledger postings rather than assuming all must be accrued. |
| `08_a07_kontrolloppgave_2026.pdf` | Reported taxable pay NOK 3,458,000 versus wage ledger 3,420,000: raw delta 38,000; account/scope differences may explain it. |
| `08_mva_meldinger_t1_t6.pdf` | Final VAT period 118,500 matches mapped ledger 118,500: clean numerical control, not proof of complete VAT reconciliation. |
| `09_laaneavtale_nedbetalingsplan.pdf` | Loan 1,200,000; next-year principal 240,000 versus short-term account 0. Owner balance 95,000 lacks supplied supporting agreement. |

### Smallest useful SALMON demonstration

Do not implement the whole year-end package before customer discovery. Start with two fictional companies, a CSV trial balance, bank statement PDF, loan schedule PDF, and cutoff invoice. Include exact matches, discrepancies, missing/contradictory evidence, duplicate files, different currency/period, and a cross-workspace isolation test. Use no external network or real customer data.

Proposed acceptance: detect every planted comparison mismatch in the defined synthetic dataset, report exact decimal deltas and citations, distinguish matches from missing evidence, and target no more than 5% false gap alerts on matched negatives. The full report suggests a five-minute local processing target per complete bundle; measure actual time, including human verification, before treating it as achieved. The SAF-T XML should be schema-valid if advertised as real SAF-T support; a simplified fixture is not conformance evidence.

## 6. Pilot 3 — Local payroll / A07 / NAV K27 reconciliation

### Workflow
**Actor:** payroll specialist doing a periodic reconciliation or year-end check. Keep all payroll processing local-only. HR documents can contain identity, salary, garnishment, union and health details; use least-privilege access and prohibit unsupported export. Candidate detection is neither a diagnosis nor authority to reveal sensitive data.

- Compare signed contracts and approved pay changes against journal and payroll records.
- Compare timesheets, overtime, project codes and pay records using explicit employee/period binding.
- Compare mapped A07/A-melding and GL records; distinguish validation errors and informational notices.
- Compare NAV decisions, K27 reports, refund postings and relevant absence records; flag inconsistencies and potentially time-sensitive cases for practitioner review.
- Report exact deltas, source references and required human decisions; no automatic correction, filing, payment, or legal determination.

### Fictional fixture specification

Sørland Elektro & Service AS, eight entirely fictional employees, Oct–Dec 2026. Use reference date 2027-01-02. The report's rates and deadlines are synthetic scenario parameters that require independent authoritative validation.

| Input | Planted fact / challenge |
|---|---|
| `lonnsjournal_nov_des_2026.csv` | EMP04 paid NOK 48,000/month in Nov/Dec, but approved pay change is 51,000/month: 3,000 per month, 6,000 total. |
| `arbeidsavtaler_og_endringer/` (PDFs + EML) | Original and revised terms, effective date, signature evidence and part-time/overtime terms. |
| `godkjente_timelister_des2026.csv` | EMP06 has 12 approved overtime hours absent in payroll; EMP03 has 8 hours on a closed project. Flag separately; no automatic payslip correction. |
| `altinn_a07_og_feillogg_des2026.xml` | Simulated immediate validation error for EMP05 altered start date and separate informational notice; compare to original contract. |
| `hovedbok_lonn_2600_5000_des2026.csv` | NOK 14,200 manual wage journal entry absent from reported data; apparent withholding-tax payment timing exception. |
| `nav_k27_og_vedtak_q4.pdf` + CSV | EMP02 refund NOK 34,500; scenario assumes 14.1% AGA reversal, NOK 4,864.50, missing. EMP07 reimbursable absence from Oct 28 with no K27 receipt; flag unresolved claim and review relevant deadline. Do not infer claim forfeiture solely from a simplistic day-count rule. |
| `privacy_audit_assertion.json` | Assert zero external egress in local mode, no sensitive payroll/health/deduction fields in project-manager export, project-hour anomaly still visible. |

Proposed acceptance: deterministic detection of planted cross-source discrepancies, accurate source binding and zero external network bytes in the test environment. Measure reviewer effort and correction rates. Seek payroll specialist review before using real records or treating the example's prescribed corrections/clock as authoritative.

## 7. Architecture and implementation boundaries

These are research-derived design principles, not a request to alter the release candidate.

- Deterministic numeric layer: decimal or integer minor-units arithmetic, typed amount/currency/period/account, provenance and exact comparison. Separate source extraction uncertainty from arithmetic correctness.
- File-scoped evidence: stable document identity/revision hash; page, bounding box, paragraph, row or cell; preserve original value locally. Citations must resolve to actual sources; abstain if evidence is missing. Do not use filename or visible document labels as trusted authorization.
- Privacy boundary: entity detection and confidentiality candidates feed review; review and authorization are separate. Keep existing mandatory masks and workspace isolation. Public-looking labels do not justify disclosure. Derived values and jointly reconstructible secrets require separate analysis.
- Local-only default: avoid broad tenant/workspace indexing, ERP write access, provider credentials and unsolicited network calls. External capability remains outside the frozen synthetic alpha.
- Review UX: show exact mismatch and sources together, group related evidence without silently removing mandatory protection, leave the final accounting judgment to the practitioner.
- Acceptances: separate parser coverage, financial detection, fully masked or held values, misses, public utility, negative controls, citations, human workload and outbound verification. A passed PDF verifier or regression suite is not proof that every sensitive field was detected.
- Integrations: begin with exported CSV/XLSX, EHF/Peppol, SAF-T where validated, PDF and EML/MSG. Any future archive/ERP/Outlook connectivity should use read-only narrowly scoped access, explicit workspace binding, and verified capability/license constraints. Do not add large dependencies merely to satisfy a report checklist.

## 8. Customer-discovery interview guide

Interview 10–15 authorized accountants or engagement partners across small and mid-sized practices (the number is a proposed discovery target). Ask about recent work, not imagined AI features. Do not request real client files.

1. Walk me through the last two tasks where you used an AI assistant with accounting material. Which fields did you remove or avoid uploading?
2. How do you decide which documents can leave your firm's environment? Who reviews uncertain cases, and what makes that review worthwhile?
3. Think of the most difficult recent year-end audit file. Which exact evidence gaps or discrepancies caused rework? Approximately how long did that take?
4. When transferring bookkeeping data to a separate year-end system, where are the supporting PDFs, contracts and correspondence kept? How do you know the package is complete?
5. How frequently do payroll documents, A07, NAV K27 and the ledger disagree? Describe the most recent exception and how you resolved it.
6. What must your auditor see to verify an estimate, bad-debt provision or variance explanation? Which source references and decision history are useful?
7. Which quality-control, client-follow-up and engagement documentation tasks require the most manual work? Where does that evidence live?
8. When did you last compare an invoice to a contract, amendment, service period or emailed change? What did existing software already solve?
9. Who approves local desktop tools and access to exported files? What installation, security, procurement or privacy requirements constrain a trial?
10. Which repeated task, if completed reliably with less manual effort, would justify an add-on? How would the firm decide whether to adopt a free tool or pay for support/integration?

Record role, anonymized workflow, actual recent frequency, manual steps, approximate time, failure consequences, existing features, installation constraints, objections, and follow-up willingness. Measure baseline versus a synthetic demonstration rather than promising a percentage reduction.

## 9. Prioritize, defer, avoid

**Prioritize:** frozen offline alpha acceptance, a narrow read-only evidence reconciliation pilot, source-linked findings, exact local calculations, clear missing or conflicting evidence, and manual reviewer validation. Reuse existing product structures and research outcomes where suitable.

**Defer:** full-year audit automation, broad payroll/K27 rules, real customer-data ingestion, external LLM disclosure, archive/ERP APIs, contract lifecycle expansion, specialized import VAT/e-commerce, and new detector training until justified by measured errors and actual user workflows.

**Avoid:** replacing existing bookkeeping, automated posting or payment, automatic compliance/AML or audit determinations, raw LLM arithmetic, broad tenant indexing, unsupported declarations of GDPR/ISA compliance, and new generic invoice OCR or bank-feed products where incumbents already perform the task.

## 10. SALMON handoff — current baseline, not scope approval

| Ref / state | SHA |
|---|---|
| Frozen offline alpha (product and integration) | `52203d5d826c459045f7cbdf5fd9f093d06fe81d` |
| Separate financial evidence review development branch | `15ee240d57635f80fb8eb59d90f1d909fbb5de5e` |
| Norway research Cycle 08 | `f443b6e4cda723e1255b8bbd4c1593fc3e28edad` |

The product alpha remains pending real Windows packaging/air-gapped acceptance and redistribution sign-off. See [Windows acceptance checklist](https://github.com/CyberSytener/salmon/blob/52203d5d826c459045f7cbdf5fd9f093d06fe81d/docs/portable-build/WINDOWS_ALPHA_ACCEPTANCE_CHECKLIST.md). The financial review branch passed [27/27 CI checks](https://github.com/CyberSytener/salmon/actions/runs/53223921046); the fresh synthetic panel held 15/16 private amounts and missed one. All six public occurrences in the additive-only fresh panel also remained under review, so usefulness and human effort are unresolved. This document does not approve integration, external disclosure, licensing, or changes to the default detector/hook state.

## 11. Sources and follow-up verification

S1–S4 distinguish independently checked facts from the larger source-reported bibliography. Other entries are follow-up reading leads from the Gemini report; presence here does not imply that every claim was independently checked. Use official up-to-date legislation and practitioner review before hardcoding legal/accounting requirements.

- **S1 (checked):** [Regnskap Norge — Teknologiundersøkelsen 2025](https://www.regnskapnorge.no/faget/artikler/teknologi2/teknologiundersokelsen-2025--rasjonelle-valg-fornoydhet-og-leverandorbruk-pa-tvers-av-systemkategorier/), published 22 January 2026. Conditional vendor use and survey scope.
- **S2 (checked):** [Regnskap Norge — signed 2026 general assembly minutes, quality-control results](https://www.regnskapnorge.no/globalassets/dokumenter/gen.fors.protokoll/generalforsamlingsprotokoll-2026_signert.pdf#page=3), 11 June 2026.
- **S3 (report citation):** [Regnskap Norge — Storforum Bransjeutvikling, October 2026](https://www.regnskapnorge.no/globalassets/dokumenter/storforum/storforum-okt-2026---bransjeutvikling---inkl.-lonn-og-karriere.pdf). Workday and industry figures.
- **S4 (checked):** [Regnskap Norge — KI: Helt avgjørende å være up-to-date](https://www.regnskapnorge.no/faget/artikler/bransjeaktuelt/ki-helt-avgjorende-a-vare-up-to-date/), 12 May 2026. Named practitioner testimony.
- [TRANSACT research programme](https://www.nord.no/en/research/research-at-the-faculties/research-at-nord-university-business-school/economic-analysis-and-accounting-division/transact) and [TRANSACT AI](https://www.nord.no/en/research/research-project/transact-ai).
- [NHH — bottom-up AI adoption](https://www.nhh.no/nhh-bulletin/artikkelarkiv/2025/april/ki-revolusjonen-skjer-ikke-pa-ledersamlingene/).
- [Datatilsynet/NTNU — M365 Copilot assessment](https://kudos.dfo.no/dokument/16f23faf-867c-4ee6-a698-7a90905625eb/filer/a10d137a-057c-4ac2-ba2d-f0a5d89fe2c8.pdf).
- [Finanstilsynet inspection 71478](https://tilsynsportalen.finanstilsynet.no/tilsynsportalen/rapport/71478), [inspection 65778](https://tilsynsportalen.finanstilsynet.no/tilsynsportalen/rapport/65778), and [DM Regnskap Oslo AS report](https://www.finanstilsynet.no/contentassets/ba0cf62021af40e9954d43a8bf1a4f0a/tilsynsrapport-og-vedtak---regnskapsselskap.pdf).
- [Regnskap Norge — GDPR fines and liability](https://www.regnskapnorge.no/faget/artikler/teknologi2/personopplysningsloven--erstatninger-og-overtredelsesgebyrer/); [AI webinar Q&A](https://www.regnskapnorge.no/aktuelt/webinar/Nar-KI-gjor-mer/).
- [Nordic accounting AI content analysis](https://www.researchgate.net/publication/418703964_Hva_betyr_KI_i_nordiske_regnskapssystemer_En_innholdsanalyse_av_offentlig_dokumentert_funksjonalitet) (Gemini reference; verify publication and methodology).
- [Revisjon og Regnskap — new accounting process](https://revregn.no/article/2026/10/Den%20nye%20regnskapsprosessen%20st%C3%A5r%20ikke%20i%20prosesskartet).
- [Dosa — audit-file preparation](https://dosa.no/slik-forbereder-du-revisjonsmappen-for-effektiv-revisjon/) (practitioner/vendor guide).
- [Tripletex — A-melding troubleshooting](https://hjelp.tripletex.no/hc/no/articles/4406376868881-Jeg-f%C3%A5r-feilmelding-n%C3%A5r-jeg-sender-inn-a-melding-Hvordan-l%C3%B8ser-jeg-det); [balance reconciliation](https://hjelp.tripletex.no/hc/no/articles/43195505284625-Avstemmingsmodul-Slik-avstemmer-du-balanse).
- [PowerOffice Go — voucher interpretation](https://hjelpesenter.poweroffice.no/bilagstolk-automatisk-tolking) and [bank reconciliation troubleshooting](https://hjelpesenter.poweroffice.no/bankavstemming-feilsoeking).
- [Capego — finalize annual accounts](https://support.wolterskluwer.no/manual/capego/capego-arsoppgjor-fane-ferdigstill-arsregnskapet).
- [DFØ — NAV reimbursements reconciliation](https://www.dfo.no/kundesider/regnskapstjenester/periode-og-arsavslutning/avstemmingsveiledninger/a7-nav-refusjoner).
- [Finago — A-melding errors](https://finago.no/support/l%C3%A6r-mer-om-feil-i-a-melding); [Vume — payroll reconciliation](https://vume.no/ansatte-og-lonn/avstemming-lonn/).
- [House of Control — contract handling and accounting](https://www.houseofcontrol.com/no/bloggen/en-regnskapsforers-guide-til-avtalehandtering-kostnads-og-inntektsfoing).
- [Aerus — Klarna, Vipps and Stripe reconciliation](https://aerus.no/avstemming-klarna-vipps-stripe/); [Vehi — import VAT](https://vehi.no/oppgjor-og-regnskap/innforsels-mva/).
- [Testbenken — AI tools in accounting](https://testbenken.no/verktoy/ai-i-regnskapsbransjen) (secondary evaluation; check individual vendor documentation).

**Decision:** preserve this report as a customer-discovery and synthetic-pilot resource. Verify the real workflow and its baseline with practitioners before expanding release scope. Never treat a synthetic pass or a research citation as authority to release confidential information.
