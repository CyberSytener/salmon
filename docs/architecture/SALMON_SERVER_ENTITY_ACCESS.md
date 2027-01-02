# SALMON Server — Controlled Document Discovery and Entity-Level Access

**Status:** Post-alpha architecture concept / research proposal; not an approved implementation or security certification.  
**Date:** 2027-01-02  
**Frozen offline alpha reference:** `52203d5d826c459045f7cbdf5fd9f093d06fe81d`  
**Scope:** Enterprise and institutional information access inside a trusted organizational environment.

## 1. Motivation

An employee who needs information often faces three distinct problems:

1. They do not know which document contains the evidence needed for a task.
2. They need only a part of a document, not every confidential field it contains.
3. They need a collection of relevant documents or excerpts, selected by criteria such as a time interval, a person, organization, account, topic, or an authorized combination of these.

A conventional document-wide access decision can be unnecessarily coarse. Giving full access to a document can expose unrelated confidential information; denying the entire document can prevent otherwise legitimate work.

SALMON Server should explore **controlled discovery, selectively disclosed document views, and occurrence-level access requests**. The goal is to allow authorized employees to find and use precisely the information needed for their work without giving them unrestricted access to the original records or the protected entity store.

The motivating observation concerns document-access friction in an institutional environment. It is not evidence of a formal government partnership, a verified public-sector market requirement, or readiness for classified or otherwise restricted government information.

## 2. Product split

### SALMON Server

A dedicated on-premises or organization-controlled host that provides:

- Source document storage and version identity.
- Authorized ingestion, document intelligence, local OCR, and evidence indexing.
- Encrypted confidential occurrence/value storage and scoped pseudonym mappings.
- Policy enforcement and identity integration.
- Permission-filtered search, derived document views and information packages.
- Local LLM hosting where appropriate, with restricted retrieval and no implied authority to disclose information.
- Request, approval, expiration, revocation, and audit services.

### SALMON Office Client

An employee-facing desktop application or appropriately secured internal interface that provides:

- Search and discovery limited to the employee's authorized scope.
- Document and excerpt viewers showing only permitted fields.
- Building a scoped, redacted evidence package from multiple documents.
- A request interface for additional document or occurrence access.
- Source references, visible redaction status and pending review indicators.
- Access to the employee's permitted decision/request history.

Keep encryption keys, unrestricted original records and unfiltered indices out of ordinary office clients. Client-side masking alone is not a security boundary; authorization must occur on the server before data is released. A local standalone SALMON edition remains useful without this server.

A deployment with separated storage, model-serving and policy-enforcement processes may be appropriate in larger organizations; a single-server prototype should remain an option for small firms. Actual trust boundaries, host administration, key management, authentication and deployment topology require independent design and review.

## 3. Separate three access capabilities

| Capability | Meaning | Example |
|---|---|---|
| Discover | Learn that a document or authorized fact exists, within an approved search scope | Find documents concerning an organization in an authorized date interval. |
| Read | View a server-generated representation of a document or excerpt with only permitted content | Read contract terms and dates while confidential amounts and banking details remain redacted. |
| Disclose | Obtain a specifically authorized protected value or additional content | Request access to one invoice's payment amount for a defined work purpose. |

These permissions are independent. A person who may read an already approved document view is not necessarily allowed to search for it using a protected identifier. A person who may discover a document is not automatically entitled to read its contents. A permission for one protected occurrence does not authorize every occurrence with the same value, the entire document, neighboring values, or all documents associated with an entity.

Permission to export, copy, generate an answer, create a package or call an external service must also be explicitly governed. An approval to **read** a value is not authority to transfer it outside the organization.

## 4. Proposed information and policy model

Extend the existing evidence-oriented architecture conceptually with a separate, server-enforced access and disclosure contract. This is a design direction, not a database schema migration.

- **Document revision:** organization/tenant, client or matter/workspace, document identity, revision hash, classification, source and retention boundary.
- **Entity occurrence:** stable occurrence identity tied to document revision and source coordinates (page/box, row/cell or text span), category, local entity link, confidence/evidence, confidentiality marking and mandatory-mask state. The same normalized value may occur under different policies in different documents.
- **Protected value:** encrypted source value and scoped pseudonym mapping, linked to occurrences. Sensitive values must not be exposed in document-view manifests or audit metadata.
- **Principal:** authenticated employee/service, role/group, organizational membership, allowed workspaces, relevant clearance or entitlement and delegated authority.
- **View:** a specific authorized representation of an immutable document revision; includes permitted content and appropriate redactions, but no raw hidden data in text layers, metadata, embedded files or cached artifacts.
- **Access request:** principal, operation, exact target revision/occurrence, purpose, requested scope and duration, request state, reviewer and decision provenance.
- **Grant:** explicit authorized scope, principal, target, allowed operation, purpose where required, expiry, revocable status, and policy/revision binding. A grant may be single-use or time-limited according to policy.
- **Package:** ordered authorized source references, per-document/per-occurrence policy decisions, exact package revision/digest and requested audience. Package formation does not broaden underlying access.
- **Audit event:** authenticated actor, operation, timestamp, permitted scope/target reference, policy version, outcome, approval reference and relevant trusted session/device context. Raw sensitive values, unrestricted search prompts and unnecessary personal/device data do not belong in standard logs.

Support policy decisions at document, workspace, classification, role/group, operation, value/occurrence, and derived-result levels. Apply an explicit deny-overrides and fail-closed policy when permissions, source identity, or review state are uncertain. More permissive organizational configurations may permit categories such as names or addresses while restricting financial amounts or banking details; this is a policy choice, not a universal confidentiality assumption.

A useful policy design may combine role-based access (RBAC) with attribute- and resource-based rules (ABAC), document/row-level security, and field/occurrence-level selectively disclosed representations. Research existing implementations and authorization platforms before building a custom policy language.

### Example policy (illustrative only)

| Resource / operation | General project employee | Authorized finance employee |
|---|---|---|
| Search permitted contract titles and public metadata | Allowed if document discovery policy permits | Allowed within assigned scope |
| Read counterparty name, permitted dates and relevant clauses | Allowed if document and field policies permit | Allowed within assigned scope |
| Read bank account or confidential contract sum | Redacted | Allowed if role, workspace and applicable field policy permit |
| Request one hidden sum | Allowed to request only if target is discoverable and request policy permits | Allowed if additional entitlement is needed |
| Reveal a protected value | Denied without specific valid authorization | Depends on current policy/grant |
| Export original/raw document or send to external AI | Denied without separately authorized operation | Denied without separately authorized operation |

Document classification and workspace constraints remain in force even when a role normally sees a particular type of entity.

## 5. Example workflows

### A. Find a relevant document without knowing its name

The employee enters a permitted search query, such as contracts associated with a named organization in 2025. The server evaluates discovery authorization before returning candidates, counts, snippets, filenames, source references or model context. It may return only safe metadata, an authorized excerpt or a generic result based on the applicable policy.

Search for a protected bank account, personal identifier or confidential amount must be independently authorized. A hit, no-hit, result count, ranking change or response time can disclose a hidden relationship, even when no original value is shown. An unentitled employee must not receive a search oracle for protected information.

### B. Read only information relevant to a task

The employee opens a contract view. SALMON generates a server-side representation according to the employee's document and occurrence entitlements. A name, date, clause or contextual fact may be visible while salary, agreed prices, account details or other protected values remain masked. Mandatory protections and classification restrictions cannot be removed by normal client controls.

The approved view must not contain raw masked values in a selectable text layer, metadata, hidden objects, attachments, filenames, caches or document preview responses.

### C. Request a specific protected value

1. Employee selects a visible redaction indicator for a discoverable occurrence and submits a narrowly scoped request with a work purpose and requested duration.
2. Server verifies identity, existing policy, source revision and request eligibility.
3. Authorized reviewer receives sufficient source context, but only within that reviewer's own entitlements.
4. Approval or denial creates a scoped, auditable decision. The user receives a notification that does not reveal the protected value before authorization.
5. Before revealing anything, server revalidates the grant, requester, policy and source revision. Expired, revoked, superseded or mismatched grants fail closed.
6. The employee receives only the specifically permitted value or updated view, not an unrestricted decryption key or underlying document.
7. Log the request, decision and actual disclosure as separate events. Audit trails must distinguish requested, denied, approved, viewed and exported states.

Revocation can prevent future server access but cannot retract information a person has already seen, copied, photographed or otherwise retained. The design must not promise otherwise.

### D. Build an authorized information package

The employee requests a package of documents or excerpts associated with a permitted time range, organization, matter or search criterion. SALMON resolves relevant material within authorized discovery scope, creates selectively disclosed representations, identifies missing/withheld evidence without leaking restricted existence, and attaches permitted provenance/citations.

Each package is governed by its intended audience and release context. Combining individually permitted excerpts can reveal a protected amount or relationship indirectly (for example when two visible totals allow a hidden component to be calculated). Re-evaluate confidentiality and inference risks across the assembled package, not merely each file independently. Restrict subsequent sharing according to policy and record the approved package digest.

## 6. Search, AI and confidentiality boundaries

- Apply access constraints to index lookup, candidate retrieval, ranking, result counts, snippets, facets, autocomplete, embeddings, citations, answer generation, attachments, temporary files, caches and export. Filtering a final AI answer is not sufficient if an untrusted component received restricted input.
- Avoid probing the existence of restricted entities through different queries, negative answers or metadata. Return a policy-appropriate response without revealing why an unauthorized item was omitted.
- Use scoped entity links and occurrences rather than treating a shared pseudonym as universal authorization. Identical public and private values require separate decisions.
- An LLM may propose relevant sources, categories or draft requests but must not determine its own authority, grant access, or bypass the policy engine. Prompt injection in source documents must not turn into privileged tool actions.
- Treat computed values, aggregates, cross-document relationships and new summaries as derived evidence with provenance. Authorization to access inputs does not necessarily authorize every derived output or recipient.
- Keep local-only processing as the first prototype boundary. External LLM access would require separate explicit policy, reviewed payload and exact destination/model/adapter/serialized-request binding, atomic approval consumption and independent validation.
- Redaction and pseudonymization reduce exposure, but they do not automatically make a document anonymous, public, or appropriate for every employee.
- For more sensitive institutional use, classification and need-to-know take precedence over usefulness. Do not assume a sanitized view of every classified document is eligible for discovery or release.

## 7. Security and audit design questions

Before implementation, explicitly model:

1. Identity lifecycle, service identities, group changes, delegation, reviewer conflicts, least privilege and separation of duties.
2. Cross-tenant/workspace and document-revision isolation, including same-value occurrences and similarly named entities.
3. Encryption at rest and in transit, key custody and rotation, backup/recovery, server-admin threat model and memory exposure. Encryption alone does not restrict a privileged server operator.
4. Reliable policy versioning, revocation, concurrent requests and atomic decision enforcement at access time.
5. Tamper-evident audit chain, trusted timestamps, controlled audit-reader roles, retention and periodic verification. A hash chain by itself is not a guarantee against a privileged administrator rewriting history.
6. Client caches, print/export/clipboard policy, local temporary artifacts, document fingerprints and replay risks.
7. Search-result side channels, private information inferred from aggregated views and policy conflicts.
8. Fail-closed behavior on unavailable identity/policy/vault service, stale revisions, corrupted artifacts, invalid scope, unresolved evidence and failed verification.
9. Operational deployment, security assessment and organizational approval. A ministry or regulated organization may impose additional requirements; those must be independently established before deployment. Do not market the research concept as compliant with a specific public-sector security regime.

## 8. Relationship to current SALMON

Existing foundations to evaluate for reuse:

- Workspace isolation and role/policy machinery in the Gateway and Knowledge Hub.
- Confidential entity matching, encrypted local storage and pseudonymization.
- Evidence Contract and document-specific provenance.
- Revision/policy binding, explicit disclosure review, audit-chain primitives and pixel-verified PDF export.
- Norway Cycle 06 occurrence-scoped authorization research. Its fictional trusted ledger is not a production authentication/authorization service.
- Norway Cycles 07–08 financial confidentiality and derived-value inference research.
- The current financial-evidence review branch, which is additive and review-only, not authority to release anything.

These components are promising building blocks, not proof of a secure multi-user server. Authentication of distinct employees, document and field permissions, secure server-side search, revocable access, client/server separation, multi-user concurrency and operational security require dedicated work. The existing standalone alpha remains independent.

## 9. Post-alpha staged evaluation (proposed)

**Stage 0 — Requirements and threat model:** Interview people who regularly request document access; obtain non-confidential workflow examples. Compare established authorization/ABAC/search implementations and archival standards. Define authorized discovery, view, occurrence disclosure, and export contracts. Do not request actual government records.

**Stage 1 — Local synthetic prototype:** Two clients/matters, three synthetic employee roles and an authorized reviewer. Demonstrate filtered discovery, selectively disclosed document views and exact occurrence-level requests. Start with local/mock identities and synthetic documents; clearly mark the limits of mocks.

**Stage 2 — Secure server prototype:** Authenticate users against a selected identity system, implement grant/revocation and server-side policy enforcement at each access boundary. Add protected storage, exact-revision views, package generation and audit events. Preserve existing mandatory masks. No external providers.

**Stage 3 — Independent adversarial and usability evaluation:** Validate access matrix, search and inference edge cases, revocation, auditability, invalid grants and concurrent workflows. Compare task completion, human access-request effort and reviewer burden against a conventional document-level approval workflow. Measure outcomes instead of promising time savings.

**Stage 4 — Controlled organizational pilot (conditional):** Only after owner-approved licensing, independent security review and actual organization-specific requirements are satisfied. Start on fictional data; define a real-data eligibility gate separately.

### Minimal synthetic acceptance examples

| Test | Required prototype behavior |
|---|---|
| General employee queries authorized organization/date | Returns only discoverable documents and permitted metadata. |
| Same employee queries a restricted account | No unauthorized existence, count, snippet, answer or source reference. |
| Employee opens redacted view | Protected amount/account absent from released bytes and hidden structures; mandatory masks intact. |
| Reviewer grants one valid occurrence | Exactly permitted occurrence can be revealed under current grant; other equal-valued occurrences remain protected. |
| Change source revision, policy, principal or grant status | Stale, foreign, expired and revoked disclosures fail closed. |
| Attempt to compile package across workspaces | Only authorized sources participate, with no cross-workspace leakage. |
| Combine excerpts revealing an otherwise protected value | Hold or restrict the derived output for explicit review; no automatic release. |
| Review or disclosure action occurs | Correct actor, scope, timestamp and outcome logged without plaintext protected values. |
| Local-only server processes the package | No external provider request; verify application and independent network boundaries. |
| Compare ordinary access request process to occurrence request | Measure actual search, approval, wait and review effort; do not infer savings from synthetic test counts. |

## 10. Positioning and decision

SALMON Server could evolve from a document redaction tool into an organization-controlled knowledge access layer: **identify relevant authorized information, deliver a policy-specific view, and allow narrowly scoped disclosure with provenance and accountability**.

The product should complement existing document management, archive and accounting systems instead of replacing them. Future read-only integration candidates include SharePoint, iManage, Acadre, cBrain F2, KMD WorkZone and other organization-approved systems. These are candidates for research, not confirmed supported connectors.

Keep this architecture as a post-alpha direction. It is not a request to expand the frozen alpha, enable experimental hooks, expose the Gateway externally or begin development in the active research/product branches. Build only after validating the user need and security boundaries.

## 11. Extended product vision: one organizational workspace

**Status:** Additional post-alpha product direction, recorded 2027-01-02. This extends Sections 2–10; it does not change the alpha release gate.

SALMON should evolve toward a coherent, organization-controlled workplace for confidential information rather than a collection of unrelated AI utilities. Use the following working product names:

- **SALMON Desktop:** an autonomous, local-first office application. An individual can process documents on their own computer without a mandatory SALMON cloud account, subscription or server connection. Local project/workspace data remains separate from organizational data.
- **SALMON Server:** an organization-operated storage, policy, search, document-processing and shared computing service. The organization controls its deployment, users, keys, documents, models and external-network policy.
- **Teams & Workspaces:** a common organizational space with separated departments, projects, clients/matters, individual workspaces and roles. Authorized staff may collaborate across boundaries only through explicit policy.
- **SALMON Chat (working name):** lightweight internal collaboration organized around authorized documents, evidence, access requests and decisions. It is an optional later layer, not a prerequisite for standalone or server use.

A standalone device, a networked office client and the central server must have explicitly different trust and storage boundaries. Joining an organizational workspace must not silently upload personal/local documents or make corporate material available to every device. Separate local and organizational contexts in the interface, identity, storage, caches, search, logs and model sessions. Moving or copying data between contexts must be a deliberate policy-checked operation. Offline standalone work remains independent; offline corporate caches, if supported later, require their own expiration, protection and revocation model and must not imply permanent offline access.

### Network and identity

Corporate VPN or an equivalent private organizational network is a possible transport and deployment boundary. VPN membership, IP address, device ownership, or physical location alone never establishes entitlement to information. Use authenticated encrypted connections, independently verified employee and service identities, explicit session lifetimes, and server-side authorization at every access boundary. Evaluate reuse of an existing organization-managed identity provider rather than inventing authentication infrastructure.

An illustrative role structure includes organization administrator, workspace administrator, employee, reviewer/approver, auditor and restricted service identity. Administrative authority is distinct from permission to read documents or reveal protected fields. Allow role- and attribute-based policy, individual grants, workspace membership and classification restrictions to combine without bypassing mandatory protections. Audit access to the audit trail itself. Group changes, revoked sessions, lost devices and departed employees must invalidate future access; do not promise to erase already copied information.

## 12. Shared local computing and task-oriented intelligence

The server may host local models and perform inference (including token generation), OCR, indexing and document processing for ordinary low-power office PCs. The desktop client should remain responsive while the server schedules computationally intensive work. This can consolidate hardware resources, reduce the need to run large models on every workstation and offer useful AI workflows without sending confidential information to third-party model providers.

Prefer three complementary execution paths, with selection based on validated capability and task requirements rather than model size alone:

1. **Deterministic tools:** exact decimal arithmetic, statistics, reconciliation, validation, dates, aggregation and other operations where reproducible results are required. Preserve typed values, units, currency, period and source references.
2. **Compact specialized models:** CPU-friendly classifiers, extraction, OCR assistance, embedding/retrieval or domain-specific tasks; their output is candidate evidence, not a disclosure authorization.
3. **Local general-purpose models:** complex question answering, evidence synthesis, explanation and natural-language interfaces to approved tools. A locally hosted model is not automatically a trusted principal; it receives only the evidence permitted for the requesting user and operation.

Use a shared scheduler with per-user/workspace isolation, resource quotas, bounded queues, cancellation and predictable CPU/RAM/GPU limits. Isolate conversation context, model KV/prompt caches, retrieval state and job results across principals. Avoid raw document content in operational telemetry. Validate outputs and derived results against current access policy before delivering or sharing them. Revalidate authorization if a job runs long enough for access, source revision or policy to change. A local model must not gain unrestricted vault access, run arbitrary tools or connect to an external provider by default.

Select models and tools only after evaluating reproducibility, Norwegian and multilingual performance, memory and latency on realistic equipment, supply-chain provenance and redistribution rights. Do not assume that an open-weight model is open-source software or freely redistributable. The server architecture should permit model replacement without replacing the confidentiality or evidence contract.

## 13. Evidence-centered internal collaboration

The proposed chat layer should solve a narrow problem first: employees need to discuss the same corporate evidence without distributing the complete underlying record to everyone in a conversation.

Support minimal channels or project threads, direct messages where policy permits, permission-aware document references, comments, access-request notifications and decision history. Do not build a general-purpose Slack replacement in the first iteration; reuse established messaging/transport components where practical, provided the authorization boundary remains enforceable.

### Example: one contract, three authorized representations

A lawyer, accountant and project manager discuss the same contract revision in a shared thread. Illustratively, the lawyer may see legal clauses, the accountant may see authorized amounts and banking details, and the manager may see permitted milestones. Each user's actual entitlements depend on workspace, classification, occurrence policy and current grants. The shared document reference identifies the same source revision; it is not an unrestricted bearer link or an attachment containing the full original. Clicking it requests a server-authorized representation.

A reviewer can approve an occurrence-level request within the discussion. The notification indicates a permitted status change; it must not reveal the hidden value. Each later view, including previews, citations and AI answers, is evaluated for the recipient's current permissions. Access changes must govern future fetches even for historical messages or forwarded references. Discussion membership does not automatically grant source access.

### Collaboration-specific security requirements

- Authorize channel membership, search and message visibility independently from document discovery, reading, disclosure and export. Do not reveal the existence of a restricted document through channel previews, links, titles or mentions.
- Do not materialize one privileged view for the entire conversation. Shared messages, files, generated answers and summaries are themselves releases to an audience; evaluate them as such. A posting user's access does not confer that access on recipients.
- Prevent unintended leakage through link unfurling, quoted text, attachments, previews/thumbnails, full-text indexing, notification delivery, logs, local caches, forwarded messages, bots and integrations. Treat user-written text and uploaded files as new content that can contain confidential data, even if the original document reference is safe. Hold uncertain high-risk shares for review; do not claim perfect automatic detection or prevention of manual copying.
- An assistant in a thread must act within an explicitly authorized identity and scope. For a shared answer, it may not use private evidence merely because the initiating user can read it. Evaluate recipient-specific answers or restrict shared answers to mutually authorized evidence; preserve provenance and derived-disclosure checks.
- Keep external integrations and outbound messaging disabled by default in the initial local pilot. No automatic declassification, secret restoration or distribution of raw documents through chat.

Measure whether this evidence-centered workflow reduces duplicate attachments, document-search time, access requests and reviewer effort against existing organizational workflows. Its potential advantage over ordinary chat is narrower, policy-aware collaboration, not demonstrated superiority over established messaging products.

## 14. Product identity, trust and pricing philosophy

Proposed positioning: **Your data. Your computers. Your rules.**

The owner's product vision is to make the core product free, open-source, and useful without a mandatory subscription or vendor account. A self-hosted organization should be able to control its own compute, information and identities. Organizational employee accounts are necessary for multi-user authorization; they are distinct from a required vendor/cloud account. Avoid monetization through the sale or exploitation of personal or confidential data. Core local workflows should not depend on an external AI subscription. External providers, if ever enabled, remain optional and independently governed.

The proposed launch demonstration dramatizes the pricing decision: start at $100/month, reduce to $10/month, then remove the remaining digit to reveal $0/month for the free core. The narrative expresses frustration with recurring subscriptions and asks why users should trust free software. Answer through inspectable source code, absence of mandatory vendor registration, and demonstrably local operation rather than a slogan alone. Encourage users to inspect the code themselves or with their own AI tools. Source availability is not a substitute for security assessment.

Treat this as a proposed product philosophy and presentation, not a current availability or pricing announcement. The exact scope of the free distribution, licensing, third-party redistribution, deployment/operating costs and any optional paid support or implementation services must be resolved before public claims. Self-hosting still has hardware, electricity and administration costs. No claim of complete data protection, license compliance or unrestricted public-sector suitability should be made without evidence.

## 15. Scope control and proposed delivery order

Keep the frozen offline alpha independent. Its pending Windows acceptance and licensing gates are not replaced by this vision. Do not begin chat or server implementation on the frozen alpha branch or widen its release scope.

After alpha validation and practitioner discovery:

1. Prove controlled shared storage and role-based views with synthetic documents, two isolated workspaces, multiple authenticated users and read-only access.
2. Add narrowly scoped requests, grants, revocation, policy-aware search and audit; evaluate cross-workspace isolation and source revisions.
3. Prototype shared local computing with bounded task routing and per-user job isolation. Demonstrate deterministic results and source citations before broader AI functionality.
4. Add document-centered threads and notifications only after the underlying access contract is proven. Test historical references, forwards, mixed-entitlement participants, altered roles, recipient changes, revoked sessions, cached content and AI-derived disclosure.
5. Compare practical time savings with real reviewers using fictional data, conduct independent security evaluation, and require deployment-specific approval before real confidential materials enter a pilot.

These stages are a roadmap, not a commitment to implement every feature. Prefer the smallest coherent prototype demonstrating the core value. The existing workspace, evidence, pseudonymization, vault and audit primitives may reduce development effort, but a secure networked multi-user system is not simply a small UI extension; authentication, concurrency, client/server trust, lifecycle and disclosure boundaries need their own engineering and validation.
