# Salmon Threat Model & Channel Inventory (SAL-001)

**Version:** 1.0 · December 25, 2026  
**Scope:** `outputs/redactor/` (local HTTP server, SQLite + AES-256-GCM Vault storage, Foundry, NDA Space & AI Privacy Gateway, OpenAI-compatible `/v1/*` proxy, browser UI).

## 1. Architecture and Trust Boundaries

```mermaid
flowchart LR
  User["Local Operator / UI (CSP script-src 'self')"] -->|"X-Redactor: local + Origin check"| Server["HTTP Server (127.0.0.1)"]
  ExtClient["OpenAI SDK / Agent"] -->|"Authorization: Bearer slmn_..."| Server
  Server --> Auth["RBAC + Workspace/Matter ACL"]
  Auth --> Vault["CryptoVault (AES-256-GCM + HMAC-SHA256)"]
  Auth --> Hub["KnowledgeHub + SQLite/FTS5 (sanitized only)"]
  Auth --> Foundry["FoundryEngine (RO SQL + TEMP VIEW ACL + Decimal)"]
  Auth --> Gateway["NDAGateway (4-Layer Detection + 2nd-Pass Inspector)"]
  Gateway --> LocalLLM["Local llama.cpp (127.0.0.1 loopback)"]
  Gateway --> Router["ProviderRouter (HTTPS + Allowlist + NoRedirect)"]
  Router --> CloudLLM["External LLM (openai_compatible / gemini_openai / anthropic)"]
  Router --> Audit["gateway_audit_log (SHA-256 hash chain)"]
```

**Trust boundaries:**
1. **Trusted Local Boundary:** the Salmon process listening on `127.0.0.1`, decrypted `DEK` in RAM (until `LOCK` is invoked), `source_blobs`, and `SLM1$` encrypted fields.
2. **Deterministic Pseudonymized Boundary (`DECLASSIFIED`):** `sanitized_text`, `chunks_fts`, `domain_objects.sanitized_props_json`, `.zip` evidence packets, and CSV exports accessible to `CONTRACTOR` / `AUDITOR` roles.
3. **Untrusted External Boundary:** cloud LLM providers (`openai_compatible`, `gemini_openai`, `anthropic`), ingested documents (which may carry prompt injections), model responses, external web URLs, IMAP mailboxes, and public registries.

## 2. RBAC Role Matrix and Workspace ACL Isolation

| Role | `read:declassified` | `read:classified` | `ingest` / `verify` | `sql:classified` | `lineage:read` | `rbac:manage` / `vault:manage` | NDA Workspace Access |
|---|---|---|---|---|---|---|---|
| `ADMIN` | Yes | Yes | Yes | Yes | Yes | Yes | All (or scoped via explicit `rbac_workspace_grants`) |
| `ANALYST` | Yes | Yes | Yes | Yes | Yes | No | Assigned `grants` only (or `default`) |
| `AUDITOR` | Yes | No | No | No | Yes | No | Assigned `grants` only (or `default`) |
| `CONTRACTOR` | Yes | No | No | No | No | No | Assigned `grants` only (or `default`) |

**Secure defaults:** when started with `REDACTOR_SECURE_DEFAULTS=1`, the unauthenticated role defaults to `NONE` (all protected APIs return `HTTP 401` without a valid Bearer token).

## 3. Channel Inventory (14 Critical Paths)

| # | Channel | Potential Threat | Implemented Control | Verification |
|---|---|---|---|---|
| 1 | `POST /api/gateway/prepare` | Leakage of novel PII/NDA terms from user prompt, filenames, metadata, or superseded revisions | Fail-closed Vault (`423`), 4-layer detector (rules + legal entities / tax IDs / Org.nr / FNR / contract IDs + NDA custom terms + local LLM), filename stripping, `is_current=1` filter, 2nd-pass inspection of serialized JSON | `verify_gateway.py`, `gateway_leakage_bench.py` |
| 2 | `POST /api/gateway/execute` | Payload tampering after approval, dispatch under `DENY` or `LOCAL_ONLY`, or failed mandatory local inspection | `SHA-256` binding (`approvedPayloadHash`, otherwise `HTTP 409`), hash re-verification immediately prior to dispatch, hard block on `DENY` / `LOCAL_ONLY` / mandatory local-model failure, single-use `PREPARED` anti-replay status | `verify_gateway.py` |
| 3 | `POST /v1/chat/completions`, `GET /v1/models` | `X-Redactor` bypass, anonymous access, leakage across multi-turn message history | Mandatory `Authorization: Bearer slmn_...` without `X-Redactor: local`, `Origin`/`Host` validation, sanitization of all `messages` and system insertions, scoped rehydration only with `read:classified` | `verify_gateway.py`, `gateway_leakage_bench.py` |
| 4 | External LLM egress (`openai_compatible`, `gemini_openai`, `anthropic`) | Cleartext HTTP, unauthorized hosts, HTTP 302 redirect exfiltration, leakage in `LOCAL_ONLY` mode | HTTPS required (except loopback for local tests), exact `allowedHosts`, `NoRedirectHandler`, payload size cap, timeout, global `egress_mode=LOCAL_ONLY`, API keys stored under `AES-256-GCM` | `verify_gateway.py` |
| 5 | `POST /api/hub/cloud-bridge` | Fail-open when Vault is locked, novel PII leakage in user question | Mandatory `_require_unlocked()` (`HTTP 423`), novel-PII scan on prompt text, workspace ACL enforcement | `verify_hub.py`, `verify_gateway.py` |
| 6 | `POST /api/hub/sql` | Cross-workspace reads via `main.sources` / `chunks_fts`, SQL injection, DB mutation | `PRAGMA query_only=ON`, C-level `set_authorizer`, per-`workspace_id` `TEMP VIEW` projection, direct `main.<scoped>` and `chunks_fts` access denied, sensitive column masking (`SENSITIVE_SQL_COLUMNS`) | `verify_gateway.py`, `verify_security.py` |
| 7 | `POST /api/hub/search`, `POST /api/hub/v1/context` | Cross-tenant retrieval, exposure of `SUPERSEDED` revisions | `s.workspace_id=?` and `s.is_current=1` enforced prior to ranking and return, `hub_ws_auth` | `verify_gateway.py`, `pilot_e2e_bench.py` |
| 8 | `GET /api/hub/packet`, `/dataset/*`, `/security/backup` | Long-lived Bearer token exposure in URL query strings | Single-use 60-second tickets `?ticket=...` (`/api/hub/security/ticket`), `workspace_id` filtering, binary scrubbing | `verify_gateway.py`, `verify_security.py` |
| 9 | `POST /api/hub/ingest-url`, `ingest-imap`, webhooks, public registries | SSRF and `LOCAL_ONLY` egress bypass | `check_external_egress` before every outbound socket call + SSRF block on private/loopback IP ranges | `verify_hub.py`, `verify_gateway.py` |
| 10 | SQLite / WAL / FTS5 / `source_blobs` / `domain_objects` | Plaintext PII, NDA terms, or API keys at rest; regression during MDM entity merge | `AES-256-GCM` + `HMAC-SHA256`, `nda_custom_terms` applied at ingest, union of replacement maps across all `domain_object_sources` when merging `Counterparty` entities | `verify_gateway.py`, `verify_security.py` |
| 11 | `gateway_audit_log` and `audit_log` | Tampering or deletion of audit entries, secret leakage into logs | `SHA-256` hash chain (`prev_hash -> entry_hash`), `verify_audit_chain()` verification, raw secrets and API keys excluded from log records | `verify_gateway.py` |
| 12 | Model responses and documents (prompt injection) | Fabricated citations, HTML/JS execution, policy override | Strict CSP (`script-src 'self'`, `textContent` rendering in UI), `[Source #N]` citation verification, `promptInjectionFlagged` indicator, zero tool-calling grants to external LLMs | `verify_gateway.py` |
| 13 | Clipboard / browser UI | Clickjacking, CSRF, caching of sensitive responses | `Cache-Control: no-store`, `frame-ancestors 'none'`, `Origin` and `X-Redactor: local` checks, no inline JS | `server.py`, `verify_gateway.py` |
| 14 | Key lifecycle, deletion, and backups | Master-key compromise, residual data from deleted sources | Master-key rotation (`rotate_master_key` re-encrypting `SLM1$`/`SLMB1` and recomputing `HMAC-SHA256` + `VACUUM`), cascading `delete_source` + WAL checkpoint, encrypted `.zip` backup with SHA-256 manifest | `verify_gateway.py` |

## 4. Known Limitations and Operational Caveats

- **RAM scrubbing in CPython:** `vault.lock()` clears Python key references and mutable buffers where supported, but the CPython allocator does not guarantee immediate physical zeroization of every transient immutable `str`/`bytes` copy in heap pages or OS swap.
- **Residual pseudonymization risk:** rare domain facts, unique financial figures, or writing style can indirectly identify a counterparty even after direct identifiers are masked. For matters prohibiting any external processing, enforce **`LOCAL_ONLY`** mode.
- **ML detection completeness:** `0` prohibited disclosures across the fixed 1,050-case adversarial suite confirms regression behavior on that benchmark, not a mathematical proof for arbitrary unstructured documents without human `SHA-256` payload review.
- **SSD physical deletion:** `PRAGMA secure_delete=ON` + `VACUUM` + `wal_checkpoint(TRUNCATE)` overwrite SQLite pages logically, but NVMe/SSD controller wear leveling and OS snapshots require full-disk encryption (BitLocker / FileVault / LUKS).
