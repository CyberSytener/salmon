"""Original-offset financial evidence normalization and contextual review layer.

Integrates the supported Norway Cycle 08 financial evidence mechanisms as an
optional, additive review detector for the NDA AI Privacy Gateway, aligned with
``evidence_contract.py`` (Contract Version 1.0) and ``DETECTOR_CONTRACT.md``:

1. **Exact original-offset scanning:** captures numeric tokens directly in the
   unmodified input string (preserving tabs, NBSP ``\\u00a0``, narrow NBSP
   ``\\u202f``, CRLF, and UTF-8 offsets) and canonicalizes only the captured
   numeric value into ``Decimal``.
2. **Contextual & table-header detection:** combines currency prefix/suffix
   normalization with bounded local financial/contractual cues (including
   Norwegian ``Særvilkår`` contractual amounts), previous-line colon headings,
   and pipe/Markdown/tab table-header column association.
3. **Actual replacement verification:** verifies whether each original span was
   actually substituted in the sanitized representation rather than trusting
   whitespace-collapsed alias registration in ``replacements``.
4. **Additive review routing only:** emits privacy-safe ``Evidence`` records
   (``review_only=True``, ``mandatory=False``, ``ui_state="REVIEW_REQUIRED"``)
   with zero PII in logs. Never weakens mandatory masks and never silently
   authorizes automatic disclosure. A ``REVIEW`` hold is not removal of
   sensitive data.
5. **Experimental boundary:** derived-value operand provenance and two-component
   arithmetic subtraction inference remain isolated, non-authorizing diagnostic
   helpers (``EXPERIMENTAL_PROVENANCE_ENABLED = False``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import difflib
import hashlib
import re
import time
from typing import Any, Sequence

import evidence_contract as ec

DETECTOR_ID = "financial:contextual_evidence"
DETECTOR_VERSION = "1.0"
EXPERIMENTAL_PROVENANCE_ENABLED = False

DEFAULT_MAX_CHARS = 65536
DEFAULT_MAX_LINE_CHARS = 4096

_ALIAS_TOKEN_RE = re.compile(r"\[([A-Z]{2,16}_[A-Z0-9_]{1,16})\]")

# Non-monetary token exclusions on raw lines (dates, clock times, opaque tokens, hyphenated codes).
_EXCLUDED_SPAN_RE = re.compile(
    r"(?:"
    r"\[[A-Z]{2,16}_[A-Z0-9_]{1,16}\]"
    r"|\[Source\s*#\d+\]"
    r"|\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b"
    r"|\b(?:0?[1-9]|[12]\d|3[01])[./](?:0?[1-9]|1[0-2])[./](?:19|20)\d{2}\b"
    r"|\b(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?\b"
    r"|\b[A-Za-z\u00c0-\u024f\u0400-\u04ff]{1,10}-\d+(?:-[A-Za-z0-9]+)*\b"
    r")"
)

# Original-offset numeric token regex:
# - Never crosses tabs/newlines when matching inside cells, while allowing spaces,
#   NBSP (\u00a0), narrow NBSP (\u202f), figure/thin spaces (\u2007, \u2009),
#   dots, commas, and apostrophes as thousands separators, plus OCR O/o glyphs.
_NUMBER_NO_TAB_RE = re.compile(
    r"(?<![\w.,])\d[\dOo]{0,11}"
    r"(?:[ \u00a0\u202f\u2007\u2009.,'][\dOo]{3}){0,4}"
    r"(?:[.,]\d{1,2})?(?!\w|[.,]\d)"
)

_CURRENCY_UNIT = r"(?:N[O0]K|kr\.?|SEK|DKK|CHF|USD|EUR|GBP|RUB|руб\.?|€|£|\$|₽)"
_CURRENCY_PREFIX_RE = re.compile(
    r"(?<!\w)" + _CURRENCY_UNIT + r"(?:[ \t\u00a0\u202f]*:)?[\s\u00a0\u202f\u2007\u2009]{0,5}$",
    re.IGNORECASE,
)
# Suffix currency must appear on the same horizontal line (never across \r or \n).
_CURRENCY_SUFFIX_RE = re.compile(
    r"^(?:,[-\u2013\u2014])?[ \t\u00a0\u202f\u2007\u2009]{0,5}" + _CURRENCY_UNIT + r"(?!\w)",
    re.IGNORECASE,
)

# Contractual special-terms cues (e.g. Cycle 08 case 15 "Særvilkår: 9347") separated
# so reason codes distinguish standard financial labels from contractual clause amounts.
_CONTRACT_CLAUSE_LABEL_RE = re.compile(
    r"\b(?:særvilkår|særskilte?\s+vilkår|prisvilkår|betalingsvilkår|kontraktssum|avtalesum)\b"
    r"(?!(?:\s*[:|-])?\s*(?:§+|pkt\.?|punkt\b|nr\.?|no\.?|number\b|kap\.?|kapittel\b|art\.?|artikkel\b|side\b|page\b|vedlegg\b|#))",
    re.IGNORECASE,
)

_FINANCIAL_LABEL_RE = re.compile(
    r"(?:"
    r"\b(?:"
    r"saldo|lønn?|månedslønn|fastlønn|timelønn|årslønn|utbetaling"
    r"|salary|wage|bonus|compensation|remuneration|retainer"
    r"|pris|fee|fees|price|sats|rate|tariff|avgift|gebyr|charge|kostnad|cost|rabatt|discount|leie|husleie|rent"
    r"|payments?|paid|unpaid|balance|overdue|receivable|amount"
    r"|invoices?(?!\s*(?:no\.?|nr\.?|number|#|id\b|count\b))"
    r"|contracts?(?=\s*=)"
    r"|faktura(?!\s*(?:nr\.?|no\.?|nummer|#|id\b))"
    r"|innbetalt|restbeløp|utestående|forfalt|depositum|forskudd|erstatning|kompensasjon"
    r"|honorar|vederlag|godtgjørelse|godtgjering|provisjon"
    r"|beløp|totalsum|delsum|sluttsum|subtotal|total|sum"
    r")"
    r"|\b[A-Za-zÆØÅæøå]{2,18}(?:saldo|lønn|pris|sats|avgift|gebyr|honorar|vederlag|beløp|utbetaling|godtgjørelse|godtgjering|provisjon)"
    r")\b",
    re.IGNORECASE,
)

# Immediate non-monetary locator/count prefix before a currency-free number.
_NON_MONETARY_BEFORE_RE = re.compile(
    r"(?:"
    r"§+"
    r"|(?<!\w)(?:pkt\.?|punkt|nr\.?|no\.?|number|kap\.?|kapittel|art\.?|artikkel"
    r"|side|page|rom|room|kl\.?|år|year|uke|week|linje|line|rad|row|kolonne|col"
    r"|id|kode|code|revisjon|versjon|rev|lønnstrinn|trinn|vedlegg|konto(?:\s*nr\.?)?|org\.?\s*nr\.?|kid)"
    r"|(?:_count|\bcount|\bdays|\bid|\bnum|\bnr)\s*="
    r"|#"
    r")[ \t\u00a0\u202f]*[:.]?[ \t\u00a0\u202f]*$",
    re.IGNORECASE,
)

# Immediate non-monetary unit suffix after a currency-free number (e.g. "30 dager", "15 %", "12 timer").
_NON_MONETARY_AFTER_RE = re.compile(
    r"^[ \t\u00a0\u202f]{0,3}(?:"
    r"%|prosent\b|percent\b"
    r"|dager\b|dagar\b|virkedager\b|days?\b"
    r"|uker\b|weeks?\b"
    r"|måneder\b|månader\b|mnd\.?\b|months?\b"
    r"|år\b|years?\b"
    r"|timer\b|timar\b|hours?\b"
    r"|stk\.?\b|enheter\b|units?\b"
    r"|sider\b|pages?\b"
    r")",
    re.IGNORECASE,
)

_MARKDOWN_DIVIDER_RE = re.compile(r"^[\s|:-]+$")


class FinancialEvidenceBoundsError(ValueError):
    """Raised when input exceeds bounded character or line limits."""


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_decimal(raw: str) -> Decimal:
    """Parse an irregular or OCR-degraded numeric token into an exact Decimal."""
    cleaned = re.sub(r"[\s\u00a0\u202f\u2007\u2009']", "", raw.upper().replace("O", "0"))
    cents = re.search(r"[.,](\d{1,2})$", cleaned)
    if cents:
        cleaned = cleaned[: cents.start()]
    digits = cleaned.replace(",", "").replace(".", "")
    if not digits:
        raise InvalidOperation("empty numeric token")
    return Decimal(digits + ("." + cents.group(1) if cents else ""))


def _has_financial_cue(fragment: str) -> str:
    """Return 'contract_clause', 'financial', or '' for a header/context fragment."""
    if _CONTRACT_CLAUSE_LABEL_RE.search(fragment):
        return "contract_clause"
    if _FINANCIAL_LABEL_RE.search(fragment):
        return "financial"
    return ""


def _local_clause_prefix(line: str, match_start: int, cell_start: int) -> str:
    """Extract bounded same-line left context without crossing clause/key-value delimiters.

    Preserves closed parenthetical modifiers (e.g. ``Bonus (public) | 9764.50`` or
    ``Beløp (inkl. mva, netto): 4500``) while stopping at an enclosing unmatched ``(``
    or top-level ``,`` / ``;`` list separator (e.g. ``overdue=8237.00 (overdue_count=1)``).
    """
    window_start = max(cell_start, match_start - 48)
    raw_window = line[window_start:match_start]
    depth = 0
    for idx in range(len(raw_window) - 1, -1, -1):
        ch = raw_window[idx]
        if ch == ")":
            depth += 1
        elif ch == "(":
            if depth > 0:
                depth -= 1
            else:
                return raw_window[idx + 1 :]
        elif ch in (",", ";") and depth == 0:
            return raw_window[idx + 1 :]
    return raw_window


def _split_cells_with_offsets(line: str, sep: str) -> list[tuple[str, int, int]]:
    cells: list[tuple[str, int, int]] = []
    cursor = 0
    for part in line.split(sep):
        end = cursor + len(part)
        cells.append((part, cursor, end))
        cursor = end + len(sep)
    return cells


@dataclass(frozen=True)
class FinancialSpan:
    document: str
    revision: str
    section_kind: str
    line: int
    start: int
    end: int
    value: Decimal
    reason: str
    uncertain: bool = False

    def to_evidence(
        self,
        *,
        workspace_id: str = "default",
        dependency_group: str = "gateway_text",
        extra_conflict_flags: Sequence[str] = (),
        processing_cost_ms: float = 0.0,
    ) -> ec.Evidence:
        flags = list(extra_conflict_flags)
        if self.uncertain and "UNCERTAIN_NUMERIC_SURFACE" not in flags:
            flags.append("UNCERTAIN_NUMERIC_SURFACE")
        if self.reason == "contract_clause" and "AMBIGUOUS_CONTRACT_CLAUSE_AMOUNT" not in flags:
            flags.append("AMBIGUOUS_CONTRACT_CLAUSE_AMOUNT")
        if self.section_kind == "calculated_summary" and "CALCULATED_SUMMARY_CANDIDATE" not in flags:
            flags.append("CALCULATED_SUMMARY_CANDIDATE")
        cid = ec.make_candidate_id(
            DETECTOR_ID,
            self.line,
            None,
            (self.start, self.end),
            "financial",
        )
        return ec.Evidence(
            candidate_id=cid,
            detector_id=DETECTOR_ID,
            detector_version=DETECTOR_VERSION,
            source_id=f"{DETECTOR_ID}:{self.reason}",
            dependency_group=dependency_group,
            workspace_id=workspace_id,
            document_id=self.document,
            page=self.line,
            region=self.section_kind,
            category="financial",
            text_span=(self.start, self.end),
            bounding_box=None,
            confidence=None,
            confidence_calibrated=None,
            format_valid=not self.uncertain,
            checksum_valid=None,
            context_support=(self.reason != "currency"),
            geometry_support=(self.reason == "column"),
            dictionary_support=False,
            mandatory=False,
            review_only=True,
            conflict_flags=flags,
            provenance={
                "detectorFamily": "financial",
                "reason": self.reason,
                "sectionKind": self.section_kind,
            },
            processing_cost_ms=processing_cost_ms,
            ui_state="REVIEW_REQUIRED",
        )


def detect_financial_spans(
    document_id: str,
    text: str,
    *,
    context: bool = True,
    section_kind: str = "prompt",
    max_chars: int = DEFAULT_MAX_CHARS,
    max_line_chars: int = DEFAULT_MAX_LINE_CHARS,
) -> list[FinancialSpan]:
    """Scan ``text`` at exact original character offsets for financial candidates."""
    if not isinstance(text, str):
        raise TypeError("Expected string text")
    if len(text) > max_chars:
        raise FinancialEvidenceBoundsError("FINANCIAL_EVIDENCE_TEXT_LIMIT_EXCEEDED")
    if not text:
        return []

    rev = text_sha256(text)
    lines = text.split("\n")
    pipe_header: list[str] | None = None
    tab_header: list[str] | None = None
    line_start = 0
    out: list[FinancialSpan] = []

    for line_idx, raw_line in enumerate(lines):
        if len(raw_line) > max_line_chars:
            raise FinancialEvidenceBoundsError("FINANCIAL_EVIDENCE_LINE_LIMIT_EXCEEDED")

        # Skip Gateway policy-masked count summary lines ("[amounts masked by policy]").
        if "[amounts masked by policy]" in raw_line:
            line_start += len(raw_line) + 1
            continue

        line_body = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        excluded = [(m.start(), m.end()) for m in _EXCLUDED_SPAN_RE.finditer(line_body)]

        def _has_unexcluded_number(segment: str, seg_offset: int) -> bool:
            for nm in _NUMBER_NO_TAB_RE.finditer(segment):
                a, b = seg_offset + nm.start(), seg_offset + nm.end()
                if not any(ea < b and a < eb for ea, eb in excluded):
                    return True
            return False

        is_md_divider = "-" in line_body and bool(_MARKDOWN_DIVIDER_RE.fullmatch(line_body))

        # Table-header tracking for pipe ('|') and tab ('\t') tables.
        pipe_cells = _split_cells_with_offsets(line_body, "|")
        if len(pipe_cells) > 1:
            tab_header = None
            if not is_md_divider and not _has_unexcluded_number(line_body, 0):
                parsed_hdr = [_has_financial_cue(c_text) for c_text, _, _ in pipe_cells]
                pipe_header = parsed_hdr if any(parsed_hdr) or pipe_header is None else parsed_hdr
        else:
            pipe_header = None
            tab_cells = _split_cells_with_offsets(line_body, "\t")
            if len(tab_cells) > 1:
                if not _has_unexcluded_number(line_body, 0):
                    parsed_tab = [_has_financial_cue(c_text) for c_text, _, _ in tab_cells]
                    tab_header = parsed_tab if any(parsed_tab) else None
            else:
                tab_header = None

        if is_md_divider:
            line_start += len(raw_line) + 1
            continue

        active_mode = ""
        active_cells: list[tuple[str, int, int]] = [(line_body, 0, len(line_body))]
        active_header: list[str] | None = None
        if len(pipe_cells) > 1 and pipe_header is not None and len(pipe_header) == len(pipe_cells):
            active_mode = "pipe_table"
            active_cells = pipe_cells
            active_header = pipe_header
        elif len(pipe_cells) == 1:
            tab_cells = _split_cells_with_offsets(line_body, "\t")
            if len(tab_cells) > 1 and tab_header is not None and len(tab_header) == len(tab_cells):
                active_mode = "tab_table"
                active_cells = tab_cells
                active_header = tab_header

        for col_idx, (cell_text, cell_start, _cell_end) in enumerate(active_cells):
            for m in _NUMBER_NO_TAB_RE.finditer(cell_text):
                rel_start = cell_start + m.start()
                rel_end = cell_start + m.end()
                if any(ea < rel_end and rel_start < eb for ea, eb in excluded):
                    continue

                abs_start = line_start + rel_start
                abs_end = line_start + rel_end
                left_currency = text[max(0, abs_start - 20) : abs_start]
                right_currency = line_body[rel_end : rel_end + 18]
                prefix_hit = _CURRENCY_PREFIX_RE.search(left_currency)
                suffix_hit = _CURRENCY_SUFFIX_RE.search(right_currency)
                unit_hit = prefix_hit or suffix_hit

                reason = "currency" if unit_hit else ""
                if not reason and context:
                    after_on_line = line_body[rel_end : rel_end + 20]
                    before_immediate = line_body[max(0, rel_start - 24) : rel_start]
                    if _NON_MONETARY_AFTER_RE.search(after_on_line) or _NON_MONETARY_BEFORE_RE.search(before_immediate):
                        continue

                    if active_header is not None:
                        col_cue = active_header[col_idx]
                        if col_cue:
                            reason = "column"
                        else:
                            # Within an active table row, only inspect cues inside the same cell.
                            same_cell_prefix = _local_clause_prefix(line_body, rel_start, cell_start)
                            cue = _has_financial_cue(same_cell_prefix)
                            if cue:
                                reason = "contract_clause" if cue == "contract_clause" else "local"
                    else:
                        local_prefix = _local_clause_prefix(line_body, rel_start, 0)
                        cue = _has_financial_cue(local_prefix)
                        if cue:
                            reason = "contract_clause" if cue == "contract_clause" else "local"
                        elif line_idx > 0 and not line_body[:rel_start].strip():
                            prev_raw = lines[line_idx - 1]
                            prev_line = prev_raw[:-1] if prev_raw.endswith("\r") else prev_raw
                            if prev_line.rstrip().endswith(":"):
                                prev_cue = _has_financial_cue(prev_line[-40:])
                                if prev_cue:
                                    reason = "contract_clause" if prev_cue == "contract_clause" else "previous"

                if not reason:
                    continue

                token = m.group(0)
                uncertain = bool(
                    re.search(r"[oO]", token)
                    or (unit_hit and "0" in unit_hit.group(0))
                    or re.search(r"[.,]\d{3}$", token)
                )
                out.append(
                    FinancialSpan(
                        document=document_id,
                        revision=rev,
                        section_kind=section_kind,
                        line=line_idx,
                        start=abs_start,
                        end=abs_end,
                        value=canonical_decimal(token),
                        reason=reason,
                        uncertain=uncertain,
                    )
                )

        line_start += len(raw_line) + 1

    return out


def recover_applied_mask_spans(
    raw_text: str,
    masked_text: str,
    replacements: dict[str, str] | None,
    *,
    exceptions: Sequence[str] = (),
) -> tuple[tuple[int, int], ...]:
    """Recover exact ``[start, end)`` intervals in ``raw_text`` actually replaced in ``masked_text``.

    Never trusts alias registration in ``replacements`` alone: an alias whose
    whitespace-collapsed key did not substitute into ``masked_text`` produces no
    applied mask span. Correctly handles multiple keys sharing one ``[ALIAS_NNN]``
    token as well as protected custom dictionary exception spans.
    """
    if not raw_text or not masked_text or raw_text == masked_text:
        return ()

    norm = raw_text.replace("\u00ad", "-")
    rep = replacements or {}

    # Track segments as (current_text, orig_start, orig_end, kind)
    # kind in {"raw", "exc", "mask"}
    segments: list[tuple[str, int, int, str]] = [(norm, 0, len(norm), "raw")]

    if exceptions:
        ordered_exc = sorted({e for e in exceptions if e}, key=len, reverse=True)
        for exc in ordered_exc:
            pat = re.compile(re.escape(exc), re.IGNORECASE)
            next_segments: list[tuple[str, int, int, str]] = []
            for seg_text, seg_a, seg_b, seg_kind in segments:
                if seg_kind != "raw" or not seg_text:
                    next_segments.append((seg_text, seg_a, seg_b, seg_kind))
                    continue
                cursor = 0
                for m in pat.finditer(seg_text):
                    if m.start() > cursor:
                        next_segments.append((seg_text[cursor : m.start()], seg_a + cursor, seg_a + m.start(), "raw"))
                    next_segments.append((m.group(0), seg_a + m.start(), seg_a + m.end(), "exc"))
                    cursor = m.end()
                if cursor < len(seg_text):
                    next_segments.append((seg_text[cursor:], seg_a + cursor, seg_b, "raw"))
            segments = next_segments

    ordered_rep = sorted(rep.items(), key=lambda pair: len(pair[0]), reverse=True)
    for raw_val, token in ordered_rep:
        if len(raw_val) < 2:
            continue
        needle = raw_val.replace("\u00ad", "-")
        pat = re.compile(re.escape(needle), re.IGNORECASE)
        next_segments = []
        for seg_text, seg_a, seg_b, seg_kind in segments:
            if seg_kind != "raw" or not seg_text or needle.lower() not in seg_text.lower():
                next_segments.append((seg_text, seg_a, seg_b, seg_kind))
                continue
            cursor = 0
            for m in pat.finditer(seg_text):
                if m.start() > cursor:
                    next_segments.append((seg_text[cursor : m.start()], seg_a + cursor, seg_a + m.start(), "raw"))
                next_segments.append((token, seg_a + m.start(), seg_a + m.end(), "mask"))
                cursor = m.end()
            if cursor < len(seg_text):
                next_segments.append((seg_text[cursor:], seg_a + cursor, seg_b, "raw"))
        segments = next_segments

    reconstructed = "".join(s[0] for s in segments)
    if reconstructed == masked_text:
        return tuple((seg_a, seg_b) for _, seg_a, seg_b, seg_kind in segments if seg_kind == "mask")

    # Conservative fail-closed fallback if a custom caller transformation differed:
    # credit ONLY opcodes where original text was replaced by an explicit [ALIAS_NNN] token.
    matcher = difflib.SequenceMatcher(None, norm, masked_text, autojunk=False)
    fallback_locks: list[tuple[int, int]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "replace" and i2 > i1 and _ALIAS_TOKEN_RE.fullmatch(masked_text[j1:j2].strip()):
            fallback_locks.append((i1, i2))
    return tuple(fallback_locks)


def _has_unapplied_registered_alias(
    raw_text: str,
    span: FinancialSpan,
    replacements: dict[str, str] | None,
) -> bool:
    """Detect whether whitespace-normalized replacements registered an alias covering this token without replacing it."""
    if not replacements:
        return False
    token_norm = " ".join(raw_text[span.start : span.end].replace("\u00ad", "-").split()).casefold()
    if len(token_norm) < 2:
        return False
    window = raw_text[max(0, span.start - 20) : min(len(raw_text), span.end + 20)]
    window_norm = " ".join(window.replace("\u00ad", "-").split()).casefold()
    for raw_key in replacements:
        key_norm = " ".join(raw_key.replace("\u00ad", "-").split()).casefold()
        if token_norm in key_norm and key_norm in window_norm:
            return True
    return False


def analyze_gateway_sections(
    sections: Sequence[tuple[str, str, str, str, str]],
    *,
    workspace_id: str = "default",
    replacements: dict[str, str] | None = None,
    custom_exceptions: Sequence[str] = (),
    max_chars: int = DEFAULT_MAX_CHARS,
    max_line_chars: int = DEFAULT_MAX_LINE_CHARS,
) -> dict[str, Any]:
    """Analyze Gateway outbound sections and produce a privacy-safe additive review report.

    Each item in ``sections`` is ``(section_id, section_kind, raw_text, masked_text, dependency_group)``
    where ``section_kind`` is one of ``"prompt"``, ``"retrieved_excerpt"``, or ``"calculated_summary"``.

    Returns strictly privacy-safe metadata (zero raw amounts, zero Decimals, zero filenames).
    """
    t0 = time.perf_counter()
    bucket_map = {
        "prompt": "prompt",
        "retrieved_excerpt": "retrievedExcerpt",
        "calculated_summary": "calculatedSummary",
    }
    by_section: dict[str, dict[str, int]] = {
        "prompt": {"candidates": 0, "masked": 0, "pending": 0, "lineGroups": 0},
        "retrievedExcerpt": {"candidates": 0, "masked": 0, "pending": 0, "lineGroups": 0},
        "calculatedSummary": {"candidates": 0, "masked": 0, "pending": 0, "lineGroups": 0},
    }
    by_reason: dict[str, int] = {}
    total_candidates = 0
    masked_candidates = 0
    pending_candidates = 0
    partial_mask_candidates = 0
    uncertain_candidates = 0
    unapplied_alias_candidates = 0
    bounds_exceeded = False
    pending_lines: set[tuple[str, int]] = set()
    section_pending_lines: dict[str, set[tuple[str, int]]] = {
        "prompt": set(),
        "retrievedExcerpt": set(),
        "calculatedSummary": set(),
    }
    pending_evidence: list[ec.Evidence] = []

    for section_id, section_kind, raw_text, masked_text, dep_group in sections:
        if not raw_text:
            continue
        bkey = bucket_map.get(section_kind, "prompt")
        locks = recover_applied_mask_spans(
            raw_text,
            masked_text,
            replacements,
            exceptions=custom_exceptions,
        )
        try:
            spans = detect_financial_spans(
                section_id,
                raw_text,
                context=True,
                section_kind=section_kind,
                max_chars=max_chars,
                max_line_chars=max_line_chars,
            )
        except FinancialEvidenceBoundsError:
            bounds_exceeded = True
            continue

        for sp in spans:
            total_candidates += 1
            by_section[bkey]["candidates"] += 1
            by_reason[sp.reason] = by_reason.get(sp.reason, 0) + 1

            fully_masked = any(a <= sp.start and sp.end <= b for a, b in locks)
            if fully_masked:
                masked_candidates += 1
                by_section[bkey]["masked"] += 1
                continue

            partially_masked = any(a < sp.end and sp.start < b for a, b in locks)
            unapplied_alias = _has_unapplied_registered_alias(raw_text, sp, replacements)
            extra_flags: list[str] = []
            if partially_masked:
                partial_mask_candidates += 1
                extra_flags.append("PARTIAL_MASK_OVERLAP")
            if unapplied_alias:
                unapplied_alias_candidates += 1
                extra_flags.append("UNAPPLIED_REGISTERED_ALIAS")
            if sp.uncertain:
                uncertain_candidates += 1

            pending_candidates += 1
            by_section[bkey]["pending"] += 1
            pending_lines.add((section_id, sp.line))
            section_pending_lines[bkey].add((section_id, sp.line))
            pending_evidence.append(
                sp.to_evidence(
                    workspace_id=workspace_id,
                    dependency_group=dep_group,
                    extra_conflict_flags=extra_flags,
                )
            )

    for bkey, line_set in section_pending_lines.items():
        by_section[bkey]["lineGroups"] = len(line_set)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    review_required = bool(pending_candidates > 0 or bounds_exceeded)

    return {
        "enabled": True,
        "contractVersion": ec.CONTRACT_VERSION,
        "detectorId": DETECTOR_ID,
        "detectorVersion": DETECTOR_VERSION,
        "experimentalProvenanceEnabled": EXPERIMENTAL_PROVENANCE_ENABLED,
        "totalCandidates": total_candidates,
        "maskedCandidates": masked_candidates,
        "pendingCandidates": pending_candidates,
        "pendingLineGroups": len(pending_lines),
        "partialMaskCandidates": partial_mask_candidates,
        "uncertainCandidates": uncertain_candidates,
        "unappliedAliasCandidates": unapplied_alias_candidates,
        "bySection": by_section,
        "byReason": dict(sorted(by_reason.items())),
        "boundsExceeded": bounds_exceeded,
        "reviewRequired": review_required,
        "disclosureAuthorized": False,
        "sensitiveDataRemovedByReview": False,
        "processingCostMs": elapsed_ms,
        "evidence": [ev.to_safe_log() for ev in pending_evidence[:64]],
    }


# --- Experimental Diagnostics (Isolated, Non-Authorizing, Disabled in Gateway Policy) ---


@dataclass(frozen=True)
class ExperimentalDerivedLink:
    target: FinancialSpan
    sources: tuple[FinancialSpan | None, ...]
    operation: str
    status: str
    evidence: tuple[str, ...]
    review: bool = True


def experimental_verify_derived_trace(
    target: FinancialSpan,
    sources: Sequence[FinancialSpan | None],
    operation: str,
    evidence_tags: Sequence[str],
) -> ExperimentalDerivedLink:
    """Experimental Cycle 08 calculation-provenance verifier.

    Never authorizes disclosure: ``review`` is unconditionally ``True`` even when
    ``status == "consistent"``. Requires producer-owned structural references
    before any future policy integration.
    """
    if len(sources) != len(evidence_tags) or operation not in ("copy", "sum", "subtract"):
        raise ValueError("Invalid derived calculation trace specification")
    state = "unresolved"
    if (
        sources
        and all(s is not None for s in sources)
        and not target.uncertain
        and not any(s.uncertain for s in sources if s is not None)
        and len(set(sources)) == len(sources)
    ):
        vals = [s.value for s in sources if s is not None]
        if operation == "sum":
            calc = sum(vals, Decimal(0))
        elif operation == "subtract" and len(vals) == 2:
            calc = vals[0] - vals[1]
        elif operation == "copy" and len(vals) == 1:
            calc = vals[0]
        else:
            raise ValueError("Invalid operand arity for derived operation")
        state = "consistent" if target.value == calc else "mismatch"
    return ExperimentalDerivedLink(
        target=target,
        sources=tuple(sources),
        operation=operation,
        status=state,
        evidence=tuple(evidence_tags),
        review=True,
    )


@dataclass(frozen=True)
class ExperimentalArithmeticPremise:
    currency: str
    period: str
    scope: str
    exact: bool
    amount: Decimal
    ids: tuple[str, ...]


def experimental_two_component_inference(
    total: ExperimentalArithmeticPremise,
    known: ExperimentalArithmeticPremise,
) -> Decimal | None:
    """Experimental Cycle 08 two-component subtraction diagnostic.

    Returns the implied private remainder ONLY when currency, period, scope,
    exactness, and unique two-component contributor IDs match uniquely.
    Isolated diagnostic; not connected to automatic release or general prose.
    """
    if (total.currency, total.period, total.scope) != (known.currency, known.period, known.scope):
        return None
    if not all((total.currency, total.period, total.scope, total.exact, known.exact)):
        return None
    if (
        len(total.ids) != 2
        or len(set(total.ids)) != 2
        or len(known.ids) != 1
        or known.ids[0] not in total.ids
    ):
        return None
    if not all(total.ids) or not (Decimal(0) <= known.amount <= total.amount):
        return None
    return total.amount - known.amount
