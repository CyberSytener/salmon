# Community Pack Contract (`Salmon Pack v1`)

Implementation: [`outputs/redactor/salmon_packs.py`](../../outputs/redactor/salmon_packs.py).  
Built-in packs: [`packs/`](../../packs/README.md).

## Purpose
Extend country, language, industry, and document-type coverage **without retraining neural models** and **without executing arbitrary code**.

## Required Fields in Schema `1.0`
- `schemaVersion`: `"1.0"`
- `id`, `version` (semver), `name`
- `origin`: `"COMMUNITY"` | `"VERIFIED"` | `"SALMON_VERIFIED"`
- `license` (temporarily `"PENDING_DEPENDENCY_AUDIT"` until the dependency audit and project-owner licensing decision are finalized)
- `countries`, `languages`, `industries`, `applicability` (`anyMarkers`)
- `rules[]`: `id`, `category`, `labels`, `pattern`, `validator` (allowlist), `spatialDirections` (`inline` / `right` / `left` / `below` / `above`), `contextTerms`, `allowedDetectors`, `reviewOnly`, `suggestRecovery`, `description`
- `tests`: non-empty `positive` and `negative` arrays

## Fail-Closed Prohibitions
A pack is **rejected** if it contains any forbidden key (`code`, `exec`, `eval`, `python`, `script`, `allowExport`, `disableMandatory`, `removeMandatory`, `overridePolicy`, `network`, `url`, `workspaces`, `sql`), unsafe regular expressions (nested quantifiers, backreferences, lookarounds), exceeds resource limits, or fails either its embedded self-tests or independent verification checks.

## Resource Limits
- Pack file size: `262,144` bytes
- Rules per pack: `64`
- Pattern length: `256` characters
- Labels per rule: `32`
- Operations per document: `10,000`
- Execution time budget: `150 ms`
- Findings per document: `500`

## Provenance Signature (`Ed25519`)
A digital signature over canonical JSON (`sort_keys=True`) attests **provenance only** (`signatureProvenanceOnly: true`) and does **not** by itself certify rule correctness or disclosure safety.

## Presidio Compatibility
`import_presidio_recognizer()` safely converts declarative JSON or simplified YAML Presidio recognizer definitions into `Salmon Pack v1` format, followed by mandatory schema validation and positive/negative test execution.
