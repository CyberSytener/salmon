"""Hardened declarative Community Packs (Salmon Pack v1), pure-Python validators,
Ed25519 provenance signing, Presidio recognizer import, and 4-directional label matching.

Security guarantees:
- Strictly declarative JSON schema: zero eval/exec, zero arbitrary code, zero network calls.
- Rejects forbidden policy-escalation keys (allowExport, disableMandatory, overridePolicy, etc.).
- Enforces hard resource bounds (size, rule count, pattern length, ReDoS guard, op/time/match caps).
- Mandatory embedded positive/negative self-tests executed at load time, supplemented by
  Salmon's independent safety harness.
- Ed25519 signatures verify provenance ONLY (never rule correctness).
"""

from __future__ import annotations

import base64
from datetime import date
import json
from pathlib import Path
import re
import time
from typing import Any

MAX_PACK_BYTES = 262_144
MAX_RULES_PER_PACK = 64
MAX_PATTERN_LEN = 256
MAX_LABELS_PER_RULE = 32
MAX_OPS_PER_DOC = 10_000
MAX_EXEC_MS = 150.0
MAX_MATCHES_PER_DOC = 500
MAX_TESTS_PER_PACK = 128

FORBIDDEN_KEYS = frozenset({
    "code", "exec", "eval", "python", "script", "module", "import", "shell", "cmd",
    "allowExport", "disableMandatory", "removeMandatory", "overridePolicy",
    "globalPolicy", "network", "url", "endpoint", "webhook", "workspaces", "sql",
})

ALLOWED_CATEGORIES = frozenset({
    "name", "address", "contact", "identifier", "financial", "secret", "other",
})

ALLOWED_DIRECTIONS = frozenset({"inline", "right", "left", "below", "above"})

ALLOWED_DETECTORS = frozenset({
    "regex", "label_value", "checksum", "context_regex",
})

# Detect nested quantifiers, backreferences, and catastrophic-backtracking shapes.
_REDOS_PATTERNS = (
    re.compile(r"\([^)]*[+*][^)]*\)\s*[+*{]"),
    re.compile(r"\([^)]*\|[^)]*\)\s*[+*{]"),
    re.compile(r"\\[1-9]"),
    re.compile(r"\(\?="),
    re.compile(r"\(\?!"),
    re.compile(r"\(\?<="),
    re.compile(r"\(\?<!"),
    re.compile(r"\{\s*\d+\s*,\s*(?:\d{3,}|)\s*\}"),
)

_PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,63}$")
_PACK_VER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9._-]+)?$")

_BENIGN_SENTINELS = (
    "This document contains no personal secrets or account identifiers.",
    "Quarterly summary: revenue rose 4 percent compared to prior year.",
    "Møtet er planlagt til tirsdag kl. 10:00 i hovedbygningen.",
    "Краткий отчёт о выполненных работах за текущий квартал.",
)


class PackValidationError(ValueError):
    """Raised when a declarative pack fails schema, security, or self-test validation."""


# --- Pure-Python checksum validators (zero mandatory external deps) ---

def _digits(value: str) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())


def valid_luhn(value: str) -> bool:
    d = _digits(value)
    if not 13 <= len(d) <= 19 or len(set(d)) == 1:
        return False
    p2, p4 = int(d[:2]), int(d[:4])
    if not (d[0] in ("4", "6") or p2 in (34, 37) or 51 <= p2 <= 55 or 2200 <= p4 <= 2204 or 2221 <= p4 <= 2720):
        return False
    total = 0
    for idx, ch in enumerate(reversed(d)):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def valid_iban(value: str) -> bool:
    clean = re.sub(r"[\s-]+", "", (value or "").upper())
    if not 15 <= len(clean) <= 34 or not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", clean):
        return False
    rearranged = clean[4:] + clean[:4]
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    return int(numeric) % 97 == 1


def valid_no_orgnr(value: str) -> bool:
    d = _digits(value)
    if len(d) != 9 or int(d) == 0:
        return False
    weights = (3, 2, 7, 6, 5, 4, 3, 2)
    rem = sum(int(d[i]) * weights[i] for i in range(8)) % 11
    check = 0 if rem == 0 else 11 - rem
    return check < 10 and check == int(d[8])


def valid_no_fnr(value: str) -> bool:
    """Validate Norwegian Fødselsnummer and D-nummer (day +40)."""
    d = _digits(value)
    if len(d) != 11:
        return False
    day = int(d[0:2])
    month = int(d[2:4])
    year = int(d[4:6])
    # Support D-nummer (+40 day offset) and standard FNR.
    if 41 <= day <= 71:
        day -= 40
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return False
    # Check calendar validity across plausible century range.
    valid_date = False
    for century in (1800, 1900, 2000):
        try:
            date(century + year, month, day)
            valid_date = True
            break
        except ValueError:
            continue
    if not valid_date:
        return False
    w1 = (3, 7, 6, 1, 8, 9, 4, 5, 2)
    w2 = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    k1 = 11 - (sum(int(d[i]) * w1[i] for i in range(9)) % 11)
    if k1 == 11:
        k1 = 0
    if k1 == 10 or k1 != int(d[9]):
        return False
    k2 = 11 - (sum(int(d[i]) * w2[i] for i in range(10)) % 11)
    if k2 == 11:
        k2 = 0
    return k2 < 10 and k2 == int(d[10])


def valid_no_konto(value: str) -> bool:
    """Validate Norwegian 11-digit Kontonummer (Mod11)."""
    d = _digits(value)
    if len(d) != 11 or len(set(d)) == 1:
        return False
    weights = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    rem = sum(int(d[i]) * weights[i] for i in range(10)) % 11
    check = 0 if rem == 0 else 11 - rem
    return check < 10 and check == int(d[10])


def valid_no_kid(value: str) -> bool:
    """Validate Norwegian KID (2..25 digits, Mod10 Luhn or Mod11)."""
    clean = (value or "").strip()
    if not clean:
        return False
    if clean.endswith("-"):
        body = _digits(clean[:-1])
        if not 1 <= len(body) <= 24 or len(body) != len(clean) - 1:
            return False
        rem = sum(int(ch) * (2 + (i % 6)) for i, ch in enumerate(reversed(body))) % 11
        return (11 - rem) == 10
    d = _digits(clean)
    if not 2 <= len(d) <= 25 or len(d) != len(re.sub(r"[\s-]+", "", clean)):
        return False
    # Mod10 check
    total = 0
    for idx, ch in enumerate(reversed(d)):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    if total % 10 == 0:
        return True
    # Mod11 check
    body, check_digit = d[:-1], int(d[-1])
    rem = sum(int(ch) * (2 + (i % 6)) for i, ch in enumerate(reversed(body))) % 11
    expected = 0 if rem == 0 else 11 - rem
    return expected < 10 and expected == check_digit


def valid_ru_snils(value: str) -> bool:
    d = _digits(value)
    if len(d) != 11 or len(set(d[:9])) == 1 or int(d[:9]) <= 1001998:
        return False
    total = sum(int(d[i]) * (9 - i) for i in range(9))
    check = 0 if total in (100, 101) else (total % 101)
    if check == 100:
        check = 0
    return check == int(d[9:11])


def valid_ru_inn(value: str) -> bool:
    d = _digits(value)
    if len(d) == 10:
        w = (2, 4, 10, 3, 5, 9, 4, 6, 8)
        return (sum(int(d[i]) * w[i] for i in range(9)) % 11) % 10 == int(d[9])
    if len(d) == 12:
        w1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
        w2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
        n11 = (sum(int(d[i]) * w1[i] for i in range(10)) % 11) % 10
        n12 = (sum(int(d[i]) * w2[i] for i in range(11)) % 11) % 10
        return n11 == int(d[10]) and n12 == int(d[11])
    return False


_EU_VAT_FORMATS = {
    "NO": re.compile(r"^NO([0-9]{9})(?:MVA)?$"),
    "DE": re.compile(r"^DE[0-9]{9}$"),
    "FR": re.compile(r"^FR[A-HJ-NP-Z0-9]{2}[0-9]{9}$"),
    "NL": re.compile(r"^NL[0-9]{9}B[0-9]{2}$"),
    "SE": re.compile(r"^SE[0-9]{12}$"),
    "DK": re.compile(r"^DK[0-9]{8}$"),
    "FI": re.compile(r"^FI[0-9]{8}$"),
    "GB": re.compile(r"^GB(?:[0-9]{9}|[0-9]{12}|GD[0-4][0-9]{2}|HA[5-9][0-9]{2})$"),
    "AT": re.compile(r"^ATU[0-9]{8}$"),
    "BE": re.compile(r"^BE[01][0-9]{9}$"),
    "ES": re.compile(r"^ES[A-Z0-9][0-9]{7}[A-Z0-9]$"),
    "IT": re.compile(r"^IT[0-9]{11}$"),
    "PL": re.compile(r"^PL[0-9]{10}$"),
}


def valid_eu_vat(value: str) -> bool:
    clean = re.sub(r"[\s.-]+", "", (value or "").upper())
    if len(clean) < 8:
        return False
    cc = clean[:2]
    pat = _EU_VAT_FORMATS.get(cc)
    if not pat:
        return False
    m = pat.fullmatch(clean)
    if not m:
        return False
    if cc == "NO":
        return valid_no_orgnr(m.group(1))
    # Optional python-stdnum bridge when installed in environment (never mandatory).
    try:
        import stdnum.eu.vat as _std_vat  # type: ignore
        return bool(_std_vat.is_valid(clean))
    except Exception:
        return True


VALIDATORS = {
    "no_fnr": valid_no_fnr,
    "no_orgnr": valid_no_orgnr,
    "no_kid": valid_no_kid,
    "no_konto": valid_no_konto,
    "iban": valid_iban,
    "luhn": valid_luhn,
    "ru_snils": valid_ru_snils,
    "ru_inn": valid_ru_inn,
    "eu_vat": valid_eu_vat,
}


# --- Ed25519 provenance signing (signature attests origin ONLY, never rule correctness) ---

def canonical_pack_bytes(pack: dict[str, Any]) -> bytes:
    """Deterministic canonical JSON payload excluding the optional 'signature' field."""
    unsigned = {k: v for k, v in pack.items() if k != "signature"}
    return json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_pack(pack: dict[str, Any], private_key_raw_32b: bytes, *, key_id: str = "local") -> dict[str, Any]:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    priv = Ed25519PrivateKey.from_private_bytes(private_key_raw_32b)
    sig = priv.sign(canonical_pack_bytes(pack))
    signed = dict(pack)
    signed["signature"] = {
        "alg": "Ed25519",
        "keyId": str(key_id)[:64],
        "sigB64": base64.b64encode(sig).decode("ascii"),
        "signatureProvenanceOnly": True,
    }
    return signed


def verify_pack_signature(pack: dict[str, Any], trusted_public_keys_b64: dict[str, str]) -> dict[str, Any]:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    sig_info = pack.get("signature")
    if not isinstance(sig_info, dict):
        return {"signed": False, "valid": False, "origin": "COMMUNITY", "signatureProvenanceOnly": True}
    if sig_info.get("alg") != "Ed25519":
        return {"signed": True, "valid": False, "reason": "unsupported_alg", "signatureProvenanceOnly": True}
    key_id = str(sig_info.get("keyId") or "")
    pub_b64 = trusted_public_keys_b64.get(key_id)
    if not pub_b64:
        return {"signed": True, "valid": False, "reason": "untrusted_key", "keyId": key_id, "signatureProvenanceOnly": True}
    try:
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64))
        sig_bytes = base64.b64decode(sig_info.get("sigB64") or "")
        pub.verify(sig_bytes, canonical_pack_bytes(pack))
        return {
            "signed": True,
            "valid": True,
            "keyId": key_id,
            "origin": "SALMON_VERIFIED",
            "signatureProvenanceOnly": True,
        }
    except (InvalidSignature, ValueError, TypeError):
        return {"signed": True, "valid": False, "reason": "invalid_signature", "keyId": key_id, "signatureProvenanceOnly": True}


# --- Schema, sandbox & ReDoS validation ---

def _check_forbidden_keys(obj: Any, path: str = "$") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_KEYS:
                raise PackValidationError(f"FORBIDDEN_KEY:{k}")
            _check_forbidden_keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _check_forbidden_keys(item, f"{path}[{i}]")


def _compile_safe_pattern(pattern: str, rule_id: str) -> re.Pattern[str]:
    if not isinstance(pattern, str) or not 1 <= len(pattern) <= MAX_PATTERN_LEN:
        raise PackValidationError(f"INVALID_PATTERN_LEN:{rule_id}")
    for rx in _REDOS_PATTERNS:
        if rx.search(pattern):
            raise PackValidationError(f"UNSAFE_REGEX_REDOS:{rule_id}")
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise PackValidationError(f"INVALID_REGEX:{rule_id}:{type(exc).__name__}")


def validate_pack(raw: dict[str, Any] | bytes | str, *, run_tests: bool = True) -> dict[str, Any]:
    """Validate and compile a Salmon Pack v1 dictionary/JSON with strict sandbox caps."""
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_PACK_BYTES:
            raise PackValidationError("PACK_TOO_LARGE")
        try:
            pack = json.loads(raw.decode("utf-8"))
        except Exception:
            raise PackValidationError("INVALID_JSON")
    elif isinstance(raw, str):
        encoded = raw.encode("utf-8")
        if len(encoded) > MAX_PACK_BYTES:
            raise PackValidationError("PACK_TOO_LARGE")
        try:
            pack = json.loads(raw)
        except Exception:
            raise PackValidationError("INVALID_JSON")
    elif isinstance(raw, dict):
        encoded = json.dumps(raw, ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_PACK_BYTES:
            raise PackValidationError("PACK_TOO_LARGE")
        pack = raw
    else:
        raise PackValidationError("INVALID_PACK_TYPE")

    _check_forbidden_keys(pack)
    if pack.get("schemaVersion") != "1.0":
        raise PackValidationError("UNSUPPORTED_SCHEMA_VERSION")
    pack_id = str(pack.get("id") or "")
    if not _PACK_ID_RE.fullmatch(pack_id):
        raise PackValidationError("INVALID_PACK_ID")
    version = str(pack.get("version") or "")
    if not _PACK_VER_RE.fullmatch(version):
        raise PackValidationError("INVALID_PACK_VERSION")
    origin = str(pack.get("origin") or "COMMUNITY")
    if origin not in ("COMMUNITY", "VERIFIED", "SALMON_VERIFIED"):
        raise PackValidationError("INVALID_ORIGIN")
    if not isinstance(pack.get("license"), str) or not pack["license"].strip():
        raise PackValidationError("MISSING_LICENSE")

    for list_field in ("countries", "languages", "industries"):
        val = pack.get(list_field)
        if not isinstance(val, list) or not all(isinstance(x, str) and 1 <= len(x) <= 32 for x in val):
            raise PackValidationError(f"INVALID_FIELD:{list_field}")

    rules = pack.get("rules")
    if not isinstance(rules, list) or not 1 <= len(rules) <= MAX_RULES_PER_PACK:
        raise PackValidationError("INVALID_RULES_COUNT")

    compiled_rules: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for rule in rules:
        if not isinstance(rule, dict):
            raise PackValidationError("INVALID_RULE_OBJECT")
        rid = str(rule.get("id") or "")
        if not rid or rid in seen_ids or len(rid) > 64:
            raise PackValidationError(f"INVALID_RULE_ID:{rid}")
        seen_ids.add(rid)
        cat = str(rule.get("category") or "")
        if cat not in ALLOWED_CATEGORIES:
            raise PackValidationError(f"INVALID_CATEGORY:{rid}")
        labels = rule.get("labels") or []
        if not isinstance(labels, list) or len(labels) > MAX_LABELS_PER_RULE:
            raise PackValidationError(f"INVALID_LABELS:{rid}")
        clean_labels = [str(lb).strip() for lb in labels if isinstance(lb, str) and 1 <= len(lb.strip()) <= 64]
        validator_name = rule.get("validator")
        if validator_name is not None and validator_name not in VALIDATORS:
            raise PackValidationError(f"UNKNOWN_VALIDATOR:{rid}:{validator_name}")
        allowed_det = rule.get("allowedDetectors") or ["regex"]
        if not isinstance(allowed_det, list) or not set(allowed_det) <= ALLOWED_DETECTORS:
            raise PackValidationError(f"INVALID_DETECTORS:{rid}")
        dirs = rule.get("spatialDirections") or ["inline"]
        if not isinstance(dirs, list) or not set(dirs) <= ALLOWED_DIRECTIONS:
            raise PackValidationError(f"INVALID_DIRECTIONS:{rid}")
        pat = _compile_safe_pattern(rule.get("pattern") or "", rid)
        ctx_terms = [str(t).strip().casefold() for t in (rule.get("contextTerms") or []) if isinstance(t, str) and t.strip()]
        compiled_rules.append({
            "id": rid,
            "category": cat,
            "labels": clean_labels,
            "pattern": pat,
            "rawPattern": rule["pattern"],
            "validator": validator_name,
            "validatorFn": VALIDATORS.get(validator_name) if validator_name else None,
            "spatialDirections": tuple(dirs),
            "contextTerms": tuple(ctx_terms[:32]),
            "reviewOnly": bool(rule.get("reviewOnly", False)),
            "suggestRecovery": bool(rule.get("suggestRecovery", False)),
            "description": str(rule.get("description") or "")[:160],
        })

    tests = pack.get("tests")
    if not isinstance(tests, dict):
        raise PackValidationError("MISSING_EMBEDDED_TESTS")
    positives = tests.get("positive")
    negatives = tests.get("negative")
    if not isinstance(positives, list) or not positives or not isinstance(negatives, list) or not negatives:
        raise PackValidationError("EMPTY_EMBEDDED_TESTS")
    if len(positives) + len(negatives) > MAX_TESTS_PER_PACK:
        raise PackValidationError("TOO_MANY_TESTS")

    compiled = {
        "id": pack_id,
        "version": version,
        "name": str(pack.get("name") or pack_id)[:120],
        "origin": origin,
        "license": pack["license"].strip(),
        "countries": list(pack["countries"]),
        "languages": list(pack["languages"]),
        "industries": list(pack["industries"]),
        "applicability": pack.get("applicability") if isinstance(pack.get("applicability"), dict) else {},
        "rules": compiled_rules,
        "tests": tests,
        "signed": isinstance(pack.get("signature"), dict),
        "signatureProvenanceOnly": True,
    }

    if run_tests:
        _run_embedded_tests(compiled)
        run_independent_pack_checks(compiled)
    return compiled


def _run_embedded_tests(compiled: dict[str, Any]) -> None:
    for case in compiled["tests"]["positive"]:
        text = str(case.get("text") if isinstance(case, dict) else case)
        expected_rule = case.get("ruleId") if isinstance(case, dict) else None
        hits = scan_text_with_pack(text, compiled)
        if not hits:
            raise PackValidationError(f"EMBEDDED_POS_TEST_FAILED:{compiled['id']}")
        if expected_rule and not any(h["ruleId"] == expected_rule for h in hits):
            raise PackValidationError(f"EMBEDDED_POS_RULE_MISMATCH:{compiled['id']}:{expected_rule}")
    for case in compiled["tests"]["negative"]:
        text = str(case.get("text") if isinstance(case, dict) else case)
        hits = scan_text_with_pack(text, compiled)
        if hits:
            raise PackValidationError(f"EMBEDDED_NEG_TEST_FAILED:{compiled['id']}")


def run_independent_pack_checks(compiled: dict[str, Any]) -> dict[str, Any]:
    """Independent Salmon safety harness complementing pack-provided tests."""
    t0 = time.perf_counter()
    for sentinel in _BENIGN_SENTINELS:
        hits = scan_text_with_pack(sentinel, compiled)
        if hits:
            raise PackValidationError(f"INDEPENDENT_SENTINEL_FP:{compiled['id']}")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if elapsed_ms > MAX_EXEC_MS:
        raise PackValidationError(f"INDEPENDENT_LATENCY_EXCEEDED:{compiled['id']}")
    return {"ok": True, "sentinelsChecked": len(_BENIGN_SENTINELS), "elapsedMs": round(elapsed_ms, 2)}


def pack_applies(compiled: dict[str, Any], text: str, *, force: bool = False) -> bool:
    """Selective deterministic applicability filter (e.g., Norwegian Bokmål + Nynorsk markers)."""
    if force:
        return True
    app = compiled.get("applicability") or {}
    markers = app.get("anyMarkers") or []
    if not markers:
        return True
    low = (text or "").casefold()
    return any(str(m).casefold() in low for m in markers)


def scan_text_with_pack(
    text: str,
    compiled: dict[str, Any],
    *,
    max_ops: int = MAX_OPS_PER_DOC,
    max_ms: float = MAX_EXEC_MS,
    max_matches: int = MAX_MATCHES_PER_DOC,
) -> list[dict[str, Any]]:
    """Evaluate a compiled pack on plain text under strict op/time/match budgets."""
    if not text:
        return []
    t0 = time.perf_counter()
    low = text.casefold()
    ops = 0
    out: list[dict[str, Any]] = []
    for rule in compiled["rules"]:
        if (time.perf_counter() - t0) * 1000.0 > max_ms or ops >= max_ops or len(out) >= max_matches:
            break
        ctx_terms = rule["contextTerms"]
        ctx_ok = (not ctx_terms) or any(t in low for t in ctx_terms)
        if not ctx_ok:
            ops += 1
            continue
        for m in rule["pattern"].finditer(text):
            ops += 1
            if ops > max_ops or len(out) >= max_matches or (time.perf_counter() - t0) * 1000.0 > max_ms:
                break
            grp = 1 if m.lastindex else 0
            val = m.group(grp)
            if not val:
                continue
            vfn = rule["validatorFn"]
            if vfn is not None and not vfn(val):
                continue
            out.append({
                "packId": compiled["id"],
                "packVersion": compiled["version"],
                "ruleId": rule["id"],
                "kind": rule["category"],
                "span": (m.start(grp), m.end(grp)),
                "text": val,
                "source": f"pack:{compiled['id']}",
                "checksumValid": vfn is not None,
                "contextSupport": bool(ctx_terms),
                "reviewOnly": bool(rule["reviewOnly"]),
                "suggestRecovery": bool(rule["suggestRecovery"]),
            })
    return out


def scan_lines_with_packs(
    lines: dict[Any, tuple[str, list[Any]]],
    packs: list[dict[str, Any]],
    *,
    categories: set[str] | frozenset[str] | None = None,
    force_apply: bool = False,
) -> list[dict[str, Any]]:
    """Run declarative packs on page lines, including 4-directional label-value matching.

    When multiple competing candidate values surround a label, marks ``reviewOnly=True``
    and attaches ``conflictFlags=["COMPETING_CANDIDATES"]``.
    """
    if not lines or not packs:
        return []
    full_text = "\n".join(text for text, _ in lines.values())
    results: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    # Precompute line bboxes for spatial matching.
    line_meta = []
    for key, (text, spans) in lines.items():
        if not spans:
            continue
        x0 = min(b[0] for _, _, b in spans)
        y0 = min(b[1] for _, _, b in spans)
        x1 = max(b[2] for _, _, b in spans)
        y1 = max(b[3] for _, _, b in spans)
        line_meta.append((key, text, spans, (x0, y0, x1, y1)))

    for compiled in packs:
        if (time.perf_counter() - t0) * 1000.0 > MAX_EXEC_MS:
            break
        if not pack_applies(compiled, full_text, force=force_apply):
            continue
        # 1. Inline / regex matches
        for key, (text, spans) in lines.items():
            for hit in scan_text_with_pack(text, compiled):
                if categories is not None and hit["kind"] not in categories:
                    continue
                a, b = hit["span"]
                boxes = [box for sa, sb, box in spans if sa < b and sb > a]
                if not boxes:
                    continue
                box = [
                    min(bx[0] for bx in boxes),
                    min(bx[1] for bx in boxes),
                    max(bx[2] for bx in boxes),
                    max(bx[3] for bx in boxes),
                ]
                results.append({**hit, "box": box, "geometrySupport": False, "conflictFlags": []})

        # 2. 4-directional label-value matching for rules declaring labels & non-inline directions.
        for rule in compiled["rules"]:
            if categories is not None and rule["category"] not in categories:
                continue
            labels = [lb.casefold() for lb in rule["labels"]]
            dirs = set(rule["spatialDirections"]) - {"inline"}
            if not labels or not dirs:
                continue
            for _, ltext, _, lbox in line_meta:
                clean_label = " ".join(ltext.casefold().rstrip(":= ").split())
                if clean_label not in labels:
                    continue
                lx0, ly0, lx1, ly1 = lbox
                lh = max(0.01, ly1 - ly0)
                candidates: list[tuple[str, list[float], str]] = []
                for _, vtext, vspans, vbox in line_meta:
                    if vtext is ltext:
                        continue
                    vx0, vy0, vx1, vy1 = vbox
                    direction = None
                    if "right" in dirs and abs((vy0 + vy1) / 2 - (ly0 + ly1) / 2) <= lh and 0 <= vx0 - lx1 <= 0.18:
                        direction = "right"
                    elif "left" in dirs and abs((vy0 + vy1) / 2 - (ly0 + ly1) / 2) <= lh and 0 <= lx0 - vx1 <= 0.18:
                        direction = "left"
                    elif "below" in dirs and abs(vx0 - lx0) <= 0.08 and 0 <= vy0 - ly1 <= min(0.06, 2.5 * lh):
                        direction = "below"
                    elif "above" in dirs and abs(vx0 - lx0) <= 0.08 and 0 <= ly0 - vy1 <= min(0.06, 2.5 * lh):
                        direction = "above"
                    if direction is None:
                        continue
                    m = rule["pattern"].search(vtext.strip())
                    if not m:
                        continue
                    grp = 1 if m.lastindex else 0
                    val = m.group(grp)
                    vfn = rule["validatorFn"]
                    if vfn is not None and not vfn(val):
                        continue
                    candidates.append((val, list(vbox), direction))
                competing = len(candidates) > 1
                for val, cbox, direction in candidates:
                    results.append({
                        "packId": compiled["id"],
                        "packVersion": compiled["version"],
                        "ruleId": rule["id"],
                        "kind": rule["category"],
                        "text": val,
                        "box": cbox,
                        "source": f"pack:{compiled['id']} ({direction})",
                        "checksumValid": rule["validatorFn"] is not None,
                        "contextSupport": True,
                        "geometrySupport": True,
                        "reviewOnly": bool(rule["reviewOnly"] or competing),
                        "conflictFlags": ["COMPETING_CANDIDATES"] if competing else [],
                        "suggestRecovery": bool(rule["suggestRecovery"]),
                    })
    return results


def load_pack(path: Path, *, trusted_public_keys_b64: dict[str, str] | None = None) -> dict[str, Any]:
    raw_bytes = path.read_bytes()
    if len(raw_bytes) > MAX_PACK_BYTES:
        raise PackValidationError("PACK_TOO_LARGE")
    data = json.loads(raw_bytes.decode("utf-8"))
    compiled = validate_pack(data, run_tests=True)
    if trusted_public_keys_b64 is not None:
        compiled["signatureStatus"] = verify_pack_signature(data, trusted_public_keys_b64)
    return compiled


def load_builtin_packs(packs_dir: Path | None = None) -> list[dict[str, Any]]:
    if packs_dir is not None:
        base = packs_dir
    else:
        portable_dir = Path(__file__).resolve().parent / "packs"
        repo_dir = Path(__file__).resolve().parents[2] / "packs"
        base = portable_dir if portable_dir.is_dir() else repo_dir
    if not base.is_dir():
        return []
    loaded: list[dict[str, Any]] = []
    for p in sorted(base.glob("*.salmonpack.json")):
        loaded.append(load_pack(p))
    return loaded


# --- Microsoft Presidio declarative recognizer importer ---

def import_presidio_recognizer(payload: dict[str, Any] | str, *, pack_id: str | None = None,
                               category: str = "identifier") -> dict[str, Any]:
    """Convert a declarative Presidio pattern recognizer JSON (or minimal YAML subset) to Salmon Pack v1."""
    if isinstance(payload, str):
        stripped = payload.strip()
        if stripped.startswith("{"):
            data = json.loads(stripped)
        else:
            # Safe minimal YAML parser for Presidio pattern recognizers (no yaml.load!).
            data = _parse_simple_presidio_yaml(stripped)
    elif isinstance(payload, dict):
        data = payload
    else:
        raise PackValidationError("INVALID_PRESIDIO_INPUT")

    _check_forbidden_keys(data)
    entity = str(data.get("supported_entity") or data.get("entity") or "CUSTOM")
    name = str(data.get("name") or entity)
    patterns = data.get("patterns")
    if not isinstance(patterns, list) or not patterns:
        raise PackValidationError("PRESIDIO_MISSING_PATTERNS")
    if category not in ALLOWED_CATEGORIES:
        category = "identifier"

    lang = str(data.get("supported_language") or "en")
    ctx = [str(w) for w in (data.get("context") or []) if isinstance(w, str)]
    rules = []
    for idx, pat in enumerate(patterns):
        if not isinstance(pat, dict) or not pat.get("regex"):
            raise PackValidationError("PRESIDIO_INVALID_PATTERN")
        rules.append({
            "id": f"presidio_{idx + 1}",
            "category": category,
            "labels": [],
            "pattern": str(pat["regex"]),
            "spatialDirections": ["inline"],
            "contextTerms": ctx[:16],
            "allowedDetectors": ["regex"],
            "reviewOnly": float(pat.get("score", 0.5)) < 0.7,
            "description": str(pat.get("name") or name)[:120],
        })
    pid = pack_id or re.sub(r"[^a-z0-9_.-]+", "-", name.lower()).strip("-")[:48] or "presidio-import"
    if len(pid) < 2:
        pid = "presidio-import"
    pack = {
        "schemaVersion": "1.0",
        "id": pid,
        "version": "1.0.0",
        "name": f"Presidio Import: {name}",
        "origin": "COMMUNITY",
        "license": "PENDING_DEPENDENCY_AUDIT",
        "countries": ["INTL"],
        "languages": [lang],
        "industries": ["general"],
        "applicability": {},
        "rules": rules,
        "tests": {
            "positive": data.get("tests", {}).get("positive") if isinstance(data.get("tests"), dict) else [],
            "negative": data.get("tests", {}).get("negative") if isinstance(data.get("tests"), dict) else [
                {"text": "Routine non-sensitive status message."}
            ],
        },
    }
    return pack


def _parse_simple_presidio_yaml(text: str) -> dict[str, Any]:
    """Tiny safe line parser for simple Presidio recognizer YAML snippets."""
    out: dict[str, Any] = {"patterns": [], "context": []}
    cur_pat: dict[str, Any] | None = None
    section = ""
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        s = line.strip()
        if s == "patterns:":
            section = "patterns"
            continue
        if s == "context:":
            section = "context"
            continue
        if section == "patterns" and s.startswith("- "):
            cur_pat = {}
            out["patterns"].append(cur_pat)
            rest = s[2:].strip()
            if ":" in rest:
                k, v = rest.split(":", 1)
                cur_pat[k.strip()] = v.strip().strip('"').strip("'")
        elif section == "patterns" and cur_pat is not None and ":" in s and raw_line.startswith(" "):
            k, v = s.split(":", 1)
            val = v.strip().strip('"').strip("'")
            cur_pat[k.strip()] = float(val) if k.strip() == "score" else val
        elif section == "context" and s.startswith("- "):
            out["context"].append(s[2:].strip().strip('"').strip("'"))
        elif ":" in s and not raw_line.startswith(" "):
            section = ""
            k, v = s.split(":", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out
