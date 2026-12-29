"""P1 regression suite: unified Evidence contract, detector adapters,
conservative merge arbitration, explainability, shared PhraseIndex, and
indirect quasi-identifier REVIEW elevation in NDAGateway.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

import evidence_contract as ec
import hub
import nda_gateway
import phrase_index
import server


def test_evidence_contract_and_conservative_merge() -> None:
    # 1. confidence_calibrated defaults to None; raw confidences are not compared.
    e_rule = ec.adapt_rule_finding(
        {"page": 0, "kind": "identifier", "box": [0.1, 0.1, 0.3, 0.14], "source": "SNILS", "confidence": 0.99},
        ocr_used=True,
        ocr_lang="rus+eng+nor",
    )
    e_model = ec.adapt_model_finding(
        {"page": 0, "kind": "name", "box": [0.1, 0.1, 0.3, 0.14], "source": "LLM", "confidence": 0.42},
        model_id="local_llm",
        ocr_used=True,
        ocr_lang="rus+eng+nor",
    )
    assert e_rule.confidence_calibrated is None
    assert e_model.confidence_calibrated is None
    assert e_rule.dependency_group == "ocr:tesseract:rus+eng+nor"
    assert e_model.dependency_group == "ocr:tesseract:rus+eng+nor"

    # 2. Zero PII / raw text in to_safe_log() and to_ui_meta().
    safe = json.dumps(e_rule.to_safe_log(), ensure_ascii=False)
    ui = json.dumps(e_rule.to_ui_meta(), ensure_ascii=False)
    assert "SECRET" not in safe and "Alice" not in safe
    assert "detectorId" in ui and "why" in ui and "dependencyGroup" in ui

    # 3. Conflicting detectors: mandatory=True stays MASK & sticky; CATEGORY_CONFLICT & SHARED_OCR_DEPENDENCY flagged.
    merged = ec.merge_evidence([e_rule, e_model])
    assert len(merged) == 1
    grp = merged[0]
    assert grp["mandatory"] is True
    assert grp["decision"].action == "MASK"
    assert grp["uiState"] == "MANDATORY_MASK"
    assert "CATEGORY_CONFLICT" in grp["conflictFlags"]
    assert "SHARED_OCR_DEPENDENCY" in grp["conflictFlags"]
    assert grp["reviewOnly"] is False

    # 4. Non-mandatory conflicting detectors promote to REVIEW_REQUIRED (never auto-reject).
    e_a = ec.adapt_spatial_finding({"page": 1, "kind": "identifier", "box": [0.2, 0.2, 0.4, 0.24], "source": "Поле · ID"})
    e_b = ec.adapt_model_finding({"page": 1, "kind": "other", "box": [0.2, 0.2, 0.4, 0.24], "source": "LLM"})
    merged_nm = ec.merge_evidence([e_a, e_b])
    assert len(merged_nm) == 1
    assert merged_nm[0]["mandatory"] is False
    assert merged_nm[0]["decision"].action == "REVIEW"
    assert merged_nm[0]["uiState"] == "REVIEW_REQUIRED"
    assert "CATEGORY_CONFLICT" in merged_nm[0]["conflictFlags"]

    # 5. scan_page attaches non-breaking evidence metadata.
    lines = {1: ("Email: audit42@example.invalid", [(0, 6, (0.1, 0.1, 0.2, 0.12)), (7, 30, (0.21, 0.1, 0.5, 0.12))])}
    findings, _ = server.scan_page(0, lines, False)
    assert len(findings) == 1
    assert findings[0]["text"] == "audit42@example.invalid"
    ev = findings[0]["evidence"]
    assert ev["contractVersion"] == ec.CONTRACT_VERSION
    assert ev["detectorId"] == "rule:contact"
    assert ev["dependencyGroup"] == "pdf_text_layer"


def test_shared_phrase_index_and_indirect_qi_in_gateway() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        old_home = os.environ.get("REDACTOR_HUB_DIR")
        h = hub.KnowledgeHub(Path(tmp) / "hub.db")
        try:
            gw = h.gateway
            principal = h.rbac.resolve_principal("")
            ws = gw.create_or_update_workspace(
                "matter-qi",
                "Matter QI",
                policy_mode="STRICT_NDA",
                require_approval=False,
                allowed_providers=["local", "mock"],
            )
            assert ws["id"] == "matter-qi"

            # Add custom term + exception sharing phrase_index.PhraseIndex.
            t_in = gw.add_custom_term("matter-qi", "Анна Ли", kind="name", is_exception=False)
            t_ex = gw.add_custom_term("matter-qi", "Анна Ли парк", kind="name", is_exception=True)
            assert t_in["isException"] is False and t_ex["isException"] is True

            # Record per-workspace "different people" decision (opaque HMAC only).
            dp = gw.record_different_people("matter-qi", "Anna Hansen", "Ana Hansen", actor="analyst")
            assert dp["recorded"] is True
            assert len(gw.list_different_people("matter-qi")) == 1
            assert len(gw.list_different_people("default")) == 0

            # Exception phrase must not be masked by custom dictionary, while standalone name is masked.
            prep_ex = gw.prepare_request(
                principal,
                "Встреча прошла рядом с Анна Ли парк, но пришла сама Анна Ли.",
                workspace_id="matter-qi",
                provider="mock",
                include_rag=False,
                use_local_model=False,
            )
            payload_ex = json.dumps(prep_ex["outboundPayload"], ensure_ascii=False)
            assert "Анна Ли парк" in payload_ex
            assert "сама [PERSON_" in payload_ex or "сама Анна Ли." not in payload_ex

            # Indirect quasi-identifier triple elevates gateway decision to REVIEW.
            qi_text = "Role: Director\nAge: 46\nDepartment: Logistics"
            prep_qi = gw.prepare_request(
                principal,
                qi_text,
                workspace_id="matter-qi",
                provider="mock",
                include_rag=False,
                use_local_model=False,
            )
            assert prep_qi["decision"] == "REVIEW", prep_qi
            assert "indirect_quasi_identifier_review" in prep_qi["inspection"]["inspectorNotes"]
            assert "indirect_quasi_identifier_review" in prep_qi["inspection"]["reasons"]

            # Negative control: only 2 quasi-identifiers do not trigger REVIEW.
            prep_ok = gw.prepare_request(
                principal,
                "Role: Director\nAge: 46",
                workspace_id="matter-qi",
                provider="mock",
                include_rag=False,
                use_local_model=False,
            )
            assert "indirect_quasi_identifier_review" not in prep_ok["inspection"]["inspectorNotes"]
        finally:
            h.conn.close()
            if old_home is not None:
                os.environ["REDACTOR_HUB_DIR"] = old_home


def main() -> None:
    test_evidence_contract_and_conservative_merge()
    test_shared_phrase_index_and_indirect_qi_in_gateway()
    print("OK: verify_evidence_contract.py (Evidence contract, adapters, merge invariants, shared PhraseIndex, indirect QI REVIEW)")


if __name__ == "__main__":
    main()
