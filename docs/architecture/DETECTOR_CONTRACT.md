# Detector Contract

Every detector in Salmon (deterministic rules, `PhraseIndex` dictionaries, spatial field extractors, indirect quasi-identifier detectors, Community Packs, local LLM, and future SAAP components) must satisfy a single unified contract.

## Core Principles
1. **Provenance isolation:** every detector declares `detector_id`, `detector_version`, and `dependency_group` (`pdf_text_layer`, `ocr:tesseract:<lang>`, `ocr:recovery:<dpi>`, `xml:einvoice`, `gateway_text`).
2. **Fail-closed on error:** an OCR failure, model failure, or experimental-hook exception must never produce a silent miss or a false "safe" status.
3. **Mandatory-mask immutability:** no downstream detector, pack, or arbiter may remove or downgrade a finding marked `mandatory=True`.
4. **Bounded resource usage:** detectors execute within explicit wall-time, memory, and operation budgets (`resource_dispatch.py`, `salmon_packs.py`).
5. **Offline operation:** local detectors must operate with external network access completely disabled.
6. **Zero PII in logs:** raw document text, entity values, and filenames must never be written to diagnostic logs or exception messages.

## UI Visual States
- `MANDATORY_MASK` — mandatory policy or checksum-backed mask.
- `SUGGESTED_MASK` — suggested discretionary mask.
- `REVIEW_REQUIRED` — category conflict, indirect quasi-identifier combination, fuzzy name variant, or ambiguous candidate requiring human adjudication.
- `PROCESSING_FAILURE` — OCR, model, or export-verification failure.
- `USER_CONFIRMED` — mask explicitly confirmed by the operator.
