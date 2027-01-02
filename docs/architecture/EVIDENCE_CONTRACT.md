# Evidence Contract (`outputs/redactor/evidence_contract.py`)

**Contract Version:** `1.0`

Unified internal evidence contract shared by Document Redactor and the NDA AI Privacy Gateway.

## Entity Separation
1. **`Evidence`** — candidate detection record and category hypothesis (`candidate_id`, `detector_id`, `detector_version`, `source_id`, `dependency_group`, `workspace_id`, `document_id`, `page`, `region`, `category`, `text_span`, `bounding_box`, `confidence`, `confidence_calibrated`, `format_valid`, `checksum_valid`, `context_support`, `geometry_support`, `dictionary_support`, `mandatory`, `review_only`, `conflict_flags`, `provenance`, `processing_cost_ms`, `ui_state`).
2. **`MaskDecision`** — policy or arbitration outcome (`MASK` | `REVIEW` | `IGNORE`, `mandatory`, `policy_version`, `reason_codes`, `supporting_evidence_ids`).
3. **`UserResolution`** — explicit operator action (`CONFIRMED` | `REJECTED` | `EDITED` | `DIFFERENT_PEOPLE`), scoped to `workspace_id`.
4. **`VerificationRecord`** — independent post-processing verification result (`pdf_export` | `outbound_payload` | `sse_stream`).

## Invariants
- `confidence_calibrated` defaults to `None`: raw scores from heterogeneous detectors must **never** be treated as comparable calibrated probabilities.
- All detectors reading the same OCR pass share a common `dependency_group` (for example, `ocr:tesseract:rus+eng+nor`) so correlated OCR misses or hits are never counted as independent corroboration.
- `to_safe_log()` and `to_ui_meta()` **never** include raw document text, personal names, addresses, tokens, or filenames.
- `merge_evidence()` is deterministic and conservative:
  - `mandatory=True` propagates to the merged group and cannot be cleared or downgraded;
  - conflicting categories set `CATEGORY_CONFLICT` and route non-mandatory groups to `REVIEW_REQUIRED`;
  - overlapping OCR detectors from the same pass set `SHARED_OCR_DEPENDENCY`;
  - automatic candidate suppression from a single field label is prohibited.

## Adapters
`adapt_rule_finding`, `adapt_dictionary_finding`, `adapt_spatial_finding`, `adapt_indirect_finding`, `adapt_pack_finding`, `adapt_model_finding`, `adapt_gateway_span`, `adapt_finding_auto`, plus optional post-alpha Gateway financial review adapter `FinancialSpan.to_evidence` (`outputs/redactor/financial_evidence.py`, `detector_id="financial:contextual_evidence"`, `review_only=True`, `mandatory=False`, `ui_state="REVIEW_REQUIRED"`).
