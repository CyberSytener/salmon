# Salmon Community Packs (`Salmon Pack v1`)

Declarative rule packs extend Salmon for specific countries, languages, industries, and document types **without retraining neural models** and **without executing arbitrary code**.

## Included Packs
- [`no-accounting.salmonpack.json`](no-accounting.salmonpack.json) — Norwegian Bokmål & Nynorsk (`Fødselsnummer`/`D-nummer`, `Org.nr`, `KID`, `Kontonummer`, `Kundenummer`/`Kundenr.`).
- [`eu-gdpr-core.salmonpack.json`](eu-gdpr-core.salmonpack.json) — EU/EEA core identifiers (`IBAN`, `EU VAT`, labeled passport/national ID).
- [`legal-nda-core.salmonpack.json`](legal-nda-core.salmonpack.json) — NDA matter/case codes and labeled project codenames.

## Licensing Status
Pack licensing is currently marked `PENDING_DEPENDENCY_AUDIT` pending final dependency audit and project-owner sign-off. No final repository-wide or pack license file has been committed yet.

## Security Model
Packs loaded by [`outputs/redactor/salmon_packs.py`](../outputs/redactor/salmon_packs.py):
- Cannot execute code, disable mandatory detectors, remove mandatory masks, alter global policy, access other workspaces, or make network requests.
- Enforce strict byte, rule, pattern length, ReDoS, operation, time, and match caps.
- Must pass embedded positive/negative tests **and** Salmon's independent benign-sentinel safety harness before loading.
- Optional `Ed25519` signatures attest provenance (`COMMUNITY` vs `SALMON_VERIFIED`) only — a signature alone does **not** prove rule accuracy.
