"""Unified internal Evidence contract for Salmon Document Redactor and NDA Gateway.

Design invariants (aligned with SAAP Research Cycles 01-03):
- Distinct types for candidate existence (``Evidence``), masking decision
  (``MaskDecision``), user resolution (``UserResolution``), and independent
  export verification (``VerificationRecord``).
- ``confidence_calibrated`` defaults to ``None``; raw confidences from different
  detectors MUST NOT be compared as probabilities.
- Detectors sharing the same OCR pass carry the same ``dependency_group`` so
  correlated errors are visible during arbitration.
- ``to_safe_log()`` and ``to_ui_meta()`` never include raw sensitive text, PII,
  or raw filenames.
- ``merge_evidence()`` is deterministic and conservative: ``mandatory=True`` is
  sticky and cannot be downgraded or dropped, conflicts trigger
  ``REVIEW_REQUIRED``, and no candidate is auto-rejected from a single label.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from hashlib import sha256
import time
from typing import Any

CONTRACT_VERSION = "1.0"

UI_STATES = (
    "MANDATORY_MASK",
    "SUGGESTED_MASK",
    "REVIEW_REQUIRED",
    "PROCESSING_FAILURE",
    "USER_CONFIRMED",
)


def make_candidate_id(
    detector_id: str,
    page: int | None,
    bounding_box: tuple[float, float, float, float] | None,
    text_span: tuple[int, int] | None,
    category: str,
) -> str:
    """Stable opaque identifier without embedding sensitive content."""
    box_key = ",".join(f"{v:.5f}" for v in bounding_box) if bounding_box else ""
    span_key = f"{text_span[0]}:{text_span[1]}" if text_span else ""
    raw = f"{detector_id}|{page}|{box_key}|{span_key}|{category}"
    return "ev_" + sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class Evidence:
    candidate_id: str
    detector_id: str
    detector_version: str = "1.0"
    source_id: str = ""
    dependency_group: str = "pdf_text_layer"
    workspace_id: str = "default"
    document_id: str = ""
    page: int | None = 0
    region: str = ""
    category: str = "other"
    text_span: tuple[int, int] | None = None
    bounding_box: tuple[float, float, float, float] | None = None
    confidence: float | None = None
    confidence_calibrated: float | None = None
    format_valid: bool | None = None
    checksum_valid: bool | None = None
    context_support: bool = False
    geometry_support: bool = False
    dictionary_support: bool = False
    mandatory: bool = False
    review_only: bool = False
    conflict_flags: list[str] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)
    processing_cost_ms: float = 0.0
    ui_state: str = "SUGGESTED_MASK"

    def to_safe_log(self) -> dict[str, Any]:
        """Privacy-safe structured representation with zero PII, text, or filenames."""
        return {
            "contractVersion": CONTRACT_VERSION,
            "candidateId": self.candidate_id,
            "detectorId": self.detector_id,
            "detectorVersion": self.detector_version,
            "dependencyGroup": self.dependency_group,
            "workspaceId": self.workspace_id,
            "page": self.page,
            "category": self.category,
            "textSpan": list(self.text_span) if self.text_span else None,
            "hasBoundingBox": self.bounding_box is not None,
            "confidence": self.confidence,
            "confidenceCalibrated": self.confidence_calibrated,
            "formatValid": self.format_valid,
            "checksumValid": self.checksum_valid,
            "contextSupport": self.context_support,
            "geometrySupport": self.geometry_support,
            "dictionarySupport": self.dictionary_support,
            "mandatory": self.mandatory,
            "reviewOnly": self.review_only,
            "conflictFlags": list(self.conflict_flags),
            "processingCostMs": round(float(self.processing_cost_ms), 3),
            "uiState": self.ui_state,
        }

    def to_ui_meta(self) -> dict[str, Any]:
        """Compact non-breaking explainability metadata for UI rendering."""
        reasons: list[str] = []
        if self.checksum_valid:
            reasons.append("контрольная сумма подтверждена")
        elif self.format_valid:
            reasons.append("совпал формат значения")
        if self.dictionary_support:
            reasons.append("совпадение со словарём")
        if self.geometry_support:
            reasons.append("пространственная связь с подписью")
        if self.context_support:
            reasons.append("контекстный признак")
        if self.review_only:
            reasons.append("требуется ручная проверка")
        if self.conflict_flags:
            reasons.append("обнаружен конфликт свидетельств")
        if self.mandatory:
            reasons.append("обязательная маска политики")
        return {
            "contractVersion": CONTRACT_VERSION,
            "candidateId": self.candidate_id,
            "detectorId": self.detector_id,
            "detectorVersion": self.detector_version,
            "dependencyGroup": self.dependency_group,
            "mandatory": self.mandatory,
            "reviewOnly": self.review_only,
            "conflictFlags": list(self.conflict_flags),
            "uiState": self.ui_state,
            "checksumValid": self.checksum_valid,
            "formatValid": self.format_valid,
            "why": "; ".join(reasons) if reasons else "обнаружено правилом",
        }


@dataclass
class MaskDecision:
    candidate_id: str
    action: str  # "MASK" | "REVIEW" | "IGNORE"
    mandatory: bool = False
    policy_version: int = 1
    reason_codes: list[str] = field(default_factory=list)
    supporting_evidence_ids: list[str] = field(default_factory=list)


@dataclass
class UserResolution:
    candidate_id: str
    workspace_id: str
    resolution: str  # "CONFIRMED" | "REJECTED" | "EDITED" | "DIFFERENT_PEOPLE"
    actor_role: str = "ANALYST"
    decided_at: float = field(default_factory=time.time)
    note_code: str = ""


@dataclass
class VerificationRecord:
    verifier_id: str
    target: str  # "pdf_export" | "outbound_payload" | "sse_stream"
    ok: bool
    reason_code: str = ""
    page: int | None = None
    checked_count: int = 0
    duration_ms: float = 0.0

    def to_safe_log(self) -> dict[str, Any]:
        return asdict(self)


def _norm_box(box: Any) -> tuple[float, float, float, float] | None:
    if not box or len(box) != 4:
        return None
    return (float(box[0]), float(box[1]), float(box[2]), float(box[3]))


def _infer_dependency_group(ocr_used: bool = False, ocr_lang: str = "rus+eng+nor",
                            structured_source: str = "") -> str:
    if structured_source:
        return structured_source
    if ocr_used:
        return f"ocr:tesseract:{ocr_lang}"
    return "pdf_text_layer"


def _adapt_common(
    finding: dict[str, Any],
    *,
    detector_id: str,
    dependency_group: str,
    workspace_id: str = "default",
    document_id: str = "",
    mandatory: bool = False,
    review_only: bool = False,
    format_valid: bool | None = None,
    checksum_valid: bool | None = None,
    context_support: bool = False,
    geometry_support: bool = False,
    dictionary_support: bool = False,
    detector_version: str = "1.0",
    processing_cost_ms: float = 0.0,
) -> Evidence:
    page = finding.get("page")
    category = str(finding.get("kind") or finding.get("category") or "other")
    box = _norm_box(finding.get("box"))
    span = finding.get("span")
    text_span = (int(span[0]), int(span[1])) if span and len(span) == 2 else None
    cid = make_candidate_id(detector_id, page, box, text_span, category)
    is_review = bool(review_only or finding.get("reviewOnly"))
    is_mandatory = bool(mandatory or finding.get("mandatory"))
    if is_mandatory:
        ui_state = "MANDATORY_MASK"
    elif is_review:
        ui_state = "REVIEW_REQUIRED"
    else:
        ui_state = "SUGGESTED_MASK"
    return Evidence(
        candidate_id=cid,
        detector_id=detector_id,
        detector_version=detector_version,
        source_id=str(finding.get("source") or detector_id),
        dependency_group=dependency_group,
        workspace_id=workspace_id,
        document_id=document_id,
        page=page,
        region=str(finding.get("region") or ""),
        category=category,
        text_span=text_span,
        bounding_box=box,
        confidence=finding.get("confidence"),
        confidence_calibrated=None,
        format_valid=format_valid,
        checksum_valid=checksum_valid,
        context_support=context_support,
        geometry_support=geometry_support,
        dictionary_support=dictionary_support,
        mandatory=is_mandatory,
        review_only=is_review,
        conflict_flags=list(finding.get("conflictFlags") or []),
        provenance={"detectorFamily": detector_id.split(":")[0]},
        processing_cost_ms=processing_cost_ms,
        ui_state=ui_state,
    )


def adapt_rule_finding(finding: dict[str, Any], *, ocr_used: bool = False,
                       ocr_lang: str = "rus+eng+nor", workspace_id: str = "default",
                       document_id: str = "", checksum_valid: bool | None = None,
                       mandatory: bool | None = None) -> Evidence:
    cat = str(finding.get("kind") or "other")
    auto_mandatory = cat in ("secret", "financial", "identifier") if mandatory is None else mandatory
    return _adapt_common(
        finding,
        detector_id=f"rule:{cat}",
        dependency_group=_infer_dependency_group(ocr_used=ocr_used, ocr_lang=ocr_lang),
        workspace_id=workspace_id,
        document_id=document_id,
        mandatory=auto_mandatory,
        format_valid=True,
        checksum_valid=checksum_valid,
    )


def adapt_dictionary_finding(finding: dict[str, Any], *, ocr_used: bool = False,
                             ocr_lang: str = "rus+eng+nor", workspace_id: str = "default",
                             document_id: str = "") -> Evidence:
    is_variant = bool(finding.get("nameVariant"))
    return _adapt_common(
        finding,
        detector_id="dictionary:variant" if is_variant else "dictionary:phrase_index",
        dependency_group=_infer_dependency_group(ocr_used=ocr_used, ocr_lang=ocr_lang),
        workspace_id=workspace_id,
        document_id=document_id,
        mandatory=not is_variant,
        review_only=is_variant,
        dictionary_support=True,
    )


def adapt_spatial_finding(finding: dict[str, Any], *, ocr_used: bool = False,
                          ocr_lang: str = "rus+eng+nor", workspace_id: str = "default",
                          document_id: str = "") -> Evidence:
    return _adapt_common(
        finding,
        detector_id="spatial:label_value",
        dependency_group=_infer_dependency_group(ocr_used=ocr_used, ocr_lang=ocr_lang),
        workspace_id=workspace_id,
        document_id=document_id,
        mandatory=False,
        review_only=bool(finding.get("reviewOnly")),
        geometry_support=True,
        context_support=True,
        format_valid=True,
    )


def adapt_indirect_finding(finding: dict[str, Any], *, ocr_used: bool = False,
                           ocr_lang: str = "rus+eng+nor", workspace_id: str = "default",
                           document_id: str = "") -> Evidence:
    return _adapt_common(
        finding,
        detector_id="indirect:quasi_identifier",
        dependency_group=_infer_dependency_group(ocr_used=ocr_used, ocr_lang=ocr_lang),
        workspace_id=workspace_id,
        document_id=document_id,
        mandatory=False,
        review_only=True,
        context_support=True,
        geometry_support=True,
    )


def adapt_pack_finding(finding: dict[str, Any], *, pack_id: str, pack_version: str = "1.0",
                       ocr_used: bool = False, ocr_lang: str = "rus+eng+nor",
                       workspace_id: str = "default", document_id: str = "",
                       checksum_valid: bool | None = None) -> Evidence:
    return _adapt_common(
        finding,
        detector_id=f"pack:{pack_id}",
        detector_version=pack_version,
        dependency_group=_infer_dependency_group(ocr_used=ocr_used, ocr_lang=ocr_lang),
        workspace_id=workspace_id,
        document_id=document_id,
        mandatory=False,
        review_only=bool(finding.get("reviewOnly")),
        format_valid=True,
        checksum_valid=checksum_valid,
        context_support=bool(finding.get("contextSupport")),
        geometry_support=bool(finding.get("geometrySupport")),
    )


def adapt_model_finding(finding: dict[str, Any], *, model_id: str = "local_llm",
                        ocr_used: bool = False, ocr_lang: str = "rus+eng+nor",
                        workspace_id: str = "default", document_id: str = "") -> Evidence:
    return _adapt_common(
        finding,
        detector_id=f"model:{model_id}",
        dependency_group=_infer_dependency_group(ocr_used=ocr_used, ocr_lang=ocr_lang),
        workspace_id=workspace_id,
        document_id=document_id,
        mandatory=False,
        review_only=bool(finding.get("reviewOnly")),
        context_support=True,
    )


def adapt_gateway_span(category: str, start: int, end: int, *, detector_id: str,
                       workspace_id: str = "default", document_id: str = "",
                       dependency_group: str = "gateway_text",
                       mandatory: bool = True, review_only: bool = False,
                       checksum_valid: bool | None = None,
                       dictionary_support: bool = False,
                       context_support: bool = False) -> Evidence:
    finding = {
        "page": 0,
        "kind": category,
        "span": (int(start), int(end)),
        "source": detector_id,
        "mandatory": mandatory,
        "reviewOnly": review_only,
    }
    return _adapt_common(
        finding,
        detector_id=detector_id,
        dependency_group=dependency_group,
        workspace_id=workspace_id,
        document_id=document_id,
        mandatory=mandatory,
        review_only=review_only,
        format_valid=True,
        checksum_valid=checksum_valid,
        dictionary_support=dictionary_support,
        context_support=context_support,
    )


def adapt_finding_auto(finding: dict[str, Any], *, ocr_used: bool = False,
                       ocr_lang: str = "rus+eng+nor", workspace_id: str = "default",
                       document_id: str = "") -> Evidence:
    """Adapt an existing Redactor finding dict into an Evidence record."""
    source = str(finding.get("source") or "")
    low = source.casefold()
    if finding.get("nameVariant") or low.startswith("словарь") or "вариант фио" in low:
        return adapt_dictionary_finding(finding, ocr_used=ocr_used, ocr_lang=ocr_lang,
                                        workspace_id=workspace_id, document_id=document_id)
    if low.startswith("поле ·"):
        return adapt_spatial_finding(finding, ocr_used=ocr_used, ocr_lang=ocr_lang,
                                     workspace_id=workspace_id, document_id=document_id)
    if finding.get("reviewOnly") and "косвенн" in low:
        return adapt_indirect_finding(finding, ocr_used=ocr_used, ocr_lang=ocr_lang,
                                      workspace_id=workspace_id, document_id=document_id)
    if low.startswith("llm") or "модель" in low or "qwen" in low or "salmon" in low:
        return adapt_model_finding(finding, ocr_used=ocr_used, ocr_lang=ocr_lang,
                                   workspace_id=workspace_id, document_id=document_id)
    if low.startswith("pack:") or low.startswith("пакет ·"):
        pack_id = source.split(":", 1)[1].strip() if ":" in source else source.split("·", 1)[-1].strip()
        return adapt_pack_finding(finding, pack_id=pack_id or "community", ocr_used=ocr_used,
                                  ocr_lang=ocr_lang, workspace_id=workspace_id, document_id=document_id)
    has_checksum = any(k in low for k in ("iban", "карт", "luhn", "снилс", "snils", "org.nr", "fnr", "kid"))
    return adapt_rule_finding(
        finding,
        ocr_used=ocr_used,
        ocr_lang=ocr_lang,
        workspace_id=workspace_id,
        document_id=document_id,
        checksum_valid=True if has_checksum else None,
    )


def _boxes_overlap(a: tuple[float, float, float, float] | None,
                   b: tuple[float, float, float, float] | None) -> bool:
    if a is None or b is None:
        return False
    ix = min(a[2], b[2]) - max(a[0], b[0])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return False
    inter = ix * iy
    area_a = max(1e-9, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1e-9, (b[2] - b[0]) * (b[3] - b[1]))
    return (inter / min(area_a, area_b)) >= 0.5


def _spans_overlap(a: tuple[int, int] | None, b: tuple[int, int] | None) -> bool:
    if a is None or b is None:
        return False
    return a[0] < b[1] and b[0] < a[1]


def merge_evidence(items: list[Evidence], *, policy_version: int = 1) -> list[dict[str, Any]]:
    """Deterministically group overlapping Evidence items and produce MaskDecisions.

    Safety invariants:
    - ``mandatory=True`` on ANY member makes the merged group ``action="MASK"`` and
      ``mandatory=True``; it can NEVER be downgraded or dropped.
    - Disagreement on category sets ``CATEGORY_CONFLICT`` and promotes non-mandatory
      groups to ``REVIEW_REQUIRED`` (still preserving coverage).
    - Multiple detectors sharing the same ``ocr:*`` dependency group set
      ``SHARED_OCR_DEPENDENCY`` so correlated OCR errors remain explicit.
    - Never auto-rejects any candidate.
    """
    groups: list[list[Evidence]] = []
    for ev in items:
        placed = False
        for grp in groups:
            rep = grp[0]
            if rep.document_id != ev.document_id or rep.page != ev.page:
                continue
            if _boxes_overlap(rep.bounding_box, ev.bounding_box) or _spans_overlap(rep.text_span, ev.text_span):
                grp.append(ev)
                placed = True
                break
        if not placed:
            groups.append([ev])

    merged: list[dict[str, Any]] = []
    for grp in groups:
        categories = sorted({g.category for g in grp})
        detectors = sorted({g.detector_id for g in grp})
        dep_groups = sorted({g.dependency_group for g in grp})
        flags = sorted({f for g in grp for f in g.conflict_flags})
        mandatory = any(g.mandatory for g in grp)
        review_only = any(g.review_only for g in grp)
        if len(categories) > 1 and "CATEGORY_CONFLICT" not in flags:
            flags.append("CATEGORY_CONFLICT")
            if not mandatory:
                review_only = True
        if len(detectors) > 1 and len(dep_groups) == 1 and dep_groups[0].startswith("ocr:"):
            if "SHARED_OCR_DEPENDENCY" not in flags:
                flags.append("SHARED_OCR_DEPENDENCY")

        if mandatory:
            action = "MASK"
            ui_state = "MANDATORY_MASK"
        elif review_only or "CATEGORY_CONFLICT" in flags:
            action = "REVIEW"
            ui_state = "REVIEW_REQUIRED"
        else:
            action = "MASK"
            ui_state = "SUGGESTED_MASK"

        # Deterministic category selection: prefer checksum-valid, then mandatory, then alphabetical.
        best = sorted(
            grp,
            key=lambda g: (
                0 if g.checksum_valid else 1,
                0 if g.mandatory else 1,
                0 if not g.review_only else 1,
                g.category,
                g.detector_id,
            ),
        )[0]
        decision = MaskDecision(
            candidate_id=best.candidate_id,
            action=action,
            mandatory=mandatory,
            policy_version=policy_version,
            reason_codes=flags + (["MANDATORY_STICKY"] if mandatory else []),
            supporting_evidence_ids=[g.candidate_id for g in grp],
        )
        merged.append({
            "primary": best,
            "evidence": grp,
            "decision": decision,
            "categories": categories,
            "detectors": detectors,
            "dependencyGroups": dep_groups,
            "conflictFlags": flags,
            "mandatory": mandatory,
            "reviewOnly": review_only and not mandatory,
            "uiState": ui_state,
        })
    return merged
