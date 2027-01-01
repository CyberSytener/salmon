# Salmon — Product Vision & Engineering Roadmap

**Version:** 0.4 · January 1, 2027  
**Baseline:** `CyberSytener/salmon`, branch `feat/nda-privacy-gateway` / `integration/alpha-release-candidate` (incorporating `origin/main` @ `39b812c`, integration baseline `322be4a`, Gateway P0 fixes `ed53a1d`, CI/portable wheel license audit `14c892f`, Codex alpha release-safety fixes `dbfaf9e9` & `f9c4887f`, and RC verification/hardening).  
**Research synchronization:** SAAP Cycles 01–03 (`6275200`) and Norway Document Intelligence Cycles 01–08 (`origin/research/norway-document-intelligence` @ `f443b6e4cda723e1255b8bbd4c1593fc3e28edad`, isolated orphan research branch — not merged into product).  
**Status:** engineering milestones M0–M3, pixel-level and trailer/Catalog PDF metadata verification (`pdf_verify.py`), workspace isolation, unified `Evidence` contract, declarative `Community Packs` across Gateway and UI, `EHF 3.0 / Peppol / Factur-X` parser, runtime + portable + CI dependency license audit (`tools/license_audit.py`), self-diagnostics (`diagnose.py`), fail-closed offline CLI (`salmon_cli.py`), provider-bound single-use wire approvals (`approvalSha256` / `comparisonSha256`), atomic `CONSUMED` claim and mandatory external local-model inspection (`nda_gateway.py`), offline portable alpha `LOCAL_ONLY` enforcement (`portable_layout.py`), reproducible 2-workspace Norwegian accounting pilot (`outputs/redactor/pilot/nda-pilot/`), and isolated SAAP hooks (`saap_hooks.py`, all `DISABLED` by default) are implemented and verified in Linux CI (`22/22` `ci-regression`, `4/4` `detection`). Clean Windows-VM build & acceptance (`SAL-021`, **`PENDING`** per [`WINDOWS_ALPHA_ACCEPTANCE_CHECKLIST.md`](portable-build/WINDOWS_ALPHA_ACCEPTANCE_CHECKLIST.md)), external security review (`SAL-025`), customer pilot discovery (`SAL-026`), and final project licensing (`PENDING_DEPENDENCY_AUDIT`) remain open (`[ ]`).

## 0. Architecture & Research Alignment (SAAP Cycles 01–03 + Norway Cycles 01–08)

Full audit and provenance boundary: [`docs/research/SAAP_INTEGRATION_STATUS.md`](research/SAAP_INTEGRATION_STATUS.md).  
Architecture contracts & checklists: [`EVIDENCE_CONTRACT.md`](architecture/EVIDENCE_CONTRACT.md) · [`DETECTOR_CONTRACT.md`](architecture/DETECTOR_CONTRACT.md) · [`COMMUNITY_PACK_CONTRACT.md`](architecture/COMMUNITY_PACK_CONTRACT.md) · [`SAAP_INTEGRATION.md`](architecture/SAAP_INTEGRATION.md) · [`DEPENDENCY_LICENSE_AUDIT.md`](architecture/DEPENDENCY_LICENSE_AUDIT.md) · [`WINDOWS_ALPHA_ACCEPTANCE_CHECKLIST.md`](portable-build/WINDOWS_ALPHA_ACCEPTANCE_CHECKLIST.md).

**Target 7-stage pipeline:**
`Input Acquisition → Structural Analysis → Candidate Generation → Evidence Arbitration → Policy Enforcement → Mask Generation / Pseudonymization → Independent Export Verification`.

**Revised priority tiers (P0–P4):**
- **P0 — Security and fail-closed isolation (implemented & verified in Linux CI):** NDA workspace and editor-token isolation, UI state reset and stale-request cancellation (`AbortController`), pixel-level + trailer/Catalog PDF metadata/outline/XMP verification (`pdf_verify.py`), chunk-safe SSE (`StreamingAliasRehydrator`), zero PII in logs/errors, fail-closed CLI export (`OCR_FAILURE` / `MODEL_DEGRADED` / `UNRESOLVED_REVIEW`), workspace `POLICY_DRIFT` hash binding, real `server.model_chunks()` Layer 3 invocation preserving 2-character tokens, mandatory server-owned local-model inspection for all external targets, provider-bound single-use wire approvals (`approvalSha256` / `comparisonSha256` pinning endpoint, model, monotonic provider revision, and exact wire body bytes across `openai_compatible`, `gemini_openai`, and `anthropic`), atomic `PREPARED → CONSUMED` claim blocking concurrent/uncertain replay, strict HTTP option/selector validation, and hard `LOCAL_ONLY` external-provider & registry-sync lockout in the portable offline alpha.
- **P1 — Contracts, dependency governance, and explainability:** unified `Evidence` contract, strict separation of `MASK` / `REVIEW` / `USER_CONFIRMED`, shared `phrase_index.PhraseIndex` across Redactor and Gateway, declarative `Community Packs` (`Salmon Pack v1`), isolated SAAP hooks (`DISABLED` by default), 7-wheel portable + 11-package CI wheel license verification (`tools/license_audit.py --check`), and canonical English technical documentation.
- **P2 — Domain specialization and deferred research gates (isolated from production defaults):**
  - *Validated & retained:* Norwegian checksum validators (`FNR` / `D-nummer` / `Org.nr` / `KID` / `Kontonummer`), `EHF 3.0 / Peppol UBL` and `Factur-X CII`, minimal 4-package core `requirements.txt` (7 pinned wheels in portable Windows bundle), and stock Salmon Tesseract OCR (`Cycle 02: KEEP SALMON`).
  - *Deferred research tracks (`f443b6e4`, automatic external disclosure unsupported):*
    1. **Authenticated disclosure authorization & registry locks (`Cycles 05–06`):** require an authenticated, revocable local approval store, fresh export-time scope verification, and separate verified-registry governance before allowing any per-occurrence `KEEP` (`MaskDecision.IGNORE`) or `Org.nr` public-company exception (document-supplied labels are never trusted to grant public status).
    2. **OCR & degraded scan coverage (`Cycles 01–02, 05`):** close the scan gap observed in Cycle 01 (`5/11` scanned pages fully covered vs `110/110` native; `44/133` scan targets lost in extraction) on multi-page noisy scans, camera skew, stamps, and crossing spans.
    3. **Reviewer workload & human trials (`Cycles 04–06`):** safe contextual review increased unresolved decisions by `+21.9%` in Cycle 05 (`301` vs `247`) and required `27` prior ledger instructions across `6` pages in Cycle 06; measure real human review times and correction rates before changing review defaults.
    4. **Rizzo & MiniLM licensing clearance (`Cycles 03–04`):** resolve `rizzo-pii-0.3B` transitive redistribution terms (Gemma-derived tokenizer, derived ONNX exports, training mixture, Ai4Privacy/Llama notices alongside upstream AGPL binaries) and `privaite-pii-minilm` standalone parity/notice terms (`BSD-3-Clause` + PrivAiTe/Presidio coupling) before bundling any third-party NER weights.
    5. **Confidential financial information & arithmetic inference (`Cycles 07–08` @ `f443b6e4`):** Cycle 07's post-prepare endpoint/model drift gap is now closed in product (`f9c4887f` + `04c7e96`), and Cycle 08's contextual financial prototype detected `28/29` private source amount candidates and `5/5` derived calculation candidates for review across `32` synthetic snippets (vs `4/29` masked by deterministic baseline rules alone), **but** missed `1/29` bare contract amount under *"Særvilkår"* (case 15) without warning and leaves multi-fact subtraction inference unresolved. Automatic financial disclosure remains unsupported, and external execution stays disabled in the offline portable alpha.
- **P3 — Pilot readiness and packaging:** clean air-gapped Windows-VM build & acceptance (`SAL-021`, `PENDING` checklist execution), independent security review (`SAL-025`), and supervised customer pilots (`SAL-026`).
- **P4 — Enterprise scale:** driven by validated customer demand (SSO, multi-user deployment, managed infrastructure).

**Explicitly excluded from production defaults at this stage:** `N6` (`0.6B` field classifier + rules/packs, opt-in supervised candidate only), `Rizzo 0.3B`, `MiniLM int8`, Cycle 06/08 experimental financial/ledger prototypes, automatic external disclosure without human review, `MG6` mask shrinking (`122 px` overflow risk), a universal learned Micro Router, Sequential Controller `C5`, single-label candidate veto (`A2`), GLiNER, and any new mandatory runtime dependencies.

**Open commercial strategy (no artificial feature crippling):**
- Three deployment modes: **(1) Fully Local**, **(2) BYOK** (customer-managed provider keys), and **(3) Managed Gateway** (optional Salmon-operated service).
- No artificial page caps, document limits, local-inference restrictions, or mandatory cloud accounts. Pseudonym reversal tables and source documents remain inside the customer's trusted local boundary.
- **Licensing:** final repository license decision remains open pending full dependency and model redistribution sign-off (`PENDING_DEPENDENCY_AUDIT`).

## 1. Product Vision

**Salmon is a local corporate knowledge and context-governance layer positioned between enterprise data sources and AI models.**

> Your knowledge. Any AI. Your control.

Models are interchangeable commodities; corporate knowledge, cross-document lineage, access rights, and disclosure rules belong to the organization. Salmon enables teams to query and reason over internal records without granting an external LLM unconstrained access to the company archive.

The platform unifies four subsystems:

| Subsystem | Responsibility |
|---|---|
| Knowledge | Ingestion, typed domain objects, revisions, history, evidence spans, retrieval |
| Intelligence | OCR, entity extraction, domain-tuned models, entity resolution, quality scoring |
| Privacy | Classification, scoped pseudonyms, key management, workspace ACLs, disclosure rules |
| Gateway | Context packaging, model routing, outbound payload inspection, response grounding, audit |

**Initial target customer:** small accounting practices in Norway (roughly 5–50 employees). Legal practices follow as a secondary segment once matter-isolation workflows are validated. This remains a customer-discovery hypothesis rather than confirmed market demand.

**First commercial outcome:** an accountant receives a verifiable, source-linked answer across invoices, payments, contracts, and counterparty history without manually cross-checking dozens of files, while a partner or compliance reviewer can audit exactly which fields were disclosed and under which policy.

**What we explicitly do not claim:** absolute mathematical anonymity, automatic legal compliance with every NDA or GDPR clause, error-free automated analysis, or replacement of a qualified accountant or lawyer. Pseudonymized facts can remain commercially sensitive; client policies may prohibit cloud dispatch altogether (`LOCAL_ONLY`).

## 2. MVP Boundary

A single local Windows instance, two isolated client workspaces, a local archive of PDF/DOCX/XLSX/CSV/TXT documents plus a structured record connector; source-grounded retrieval, queries to a local model and one approved cloud provider, and local rehydration of authorized aliases. Cloud egress is disabled by default. Pilot engagements start exclusively on synthetic or explicitly cleared materials.

Representative workflow: *"Which invoices are overdue, which payments are linked to them, and what payment terms are specified in the underlying contracts?"* Salmon checks workspace permissions, retrieves current document revisions, computes totals and due-date deltas locally in exact decimal arithmetic, assembles a bounded context package, inspects the serialized outbound payload, dispatches only permitted fields, verifies cited sources in the response, and rehydrates aliases locally. If external disclosure is disallowed, the request runs locally or halts.

Out of scope for MVP: full Palantir-scale platform breadth, autonomous write-back into ERPs, foundation-model pretraining, new media formats, additional country registries, Kubernetes orchestration, wholesale backend rewrites, or decorative 3D graph visualizations.

## 3. Existing Codebase: Evolve, Do Not Rewrite

| Module / Contract | Existing Foundation | Required Hardening |
|---|---|---|
| `outputs/redactor/hub.py` | Ingestion, SQLite, revisions, FTS5/embedding search, pseudonyms, evidence API | Pre-retrieval ACLs, current-revision filtering, safe projection, scoped alias rehydration |
| `outputs/redactor/foundry.py` | Domain objects, read-only SQL, actions, audit | Verified decimal domain math, object-level ACL views, lineage for derived facts |
| `outputs/redactor/security.py` | AES-GCM, HMAC, DPAPI/PBKDF2, RBAC roles | Hardened defaults, workspace isolation, at-rest storage and key-rotation verification |
| `outputs/redactor/server.py` | Local HTTP APIs, `v1/records`, `v1/context`, `cloud-bridge` | Unified authentication boundary and outbound egress enforcement |
| `outputs/redactor/app.js` | Redactor UI, Ontology explorer, copy-based Cloud Bridge | Governed Gateway chat, outbound payload preview, decision statuses, source links |
| `evaluation/`, `training/`, `weights/` | Benchmarks, regression suites, Salmon v4, PEFT adapters | Independent Gateway benchmarks, reproducible CI, pinned portable release manifest |

References: [API contract](https://github.com/CyberSytener/salmon/blob/9baeee9475896f8268db643ff76230c6ce34da07/evaluation/CONTRACT.md), [Cloud Bridge](https://github.com/CyberSytener/salmon/blob/9baeee9475896f8268db643ff76230c6ce34da07/outputs/redactor/hub.py#L2633-L2683), [RBAC](https://github.com/CyberSytener/salmon/blob/9baeee9475896f8268db643ff76230c6ce34da07/outputs/redactor/security.py#L543-L550), [Salmon v4 benchmark](https://github.com/CyberSytener/salmon/blob/9baeee9475896f8268db643ff76230c6ce34da07/evaluation/results/salmon-v4/README.md).

## 4. Target Request Execution Contract

```text
User / service identity + workspace + purpose
  -> Authorize (before retrieval)
  -> Retrieve authorized, current evidence
  -> Resolve entities and compute locally
  -> Classify / apply disclosure policy
  -> Build exact outbound payload
  -> Validate / approve / bind payload hash
  -> Model router (local / permitted cloud / deny)
  -> Validate answer and citations
  -> Rehydrate scoped aliases locally
  -> Render answer + audit event
```

Core invariants: deny by default; on uncertainty, fall back to local execution, human review, or denial; treat documents and LLM outputs as untrusted inputs; never allow a model to grant permissions or mutate policy. No UI component, connector, or analytics routine may call an external LLM directly outside the Gateway. External model traffic must traverse the governed transport layer, and auxiliary network paths (embeddings, ASR, public registries) must respect explicit egress controls.

Core domain structures:

- `Principal`, `Workspace`, `SourceRevision`, `EvidenceRef` — caller identity, isolation boundary, document revision, and evidence span.
- `ContextRequest` — request ID, principal, workspace, purpose, query, token/character budget, and target provider/model.
- `DisclosureDecision` — `ALLOW | MASK | LOCAL_ONLY | DENY | REVIEW`, policy version, reason codes, permitted fields, and recipient. Conflicts always resolve to the most restrictive decision.
- `ContextPackage` — authorized snippets, opaque source references, local computation outputs, scoped pseudonyms, quality flags, and `SHA-256` digest of the exact serialized outbound payload.
- `ResponseEnvelope` — model answer, verified citations, grounding status, and authorized rehydrations; `AuditEvent` — immutable record of actor, timestamp, recipient, policy version, and payload hash without logging raw secrets.

Python dataclasses and JSON Schema validation suffice for the single-process architecture; Protobuf or service decomposition is deferred until genuine multi-process requirements arise. Existing `v1/context` remains backward-compatible while subject to workspace ACLs and disclosure policy.

## 5. Engineering Backlog

**P0 — blocks sensitive data egress. P1 — blocks supervised product pilot. P2 — post-pilot expansion.** Completion of every item requires automated or reproducible acceptance verification.

### Epic A — Access Control & Outbound Disclosure Safety (P0)

- [x] **SAL-001 — Threat model and channel inventory.** Document trust boundaries, RBAC roles, data classes, all HTTP/network paths, clipboard, exports, logs, caches, temp files, and attachments. Acceptance: data-flow diagram, threat matrix, and automated test or documented limitation for every critical channel.
- [x] **SAL-002 — Secure defaults.** Disable anonymous `ADMIN` in hardened mode, enforce header-only Bearer tokens, `Origin`/CSRF checks, session expiry, and safe first-run bootstrap. Acceptance: protected APIs reject unauthenticated calls; token revocation is verified by test.
- [x] **SAL-003 — Workspace/Matter ACL.** Bind explicit workspace scope to sources, domain objects, graph edges, indexes, queries, and caches; enforce access before ranking and before output. Acceptance: Principal A cannot read Workspace B via search, SQL, graph, export, counters, caches, APIs, or alias rehydration; legacy DB migration tested.
- [x] **SAL-004 — Policy Engine.** Deterministic disclosure decisions across data categories, sources, purpose, principal, model, and destination. Acceptance: test matrix covers explicit denials, rule conflicts, unknown classifications, `STRICT_NDA` / `LOCAL_ONLY`, manual approval, and policy version history.
- [x] **SAL-005 — Full outbound inspection.** Inspect user prompt, serialized outbound JSON, domain facts, filenames, section headers, metadata, attachments, and conversation history; treat unknown state or failed OCR/model inspection as unsafe. Acceptance: novel unindexed secrets, failed mandatory local model checks, or a locked Vault never dispatch externally; misleading `0% PII` badges removed; manual approval bound to exact payload `SHA-256`.
- [x] **SAL-006 — Unified egress boundary.** Explicit host allowlists, HTTPS/TLS enforcement, timeouts, `NoRedirectHandler`, payload limits, and global `LOCAL_ONLY` enforcement across embeddings, connectors, and legacy endpoints. Acceptance: mock transport and socket guards confirm zero unauthorized outbound requests.
- [x] **SAL-007 — At-rest storage and key lifecycle.** Verify zero plaintext PII across SQLite/FTS/WAL, backups, temp files, logs, exports, and browser caches; support encrypted backup/restore, cascading source deletion, and master-key rotation. Acceptance: canary tests and backup round-trip pass; RAM and SSD deletion limits documented.

### Epic B — AI Privacy Gateway Completion (P1, gated on Epic A for cloud egress)

- [x] **SAL-008 — Unified provider interface.** Local `llama.cpp`, offline `mock`, and cloud `openai_compatible` / `gemini_openai` / `anthropic` adapters. Acceptance: uniform request/error/timeout/limit semantics; API keys never appear in logs.
- [x] **SAL-009 — Gateway orchestrator.** End-to-end `authorize → retrieve → decide → validate → dispatch → verify → rehydrate → audit` pipeline under a single request ID. Acceptance: dispatched wire JSON matches the approved `SHA-256` hash; direct bypass paths eliminated.
- [x] **SAL-010 — Scoped pseudonym map.** Separate persistent internal entity IDs from workspace- and request-scoped external pseudonyms. Acceptance: foreign, unknown, or unissued tokens never rehydrate; permissions are re-verified locally before substitution.
- [x] **SAL-011 — Grounded response verification.** Validate `[Source #N]` existence and workspace authorization, flag unsupported claims, and neutralize prompt-injection instructions in documents or responses. Acceptance: fabricated citations are flagged/rejected; external LLMs receive zero tool-calling privileges.
- [x] **SAL-012 — Tamper-evident audit trail.** Log request ID, principal, decision, policy version, provider/model, source refs, payload size/hash, and status in a `SHA-256` hash chain without storing raw secrets. Acceptance: full decision lineage reconstructible and verified by `verify_audit_chain()`.

### Epic C — Corporate Context & Accounting Ontology (P1)

- [x] **SAL-013 — Canonical accounting ingestion.** PDF/DOCX/XLSX/CSV/UBL/CII → `Contract` / `Invoice` / `Payment` / `Counterparty` with typed fields and currencies. Acceptance: reference archive ingests with structured error reporting; monetary values retain provenance.
- [x] **SAL-014 — Provenance and revision currency.** Track source ID, revision, page/section/cell, timestamp, and extraction quality; query current revisions by default and historical revisions explicitly. Acceptance: superseded invoices are never double-counted; conflicting values surface explicitly.
- [x] **SAL-015 — Retrieval benchmark.** Evaluate at least 100 grounded questions comparing FTS-only, embeddings, hybrid, and graph/SQL retrieval. Acceptance: target Recall@10 ≥ 90% and source precision ≥ 95% on held-out queries with strict workspace ACL checks.
- [x] **SAL-016 — Exact local financial arithmetic.** Overdue days, totals, currencies, periods, and payment-to-invoice reconciliation computed deterministically with `Decimal`. Acceptance: 100% match against reference totals; distinct currencies (`NOK`, `EUR`, etc.) are never summed implicitly.
- [x] **SAL-017 — Entity resolution and organizational memory.** Combine verified registry IDs, multi-attribute signals, and BRREG/GLEIF history while routing ambiguous matches to human review. Acceptance: zero automatic merges of unverified candidates; precision/recall measured on rename and similar-name test sets.

### Epic D — User-Facing Product & Packaging (P1)

- [x] **SAL-018 — Workspace UI.** Client matter creation, ingestion status and quality indicators, re-processing/deletion, and source explorer without requiring CLI access.
- [x] **SAL-019 — Gateway UI.** Three-pane transparency (`Local input → Approved outbound → Answer with sources`), model selector, `LOCAL_ONLY` toggle, block reasons, and manual hash-bound approval without false security claims.
- [x] **SAL-020 — Verifiable citations and human feedback.** Source page/cell navigation, extracted-field correction, and entity confirmation creating auditable new revisions.
- [ ] **SAL-021 — Portable pilot release.** Reproducible Windows bundle with pinned dependencies, manifest hashes, third-party licenses, self-diagnostics, backup workflow, and operator guide. Acceptance: independent operator launches on a clean air-gapped Windows VM without manual Python setup.

### Epic E — Verification & Commercial Validation (P1)

- [x] **SAL-022 — Reproducible CI.** Automated regression and isolated detection suites on every push/PR using temporary vaults, synthetic fixtures, and pinned dependencies.
- [x] **SAL-023 — Adversarial leakage suite.** 1,050 disclosure probes covering novel prompt secrets, OCR failures, mixed languages, filenames, metadata, cross-tenant access, replay attempts, prompt injection, local-model failures, and locked vaults. Acceptance: `0` prohibited external dispatches verified at the transport boundary.
- [x] **SAL-024 — End-to-end pilot benchmark.** 1,000 documents across two workspaces and 100 grounded questions against a fixed reference oracle. Acceptance: ≥ 90% E2E accuracy, 100% decimal arithmetic accuracy, `0` prohibited or cross-tenant leaks, and recorded p50/p95 latencies.
- [ ] **SAL-025 — Independent security & release review.** Clean-room build and threat-model verification by a second engineer; external security review and contractual sign-off required prior to processing real NDA documents.
- [ ] **SAL-026 — Customer discovery & paid pilot validation.** 15–20 interviews with Norwegian accounting practices, 3 repeatable workflows, 3 demo/pilot commitments, and willingness-to-pay validation from at least one firm (using synthetic data until SAL-025 closes).

### Epic F — Post-MVP Expansion (P2)

- [x] **SAL-027 — Second and third cloud LLM adapters with side-by-side quality/cost comparison on identical approved context.**
- [ ] **SAL-028 — Accounting system connectors (e.g., Tripletex) and enterprise repositories**, starting with read-only, explicitly scoped contracts.
- [ ] **SAL-029 — Retrieval scaling to 10,000+ documents** (profiling, ANN indexing if warranted, incremental background indexing).
- [ ] **SAL-030 — Domain-specific model adaptation** on cleared real-world forms, contextual sensitivity, and hard identifiers, prioritizing recall and downstream document utility over raw parameter count.
- [ ] **SAL-031 — Multi-user deployment, SSO, administrative ACL delegation, and governed policy rollout** driven by enterprise customer pull.
- [ ] **SAL-032 — Salmon Clay UI polish** (bespoke source iconography, processing transitions, lineage visualization) preserving strict accessibility and clarity; non-blocking for pilot.

## 6. Milestones and Execution Order

| Milestone | Backlog Items | Exit Gate |
|---|---|---|
| M0 — Security baseline | 001–007, initial 022–023 | Zero unguarded egress paths; workspace ACLs and fail-closed defaults verified |
| M1 — Gateway vertical slice | 008–012, 019 | Full request lifecycle verified on `mock` and local model, then on one approved cloud API using synthetic fixtures |
| M2 — Accounting workflow | 013–018, 020 | Reproducible invoice/contract reconciliation with verifiable source lineage |
| M3 — Pilot-ready | 021–026 | Clean-VM portability, independent audit, measured operator utility, agreed operational limits |
| M4 — Expansion | 027–032 | Prioritized strictly by customer pull, empirical bottlenecks, and measured ROI |

Milestones are gated on verification evidence rather than fixed calendar promises. Real cloud egress remains blocked whenever M0 security invariants fail.

## 7. Product Metrics and Go/No-Go Criteria

| Metric | Initial Baseline | Pilot Target Gate |
|---|---|---|
| PII detection (synthetic, strict span) | Salmon v4: P 91.76%, R 85.89%, F1 88.73% | Per-category independent report; detection metrics never substitute for egress enforcement |
| Prohibited outbound disclosures | Unverified end-to-end | `0` across ≥ 1,000 adversarial probes (regression gate, not universal proof) |
| Cross-tenant disclosures | Unverified | `0` across full multi-channel ACL test matrix |
| Source Recall@10 | Unverified on accounting queries | ≥ 90% |
| Source citation precision | Unverified on target corpus | ≥ 95% |
| End-to-end answer accuracy | No unified benchmark | ≥ 90% on fixed grounded workflow |
| Financial calculations | Code present, unverified oracle | 100% exact match on bounded multi-currency suite |
| Operator time savings | Unmeasured | ≥ 30% on repeatable accounting tasks including human review overhead |
| Commercial willingness to pay | Unproven | ≥ 1 firm negotiating or signing a paid pilot |

Thresholds represent engineering and commercial validation hypotheses. If downstream utility falls short, narrow the workflow scope; if a security gate fails, halt external egress expansion.

## 8. Engineering Discipline and Definition of Done

Every change requires traceable requirements, positive and negative regression tests, reproduction commands, explicit limitations, and security-impact assessment. Schema or vault migrations require backup and rollback verification. Model or heuristic changes require frozen evaluation splits, pinned artifact SHA-256 digests, per-category metrics, and independent pixel/wire verification. Network-facing code requires offline mock-transport tests verifying exact serialized wire payloads.

Refactor incrementally (`policy`, `gateway`, `identity`, `retrieval`) behind stable contracts rather than rewriting working subsystems wholesale. The root `README.md` presents Salmon as a Private Context Engine & NDA AI Privacy Gateway, with `Redactor` operating as an integrated local redaction module.

**Long-term direction:** Salmon evolves into local-first corporate context infrastructure combining organizational memory, domain ontology, access governance, cryptographic evidence, and interchangeable AI models—validated on real operator workflows rather than feature checklists or model parameter counts.

**Document scope note:** status checkboxes reflect verified repository tests and published research reports on `feat/nda-privacy-gateway`; clean-room Windows VM validation and external third-party security review remain open prerequisites before handling live client NDA material.
