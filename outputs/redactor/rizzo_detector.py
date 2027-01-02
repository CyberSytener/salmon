"""Optional, review-only Rizzo-PII candidate detector for internal PDF alpha evaluation.

Safety and licensing invariants:
- Disabled by default (``ENABLED_BY_DEFAULT = False``). Zero model loading, zero
  worker subprocesses, and zero third-party imports occur when disabled.
- Zero automatic downloads and zero new mandatory dependencies. Weights must be
  supplied locally (``REDACTOR_RIZZO_DIR`` or ``work/optional-models/rizzo-pii-0.3B``)
  and pass exact file-size and SHA-256 verification against the pinned Cycle 02/04/05
  artifact inventory before loading.
- Executes inference inside an isolated optional Python worker subprocess
  (``REDACTOR_RIZZO_PYTHON`` or ``sys.executable``) with all network sockets disabled
  inside the worker (zero external egress).
- Runs strictly AFTER frozen baseline rules, spatial/dictionary modules, and
  Community Packs have been collected. Never removes, shrinks, mutates, or
  downgrades any baseline or Community Pack finding; ``mandatory=True`` masks
  retain unconditional precedence.
- Every Rizzo candidate enters ``REVIEW`` (``reviewOnly=True``, ``mandatory=False``,
  ``uiState="REVIEW_REQUIRED"``) and can never authorize automatic disclosure.
- Reuses validated Norway Cycle 05 boundary, geometry, and Unicode whitespace-span
  validation, distinguishing valid empty predictions ``[]`` from unavailable or
  malformed model output.
- Licensing status remains ``DEFERRED_INTERNAL_ALPHA_ONLY``: upstream model card
  carries MIT declarations while upstream application binaries are AGPL-3.0, and
  redistribution rights remain unresolved for derived ONNX exports, the
  Gemma-derived tokenizer chain, DeepMount/Ai4Privacy/Llama training provenance.
  Not packaged in ``package_windows.py`` or approved for external redistribution.
"""

from __future__ import annotations

import argparse
import atexit
from dataclasses import dataclass, field, replace
from hashlib import file_digest, sha256
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import RLock
import time
from typing import Any, Callable

import evidence_contract as ec
import perf_metrics

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

ENABLED_BY_DEFAULT = False
DETECTOR_ID = "model:rizzo-pii"
DETECTOR_VERSION = "1.5.0"
MODEL_REPO_ID = "rizzoaiacademy/rizzo-pii-0.3B"
MODEL_REVISION = "8cc0815c52357cb9ff58cb08f139115a9d2e43c5"
ADAPTER_REFERENCE = "2f3fc39d7cf24b7c704265813e8d733626363fc9"
LICENSE_STATUS = "DEFERRED_INTERNAL_ALPHA_ONLY"
WORKER_PROTOCOL_PREFIX = "RIZZO_JSON:"

# Exact SHA-256 and byte sizes from Norway Cycle 02/04/05 (versions.json).
PINNED_FILES: dict[str, tuple[str, int]] = {
    "config.json": (
        "6b9d5bdd4a194d40fb40c53fdc302e225514cd7940d97f657c4082454ee7e91b",
        3137,
    ),
    "special_tokens_map.json": (
        "6e3204c5a4004719c185007a745d1940471a6fb02521cfa0a00306dbb6bc5903",
        1051,
    ),
    "tokenizer.json": (
        "a0ab5772a8c5450f45a66c95985d6df2205bf09449ba7ff7bb46de034eaa118a",
        34363286,
    ),
    "tokenizer_config.json": (
        "3b66ca84514d9aacf4b90c65a61e561127c6c21d81bbf4e8ba9d46a4c15ac82d",
        46469,
    ),
    "onnx/model.onnx": (
        "9d0fcfa86ec0751ecb737bb51d882be723c9998d4872137570bb4b5c5a02effe",
        568606,
    ),
    "onnx/model.onnx_data": (
        "dc7dbe401863292ebf1e7e396fd438424891b83fc6f2b877247b2550a7418b24",
        1230259200,
    ),
}
PINNED_TOTAL_BYTES = sum(size for _, size in PINNED_FILES.values())

# Validated Cycle 04/05 Rizzo 21-label mapping onto Salmon categories.
RIZZO_CATEGORIES: dict[str, str] = {
    tag: category
    for category, raw_tags in {
        "name": "FULLNAME",
        "contact": "EMAIL TELEPHONENUM",
        "address": "STREET CITY ZIPCODE BUILDINGNUM PROVINCE",
        "financial": "AMOUNT IBAN CREDITCARDNUMBER",
        "identifier": "CF DOCID ID_DOC CATASTO TARGA PIVA",
        "other": "AGE GENDER DATE TIME ORG",
    }.items()
    for tag in raw_tags.split()
}


class RizzoError(ValueError):
    """Base privacy-safe Rizzo detector failure."""

    status_kind = "unavailable"

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class RizzoUnavailableError(RizzoError):
    """Model weights, optional runtime, or inference output unavailable."""

    status_kind = "unavailable"


class RizzoOverflowError(RizzoUnavailableError):
    """Page token length exceeded model maximum context window."""

    status_kind = "overflow"


class RizzoMalformedOutputError(RizzoError):
    """Prediction payload or page geometry violated Cycle 05 contract."""

    status_kind = "malformed"


@dataclass
class RizzoPageResult:
    findings: list[dict[str, Any]]
    status: str  # "off" | "ok" | "unavailable" | "malformed" | "overflow" | "ocr_failed"
    ok: bool
    error_code: str = ""
    raw_prediction_count: int = 0
    added_review_count: int = 0
    suppressed_by_locked_count: int = 0
    category_filtered_count: int = 0
    whitespace_dropped_count: int = 0
    whitespace_drops: list[dict[str, Any]] = field(default_factory=list)
    infer_ms: float = 0.0
    cold_load_ms: float = 0.0
    worker_rss_mib: float = 0.0
    worker_peak_rss_mib: float = 0.0
    source_revision: str = ""
    lines_sha256: str = ""

    def to_safe_meta(self) -> dict[str, Any]:
        """Privacy-safe per-page scan metadata (zero PII, text, or local paths)."""
        return {
            "detectorId": DETECTOR_ID,
            "detectorVersion": DETECTOR_VERSION,
            "modelRepoId": MODEL_REPO_ID,
            "modelRevision": MODEL_REVISION,
            "adapterReference": ADAPTER_REFERENCE,
            "licenseStatus": LICENSE_STATUS,
            "status": self.status,
            "ok": self.ok,
            "errorCode": self.error_code,
            "rawPredictionCount": self.raw_prediction_count,
            "addedReviewCount": self.added_review_count,
            "suppressedByLockedCount": self.suppressed_by_locked_count,
            "categoryFilteredCount": self.category_filtered_count,
            "whitespaceDroppedCount": self.whitespace_dropped_count,
            "inferMs": round(float(self.infer_ms), 3),
            "coldLoadMs": round(float(self.cold_load_ms), 3),
            "workerRssMiB": round(float(self.worker_rss_mib), 2),
            "workerPeakRssMiB": round(float(self.worker_peak_rss_mib), 2),
            "sourceRevision": self.source_revision,
            "linesSha256": self.lines_sha256,
            "reviewOnlyEnforced": True,
            "containsPii": False,
        }


def is_unicode_whitespace(ch: str) -> bool:
    """Cycle 05 rule: Unicode White_Space only; Python's 4 C0 separators excluded."""
    return ch.isspace() and ch not in "\x1c\x1d\x1e\x1f"


def resolve_model_dir(explicit_dir: str | Path | None = None) -> Path:
    if explicit_dir is not None:
        return Path(explicit_dir).resolve()
    env_dir = (os.environ.get("REDACTOR_RIZZO_DIR") or "").strip()
    if env_dir:
        return Path(env_dir).resolve()
    return (ROOT / "work" / "optional-models" / "rizzo-pii-0.3B").resolve()


def resolve_runtime_python(explicit_python: str | Path | None = None) -> str:
    if explicit_python is not None:
        return str(Path(explicit_python).resolve())
    env_py = (os.environ.get("REDACTOR_RIZZO_PYTHON") or "").strip()
    if env_py:
        return env_py
    return sys.executable


_VERIFY_CACHE_LOCK = RLock()
_VERIFIED_SIGNATURES: dict[str, tuple[tuple[str, int, int], ...]] = {}
_RUNTIME_PROBE_CACHE: dict[str, tuple[bool, str]] = {}


def verify_local_weights(model_dir: str | Path | None = None) -> Path:
    """Verify locally supplied Rizzo weights against pinned sizes and SHA-256 hashes.

    Never performs network downloads. Raises ``RizzoUnavailableError`` with a
    privacy-safe error code (no filesystem paths in message) on any mismatch.
    """
    folder = resolve_model_dir(model_dir)
    if not folder.is_dir():
        raise RizzoUnavailableError("WEIGHTS_NOT_FOUND")

    for meta_candidate in (folder / "rizzo-pii-0.3B.json", folder.parent / "rizzo-pii-0.3B.json"):
        if meta_candidate.is_file():
            try:
                meta = json.loads(meta_candidate.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise RizzoUnavailableError("METADATA_UNREADABLE") from exc
            if not isinstance(meta, dict) or meta.get("sha") != MODEL_REVISION or meta.get("id") != MODEL_REPO_ID:
                raise RizzoUnavailableError("REVISION_MISMATCH")

    stat_sig: list[tuple[str, int, int]] = []
    for rel, (_, expected_bytes) in PINNED_FILES.items():
        path = folder / rel
        if not path.is_file():
            raise RizzoUnavailableError("WEIGHTS_INCOMPLETE")
        st = path.stat()
        if st.st_size != expected_bytes:
            raise RizzoUnavailableError("WEIGHTS_SIZE_MISMATCH")
        stat_sig.append((rel, st.st_size, st.st_mtime_ns))

    sig_tuple = tuple(stat_sig)
    cache_key = str(folder)
    with _VERIFY_CACHE_LOCK:
        if _VERIFIED_SIGNATURES.get(cache_key) == sig_tuple:
            return folder

    for rel, (expected_sha, expected_bytes) in PINNED_FILES.items():
        path = folder / rel
        try:
            with path.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
        except OSError as exc:
            raise RizzoUnavailableError("WEIGHTS_UNREADABLE") from exc
        if path.stat().st_size != expected_bytes or digest != expected_sha:
            raise RizzoUnavailableError("WEIGHTS_HASH_MISMATCH")

    with _VERIFY_CACHE_LOCK:
        _VERIFIED_SIGNATURES[cache_key] = sig_tuple
    return folder


def _probe_runtime_python(runtime_python: str) -> tuple[bool, str]:
    """Check whether numpy, onnxruntime, and tokenizers exist without loading weights."""
    with _VERIFY_CACHE_LOCK:
        cached = _RUNTIME_PROBE_CACHE.get(runtime_python)
        if cached is not None:
            return cached

    if runtime_python == sys.executable:
        import importlib.util

        missing = [
            mod
            for mod in ("numpy", "onnxruntime", "tokenizers")
            if importlib.util.find_spec(mod) is None
        ]
        result = (not missing, "" if not missing else "RUNTIME_DEPS_MISSING")
    elif not Path(runtime_python).is_file():
        result = (False, "RUNTIME_PYTHON_NOT_FOUND")
    else:
        try:
            proc = subprocess.run(
                [
                    runtime_python,
                    "-B",
                    "-c",
                    "import importlib.util, sys; "
                    "ok = all(importlib.util.find_spec(m) is not None for m in ('numpy','onnxruntime','tokenizers')); "
                    "sys.exit(0 if ok else 3)",
                ],
                capture_output=True,
                timeout=10,
                check=False,
            )
            result = (proc.returncode == 0, "" if proc.returncode == 0 else "RUNTIME_DEPS_MISSING")
        except (OSError, subprocess.SubprocessError):
            result = (False, "RUNTIME_PROBE_FAILED")

    with _VERIFY_CACHE_LOCK:
        _RUNTIME_PROBE_CACHE[runtime_python] = result
    return result


def compute_lines_sha256(lines: dict[int, tuple[str, list[Any]]]) -> str:
    """Canonical SHA-256 digest of ordered page lines and word geometry."""
    serializable = [
        [
            int(line_id),
            text,
            [[int(a), int(b), [round(float(v), 6) for v in box]] for a, b, box in spans],
        ]
        for line_id, (text, spans) in lines.items()
    ]
    raw = json.dumps(serializable, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    return sha256(raw).hexdigest()


def _span_rect(spans: list[tuple[int, int, Any]], start: int, end: int) -> tuple[float, float, float, float] | None:
    boxes = [box for left, right, box in spans if left < end and right > start]
    if not boxes:
        return None
    return (
        float(min(b[0] for b in boxes)),
        float(min(b[1] for b in boxes)),
        float(max(b[2] for b in boxes)),
        float(max(b[3] for b in boxes)),
    )


def validate_lines_geometry(page_text: str, lines: dict[int, tuple[str, list[Any]]]) -> None:
    """Cycle 05 strict page-text and word-geometry integrity check."""
    if (
        not isinstance(lines, dict)
        or not lines
        or not isinstance(page_text, str)
        or all(is_unicode_whitespace(ch) for ch in page_text)
    ):
        raise RizzoMalformedOutputError("MISSING_TEXT_OR_LINES")
    if "\n".join(line_text for line_text, _ in lines.values()) != page_text:
        raise RizzoMalformedOutputError("TEXT_LINE_ALIGNMENT_MISMATCH")
    for line_text, spans in lines.values():
        if not isinstance(line_text, str) or not isinstance(spans, list):
            raise RizzoMalformedOutputError("INVALID_LINE_STRUCTURE")
        seen: set[int] = set()
        for entry in spans:
            if not isinstance(entry, (tuple, list)) or len(entry) != 3:
                raise RizzoMalformedOutputError("INVALID_SPAN_ENTRY")
            a, b, box = entry
            if (
                type(a) is not int
                or type(b) is not int
                or not isinstance(box, (tuple, list))
                or len(box) != 4
            ):
                raise RizzoMalformedOutputError("INVALID_LINE_GEOMETRY")
            x0, y0, x1, y1 = box
            if not all(type(v) in (int, float) and math.isfinite(v) for v in (x0, y0, x1, y1)):
                raise RizzoMalformedOutputError("NONFINITE_LINE_GEOMETRY")
            if not (0 <= a < b <= len(line_text) and 0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
                raise RizzoMalformedOutputError("INVALID_LINE_GEOMETRY")
            seen.update(range(a, b))
        if any(idx not in seen and not is_unicode_whitespace(ch) for idx, ch in enumerate(line_text)):
            raise RizzoMalformedOutputError("INCOMPLETE_LINE_GEOMETRY")


def normalize_predictions(
    document_id: str,
    page_number: int,
    page_text: str,
    lines: dict[int, tuple[str, list[Any]]],
    predictions: Any,
    *,
    ocr_used: bool = False,
    ocr_lang: str = "rus+eng+nor",
    workspace_id: str = "default",
    source_revision: str = "",
    lines_sha256: str = "",
    processing_cost_ms: float = 0.0,
) -> tuple[list[ec.Evidence], list[dict[str, Any]]]:
    """Validate and project Rizzo predictions onto Salmon ``Evidence`` records.

    Implements the validated Norway Cycle 05 boundary contract:
    - ``predictions is None`` raises ``RizzoUnavailableError("MISSING_PREDICTIONS")``.
    - Non-list ``predictions`` raises ``RizzoMalformedOutputError("OUTPUT_NOT_LIST")``.
    - Valid empty ``predictions == []`` returns ``([], [])``.
    - Intervals wholly within Unicode ``White_Space`` (excluding C0 ``\\x1c-\\x1f``)
      are discarded ONLY after passing full type, bounds, known-label, and finite
      ``[0, 1]`` score checks, and each drop is recorded with privacy-safe metadata.
    - Non-empty intervals retain both ``rawSpan`` and trimmed ``text_span`` offsets,
      reject cross-line spans, verify normalized bounding boxes, and enter ``REVIEW``
      (``review_only=True``, ``mandatory=False``, ``ui_state="REVIEW_REQUIRED"``).
    """
    if predictions is None:
        raise RizzoUnavailableError("MISSING_PREDICTIONS")
    if not isinstance(predictions, list):
        raise RizzoMalformedOutputError("OUTPUT_NOT_LIST")

    validate_lines_geometry(page_text, lines)

    eff_lines_sha = lines_sha256 or compute_lines_sha256(lines)
    eff_source_rev = source_revision or document_id or eff_lines_sha

    valid_spans: list[tuple[int, int, str, float]] = []
    discarded: list[dict[str, Any]] = []
    for item in predictions:
        if isinstance(item, dict):
            if not {"start", "end", "entity_group", "score"} <= set(item):
                raise RizzoMalformedOutputError("MALFORMED_PREDICTION_ITEM")
            raw_tuple = (item["start"], item["end"], item["entity_group"], item["score"])
        elif isinstance(item, (list, tuple)) and len(item) == 4:
            raw_tuple = (item[0], item[1], item[2], item[3])
        else:
            raise RizzoMalformedOutputError("MALFORMED_PREDICTION_ITEM")

        start, end, tag, score = raw_tuple
        if (
            type(start) is not int
            or type(end) is not int
            or not (0 <= start < end <= len(page_text))
            or not isinstance(tag, str)
            or tag not in RIZZO_CATEGORIES
            or type(score) not in (int, float)
            or not math.isfinite(score)
            or not (0.0 <= float(score) <= 1.0)
        ):
            raise RizzoMalformedOutputError("INVALID_PREDICTION_FIELDS")

        raw_slice = page_text[start:end]
        if all(is_unicode_whitespace(ch) for ch in raw_slice):
            discarded.append(
                {
                    "doc": document_id,
                    "page": page_number,
                    "rawSpan": [start, end],
                    "tag": tag,
                    "confidence": float(score),
                    "revision": MODEL_REVISION,
                    "source": ADAPTER_REFERENCE,
                    "sourceRevision": eff_source_rev,
                    "linesSha256": eff_lines_sha,
                    "reason": "WHITESPACE_ONLY",
                }
            )
        else:
            valid_spans.append((start, end, tag, float(score)))

    evidence_out: list[ec.Evidence] = []
    for start, end, tag, score in valid_spans:
        a = start
        while a < end and is_unicode_whitespace(page_text[a]):
            a += 1
        b = end
        while b > a and is_unicode_whitespace(page_text[b - 1]):
            b -= 1
        if b <= a or "\n" in page_text[a:b]:
            raise RizzoMalformedOutputError("CROSS_LINE_BOUNDARY")

        off = 0
        matched_row: int | None = None
        matched_spans: list[Any] = []
        for row_id, (line_text, line_spans) in lines.items():
            if off <= a < b <= off + len(line_text):
                matched_row = int(row_id)
                matched_spans = line_spans
                break
            off += len(line_text) + 1
        if matched_row is None:
            raise RizzoMalformedOutputError("LINE_PROJECTION_FAILED")

        box = _span_rect(matched_spans, a - off, b - off)
        if box is None or not (0.0 <= box[0] < box[2] <= 1.0 and 0.0 <= box[1] < box[3] <= 1.0):
            raise RizzoMalformedOutputError("PROJECTION_GEOMETRY_INVALID")

        ev = ec.adapt_model_finding(
            {
                "page": page_number,
                "kind": RIZZO_CATEGORIES[tag],
                "box": box,
                "span": (a, b),
                "source": "scan" if ocr_used else "native",
                "confidence": score,
                "reviewOnly": True,
            },
            model_id="rizzo-pii",
            ocr_used=ocr_used,
            ocr_lang=ocr_lang,
            workspace_id=workspace_id,
            document_id=document_id,
        )
        provenance = {
            **ev.provenance,
            "modelRepoId": MODEL_REPO_ID,
            "revision": MODEL_REVISION,
            "git": ADAPTER_REFERENCE,
            "label": tag,
            "rawSpan": [start, end],
            "trimmedSpan": [a, b],
            "line": matched_row,
            "lineSpan": [a - off, b - off],
            "sourceRevision": eff_source_rev,
            "linesSha256": eff_lines_sha,
            "score": "mean token softmax",
        }
        evidence_out.append(
            replace(
                ev,
                detector_version=DETECTOR_VERSION,
                mandatory=False,
                review_only=True,
                ui_state="REVIEW_REQUIRED",
                geometry_support=True,
                context_support=False,
                processing_cost_ms=processing_cost_ms,
                provenance=provenance,
            )
        )

    return evidence_out, discarded


def _box_covered_by_locked(
    candidate: tuple[float, float, float, float],
    locked_boxes: list[tuple[float, float, float, float]],
    *,
    threshold: float = 0.98,
) -> bool:
    cand_area = max(1e-9, (candidate[2] - candidate[0]) * (candidate[3] - candidate[1]))
    for locked in locked_boxes:
        ix = min(candidate[2], locked[2]) - max(candidate[0], locked[0])
        iy = min(candidate[3], locked[3]) - max(candidate[1], locked[1])
        if ix > 0 and iy > 0 and ((ix * iy) / cand_area) >= threshold:
            return True
    return False


class _IsolatedRizzoWorkerClient:
    """Lazy persistent subprocess client for isolated offline Rizzo ONNX inference."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._proc: subprocess.Popen[str] | None = None
        self._bound_model_dir: str = ""
        self._bound_python: str = ""
        self._cold_load_ms: float = 0.0
        self._last_rss_mib: float = 0.0
        self._peak_rss_mib: float = 0.0
        self._calls: int = 0
        self._errors: int = 0
        self._last_error_code: str = ""

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            loaded = self._proc is not None and self._proc.poll() is None
            return {
                "loaded": loaded,
                "calls": self._calls,
                "errors": self._errors,
                "lastErrorCode": self._last_error_code,
                "coldLoadMs": round(self._cold_load_ms, 3),
                "workerRssMiB": round(self._last_rss_mib, 2) if loaded else 0.0,
                "workerPeakRssMiB": round(self._peak_rss_mib, 2),
            }

    def shutdown(self) -> None:
        with self._lock:
            self._terminate_locked()

    def _terminate_locked(self) -> None:
        proc = self._proc
        self._proc = None
        self._bound_model_dir = ""
        self._bound_python = ""
        if proc is None:
            return
        try:
            if proc.stdin:
                try:
                    proc.stdin.write(json.dumps({"op": "quit"}) + "\n")
                    proc.stdin.flush()
                except OSError:
                    pass
                proc.stdin.close()
            proc.wait(timeout=2)
        except (OSError, subprocess.SubprocessError):
            try:
                proc.kill()
                proc.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                pass
        finally:
            for stream in (proc.stdout, proc.stderr):
                if stream:
                    try:
                        stream.close()
                    except OSError:
                        pass

    def _read_protocol_msg(self, proc: subprocess.Popen[str]) -> dict[str, Any]:
        assert proc.stdout is not None
        for _ in range(128):
            line = proc.stdout.readline()
            if not line:
                raise RizzoUnavailableError("WORKER_EOF")
            stripped = line.strip()
            if stripped.startswith(WORKER_PROTOCOL_PREFIX):
                payload = stripped[len(WORKER_PROTOCOL_PREFIX) :]
                try:
                    msg = json.loads(payload)
                except ValueError as exc:
                    raise RizzoMalformedOutputError("WORKER_PROTOCOL_CORRUPT") from exc
                if not isinstance(msg, dict):
                    raise RizzoMalformedOutputError("WORKER_PROTOCOL_CORRUPT")
                return msg
        raise RizzoMalformedOutputError("WORKER_PROTOCOL_OVERFLOW")

    def _ensure_started_locked(self, verified_dir: Path, runtime_python: str) -> float:
        target_dir = str(verified_dir)
        if (
            self._proc is not None
            and self._proc.poll() is None
            and self._bound_model_dir == target_dir
            and self._bound_python == runtime_python
        ):
            return 0.0

        self._terminate_locked()
        ok_rt, rt_code = _probe_runtime_python(runtime_python)
        if not ok_rt:
            raise RizzoUnavailableError(rt_code or "RUNTIME_DEPS_MISSING")

        env = dict(os.environ)
        env.update(
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            ORT_DISABLE_TELEMETRY="1",
            NO_PROXY="*",
            PYTHONUNBUFFERED="1",
        )
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        t0 = time.perf_counter()
        try:
            proc = subprocess.Popen(
                [
                    runtime_python,
                    "-B",
                    str(Path(__file__).resolve()),
                    "--worker",
                    "--model-dir",
                    target_dir,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                env=env,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise RizzoUnavailableError("WORKER_SPAWN_FAILED") from exc

        try:
            ready = self._read_protocol_msg(proc)
        except Exception:
            self._proc = proc
            self._terminate_locked()
            raise

        if not ready.get("ok"):
            self._proc = proc
            self._terminate_locked()
            raise RizzoUnavailableError(str(ready.get("errorCode") or "WORKER_INIT_FAILED"))

        cold_ms = float(ready.get("coldLoadMs") or ((time.perf_counter() - t0) * 1000.0))
        self._proc = proc
        self._bound_model_dir = target_dir
        self._bound_python = runtime_python
        self._cold_load_ms = cold_ms
        self._last_rss_mib = float(ready.get("workerRssMiB") or 0.0)
        self._peak_rss_mib = max(self._peak_rss_mib, float(ready.get("workerPeakRssMiB") or self._last_rss_mib))
        return cold_ms

    def predict(
        self,
        text: str,
        *,
        model_dir: str | Path | None = None,
        runtime_python: str | Path | None = None,
    ) -> tuple[list[Any], float, float, float, float]:
        verified_dir = verify_local_weights(model_dir)
        rt_py = resolve_runtime_python(runtime_python)
        with self._lock:
            self._calls += 1
            try:
                cold_ms = self._ensure_started_locked(verified_dir, rt_py)
                proc = self._proc
                assert proc is not None and proc.stdin is not None
                t0 = time.perf_counter()
                proc.stdin.write(json.dumps({"op": "predict", "text": text}, ensure_ascii=False) + "\n")
                proc.stdin.flush()
                resp = self._read_protocol_msg(proc)
                dt_ms = float(resp.get("inferMs") or ((time.perf_counter() - t0) * 1000.0))
                rss = float(resp.get("workerRssMiB") or self._last_rss_mib)
                peak_rss = max(self._peak_rss_mib, float(resp.get("workerPeakRssMiB") or rss))
                self._last_rss_mib = rss
                self._peak_rss_mib = peak_rss
                if not resp.get("ok"):
                    code = str(resp.get("errorCode") or "WORKER_INFER_FAILED")
                    self._errors += 1
                    self._last_error_code = code
                    if code == "RIZZO_TOKEN_OVERFLOW":
                        raise RizzoOverflowError(code)
                    raise RizzoUnavailableError(code)
                return resp.get("predictions"), dt_ms, cold_ms, rss, peak_rss
            except RizzoError as exc:
                self._errors += 1
                self._last_error_code = exc.code
                if exc.code in ("WORKER_EOF", "WORKER_PROTOCOL_CORRUPT", "WORKER_PROTOCOL_OVERFLOW"):
                    self._terminate_locked()
                raise
            except Exception as exc:
                self._errors += 1
                self._last_error_code = type(exc).__name__
                self._terminate_locked()
                raise RizzoUnavailableError("WORKER_IO_ERROR") from exc


_WORKER_CLIENT = _IsolatedRizzoWorkerClient()
atexit.register(_WORKER_CLIENT.shutdown)


def shutdown_worker() -> None:
    """Explicitly stop the isolated Rizzo worker process if running."""
    _WORKER_CLIENT.shutdown()


def is_model_loaded() -> bool:
    """Return True only when the isolated Rizzo ONNX worker is currently alive."""
    return _WORKER_CLIENT.is_loaded


def diagnostic_status(
    *,
    model_dir: str | Path | None = None,
    runtime_python: str | Path | None = None,
    verify_hashes: bool = False,
) -> dict[str, Any]:
    """Return privacy-safe readiness status without loading the ONNX model."""
    folder = resolve_model_dir(model_dir)
    rt_py = resolve_runtime_python(runtime_python)
    weights_present = folder.is_dir() and all((folder / rel).is_file() for rel in PINNED_FILES)
    sizes_match = weights_present and all(
        (folder / rel).stat().st_size == expected_bytes for rel, (_, expected_bytes) in PINNED_FILES.items()
    )
    hashes_verified = False
    weight_error = ""
    if weights_present and sizes_match:
        with _VERIFY_CACHE_LOCK:
            cached_sig = _VERIFIED_SIGNATURES.get(str(folder))
        if cached_sig is not None:
            hashes_verified = True
        elif verify_hashes:
            try:
                verify_local_weights(folder)
                hashes_verified = True
            except RizzoError as exc:
                weight_error = exc.code
    elif weights_present and not sizes_match:
        weight_error = "WEIGHTS_SIZE_MISMATCH"
    else:
        weight_error = "WEIGHTS_NOT_FOUND"

    runtime_ok, runtime_err = _probe_runtime_python(rt_py)
    snap = _WORKER_CLIENT.snapshot()
    ready = bool(weights_present and sizes_match and runtime_ok and (hashes_verified or not verify_hashes))
    if snap["loaded"]:
        state = "LOADED"
    elif ready:
        state = "READY_UNLOADED"
    elif not weights_present:
        state = "WEIGHTS_NOT_CONFIGURED"
    elif not sizes_match or weight_error == "WEIGHTS_HASH_MISMATCH":
        state = "WEIGHTS_INVALID"
    else:
        state = "RUNTIME_UNAVAILABLE"

    return {
        "detectorId": DETECTOR_ID,
        "detectorVersion": DETECTOR_VERSION,
        "modelRepoId": MODEL_REPO_ID,
        "modelRevision": MODEL_REVISION,
        "adapterReference": ADAPTER_REFERENCE,
        "licenseStatus": LICENSE_STATUS,
        "enabledByDefault": ENABLED_BY_DEFAULT,
        "reviewOnly": True,
        "isolatedSubprocess": True,
        "autoDownload": False,
        "packagedInPortable": False,
        "status": state,
        "available": ready,
        "weightsPresent": weights_present,
        "weightsSizeVerified": sizes_match,
        "weightsHashVerified": hashes_verified,
        "runtimeAvailable": runtime_ok,
        "diskOverheadBytes": PINNED_TOTAL_BYTES if weights_present else 0,
        "pinnedBytesExpected": PINNED_TOTAL_BYTES,
        "errorCode": ("" if ready else (weight_error or runtime_err)),
        "containsPii": False,
        **snap,
    }


def augment_pdf_findings(
    *,
    pdf_bytes: bytes,
    page_number: int,
    lines: dict[int, tuple[str, list[Any]]],
    baseline_findings: list[dict[str, Any]],
    categories: set[str] | frozenset[str],
    labels_map: dict[str, str],
    enabled: bool = False,
    ocr_used: bool = False,
    ocr_failed: bool = False,
    projection: Any = None,
    workspace_id: str = "default",
    model_dir: str | Path | None = None,
    runtime_python: str | Path | None = None,
    predictor_fn: Callable[[str], Any] | None = None,
) -> RizzoPageResult:
    """Run optional Rizzo detection after baseline rules and Community Packs.

    Guarantees:
    - When ``enabled=False``, returns ``baseline_findings`` unchanged with zero
      model loading or worker activity.
    - Every finding in ``baseline_findings`` is preserved bit-for-bit in its
      original order; ``mandatory=True`` masks cannot be removed or downgraded.
    - All added Rizzo candidates have ``reviewOnly=True``, ``mandatory=False``,
      ``uiState="REVIEW_REQUIRED"``.
    - On any missing weights, hash failure, runtime error, overflow, or malformed
      prediction/geometry, ``baseline_findings`` are returned intact with
      ``ok=False`` and a privacy-safe ``status``/``error_code``.
    """
    preserved = list(baseline_findings)
    if not enabled:
        return RizzoPageResult(findings=preserved, status="off", ok=True)

    ws_id = (str(workspace_id).strip().lower() if workspace_id is not None else "") or "default"
    doc_sha = sha256(pdf_bytes).hexdigest()
    lines_sha = compute_lines_sha256(lines) if isinstance(lines, dict) and lines else ""
    source_rev = f"pdf:{doc_sha[:24]}:p{page_number}:lines:{lines_sha[:24]}" if lines_sha else f"pdf:{doc_sha[:24]}:p{page_number}"

    if ocr_failed:
        return RizzoPageResult(
            findings=preserved,
            status="ocr_failed",
            ok=False,
            error_code="OCR_FAILURE",
            source_revision=source_rev,
            lines_sha256=lines_sha,
        )

    if isinstance(lines, dict) and not lines:
        return RizzoPageResult(
            findings=preserved,
            status="ok",
            ok=True,
            source_revision=source_rev,
            lines_sha256=lines_sha,
        )

    page_text = "\n".join(line_text for line_text, _ in lines.values()) if isinstance(lines, dict) else ""
    if isinstance(lines, dict) and lines and not page_text.strip() and all(not sp for _, sp in lines.values()):
        return RizzoPageResult(
            findings=preserved,
            status="malformed",
            ok=False,
            error_code="MISSING_TEXT_OR_LINES",
            source_revision=source_rev,
            lines_sha256=lines_sha,
        )

    t0 = time.perf_counter()
    cold_ms = 0.0
    rss_mib = 0.0
    peak_rss_mib = 0.0
    try:
        # Validate line text and word geometry BEFORE invoking inference.
        validate_lines_geometry(page_text, lines)
        if predictor_fn is not None:
            t_inf = time.perf_counter()
            raw_preds = predictor_fn(page_text)
            infer_ms = (time.perf_counter() - t_inf) * 1000.0
        else:
            raw_preds, infer_ms, cold_ms, rss_mib, peak_rss_mib = _WORKER_CLIENT.predict(
                page_text,
                model_dir=model_dir,
                runtime_python=runtime_python,
            )
        rizzo_ev, whitespace_drops = normalize_predictions(
            doc_sha,
            page_number,
            page_text,
            lines,
            raw_preds,
            ocr_used=ocr_used,
            workspace_id=ws_id,
            source_revision=source_rev,
            lines_sha256=lines_sha,
            processing_cost_ms=infer_ms,
        )
    except RizzoError as exc:
        dt = (time.perf_counter() - t0) * 1000.0
        perf_metrics.PERF_TRACKER.record("model_assisted", dt, operation=f"rizzo:{exc.status_kind}")
        return RizzoPageResult(
            findings=preserved,
            status=exc.status_kind,
            ok=False,
            error_code=exc.code,
            infer_ms=dt,
            cold_load_ms=cold_ms,
            worker_rss_mib=rss_mib,
            worker_peak_rss_mib=peak_rss_mib,
            source_revision=source_rev,
            lines_sha256=lines_sha,
        )
    except Exception:
        dt = (time.perf_counter() - t0) * 1000.0
        perf_metrics.PERF_TRACKER.record("model_assisted", dt, operation="rizzo:unavailable")
        return RizzoPageResult(
            findings=preserved,
            status="unavailable",
            ok=False,
            error_code="UNEXPECTED_DETECTOR_ERROR",
            infer_ms=dt,
            cold_load_ms=cold_ms,
            worker_rss_mib=rss_mib,
            worker_peak_rss_mib=peak_rss_mib,
            source_revision=source_rev,
            lines_sha256=lines_sha,
        )

    # Project boxes from rectified scan coordinates back to original page space when needed.
    projected_polygons: dict[str, list[list[float]]] = {}
    if projection is not None:
        import media

        projected_ev: list[ec.Evidence] = []
        for ev in rizzo_ev:
            assert ev.bounding_box is not None
            p_box, p_poly = media.project_box(ev.bounding_box, *projection)
            if not (0.0 <= p_box[0] < p_box[2] <= 1.0 and 0.0 <= p_box[1] < p_box[3] <= 1.0):
                return RizzoPageResult(
                    findings=preserved,
                    status="malformed",
                    ok=False,
                    error_code="PROJECTED_GEOMETRY_INVALID",
                    infer_ms=infer_ms,
                    cold_load_ms=cold_ms,
                    worker_rss_mib=rss_mib,
                    worker_peak_rss_mib=peak_rss_mib,
                    source_revision=source_rev,
                    lines_sha256=lines_sha,
                )
            projected_polygons[ev.candidate_id] = p_poly
            projected_ev.append(replace(ev, bounding_box=p_box))
        rizzo_ev = projected_ev

    # Build baseline Evidence records for non-destructive conflict arbitration.
    base_ev: list[ec.Evidence] = []
    locked_boxes: list[tuple[float, float, float, float]] = []
    mandatory_snapshot: list[tuple[int, tuple[float, float, float, float]]] = []
    for idx, bf in enumerate(preserved):
        b_raw = bf.get("box")
        b_tup = tuple(float(v) for v in b_raw) if isinstance(b_raw, (list, tuple)) and len(b_raw) == 4 else None
        is_mand = bool(bf.get("mandatory") or (bf.get("evidence") or {}).get("mandatory"))
        is_rev = bool(bf.get("reviewOnly") or (bf.get("evidence") or {}).get("reviewOnly"))
        if b_tup is not None and (is_mand or not is_rev):
            locked_boxes.append(b_tup)  # type: ignore[arg-type]
        if is_mand and b_tup is not None:
            mandatory_snapshot.append((idx, b_tup))  # type: ignore[arg-type]
        adapted = ec.adapt_finding_auto(
            {**bf, "page": page_number},
            ocr_used=ocr_used,
            workspace_id=ws_id,
            document_id=doc_sha,
        )
        if is_mand and not adapted.mandatory:
            adapted = replace(adapted, mandatory=True, review_only=False, ui_state="MANDATORY_MASK")
        base_ev.append(adapted)

    merged_groups = ec.merge_evidence(base_ev + rizzo_ev)
    flags_by_cid: dict[str, list[str]] = {}
    for grp in merged_groups:
        g_flags = [f for f in grp["conflictFlags"] if f != "MANDATORY_STICKY"]
        for member in grp["evidence"]:
            flags_by_cid[member.candidate_id] = list(g_flags)

    existing_review_keys = {
        (str(bf.get("kind") or ""), tuple(round(float(v), 6) for v in (bf.get("box") or ())))
        for bf in preserved
        if isinstance(bf.get("box"), (list, tuple)) and len(bf["box"]) == 4
    }

    suppressed_locked = 0
    category_filtered = 0
    added = 0
    for ev in rizzo_ev:
        if ev.category not in categories:
            category_filtered += 1
            continue
        assert ev.bounding_box is not None and ev.text_span is not None
        if _box_covered_by_locked(ev.bounding_box, locked_boxes):
            suppressed_locked += 1
            continue
        dedup_key = (ev.category, tuple(round(float(v), 6) for v in ev.bounding_box))
        if dedup_key in existing_review_keys:
            suppressed_locked += 1
            continue
        existing_review_keys.add(dedup_key)

        ev_with_flags = replace(
            ev,
            mandatory=False,
            review_only=True,
            ui_state="REVIEW_REQUIRED",
            conflict_flags=sorted(set(ev.conflict_flags) | set(flags_by_cid.get(ev.candidate_id, []))),
        )
        ui_meta = ev_with_flags.to_ui_meta()
        ui_meta.update(
            {
                "mandatory": False,
                "reviewOnly": True,
                "uiState": "REVIEW_REQUIRED",
                "confidence": round(float(ev.confidence or 0.0), 6),
                "confidenceCalibrated": None,
                "provenance": dict(ev_with_flags.provenance),
            }
        )
        base_label = labels_map.get(ev.category, ev.category)
        finding: dict[str, Any] = {
            "page": page_number,
            "box": ev.bounding_box,
            "kind": ev.category,
            "label": f"{base_label} · Rizzo · проверить",
            "text": page_text[ev.text_span[0] : ev.text_span[1]],
            "source": "Rizzo-PII · проверить",
            "mandatory": False,
            "reviewOnly": True,
            "rizzoCandidate": True,
            "evidence": ui_meta,
        }
        if ev.candidate_id in projected_polygons:
            finding["polygon"] = projected_polygons[ev.candidate_id]
        preserved.append(finding)
        added += 1

    # Hard invariant check: baseline prefix and every mandatory mask remain untouched.
    assert len(preserved) == len(baseline_findings) + added
    for idx, orig_box in mandatory_snapshot:
        cur = preserved[idx]
        assert tuple(float(v) for v in cur["box"]) == orig_box
        assert bool(cur.get("mandatory") or (cur.get("evidence") or {}).get("mandatory")) is True
        assert not bool(cur.get("reviewOnly"))

    total_ms = (time.perf_counter() - t0) * 1000.0
    perf_metrics.PERF_TRACKER.record("model_assisted", total_ms, operation="rizzo:ok")
    return RizzoPageResult(
        findings=preserved,
        status="ok",
        ok=True,
        raw_prediction_count=len(raw_preds),
        added_review_count=added,
        suppressed_by_locked_count=suppressed_locked,
        category_filtered_count=category_filtered,
        whitespace_dropped_count=len(whitespace_drops),
        whitespace_drops=whitespace_drops,
        infer_ms=infer_ms,
        cold_load_ms=cold_ms,
        worker_rss_mib=rss_mib,
        worker_peak_rss_mib=peak_rss_mib,
        source_revision=source_rev,
        lines_sha256=lines_sha,
    )


# ---------------------------------------------------------------------------
# Isolated Subprocess Worker Mode (invoked ONLY via `--worker`)
# ---------------------------------------------------------------------------


def _worker_memory_mib() -> tuple[float, float]:
    """Return ``(current_rss_mib, peak_rss_mib)`` using OS primitives (no psutil needed)."""
    if sys.platform == "win32":
        try:
            import ctypes

            class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = _PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(pmc)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                return (pmc.WorkingSetSize / (1024.0 * 1024.0), pmc.PeakWorkingSetSize / (1024.0 * 1024.0))
        except Exception:
            return (0.0, 0.0)
    else:
        try:
            import resource

            peak_kb = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            peak_mib = peak_kb / (1024.0 * 1024.0) if sys.platform == "darwin" else peak_kb / 1024.0
            cur_mib = peak_mib
            statm = Path("/proc/self/statm")
            if statm.is_file():
                parts = statm.read_text(encoding="ascii").split()
                if len(parts) >= 2:
                    cur_mib = (int(parts[1]) * os.sysconf("SC_PAGE_SIZE")) / (1024.0 * 1024.0)
            return (cur_mib, max(cur_mib, peak_mib))
        except Exception:
            return (0.0, 0.0)
    return (0.0, 0.0)


def _lock_worker_network() -> None:
    """Block all socket connections inside the isolated Rizzo worker process."""

    def _blocked(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("RIZZO_EGRESS_FORBIDDEN")

    socket.socket.connect = _blocked  # type: ignore[method-assign]
    socket.socket.connect_ex = _blocked  # type: ignore[method-assign]
    socket.create_connection = _blocked  # type: ignore[assignment]


def _bio_tag_parts(label_name: str) -> tuple[str, str]:
    if label_name.startswith("B-"):
        return ("B", label_name[2:])
    if label_name.startswith("I-"):
        return ("I", label_name[2:])
    return ("I", label_name)


def _emit_worker_msg(payload: dict[str, Any]) -> None:
    sys.stdout.write(WORKER_PROTOCOL_PREFIX + json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _run_worker(model_dir_arg: str) -> int:
    _lock_worker_network()
    t0 = time.perf_counter()
    try:
        verified_dir = verify_local_weights(model_dir_arg)
        import numpy as np  # type: ignore[import-not-found]
        import onnxruntime as ort  # type: ignore[import-not-found]
        from tokenizers import Tokenizer  # type: ignore[import-not-found]

        cfg = json.loads((verified_dir / "config.json").read_text(encoding="utf-8"))
        id2label = {int(k): str(v) for k, v in cfg["id2label"].items()}
        tc = json.loads((verified_dir / "tokenizer_config.json").read_text(encoding="utf-8"))
        max_len = int(tc.get("model_max_length") or 0)

        tokenizer = Tokenizer.from_file(str(verified_dir / "tokenizer.json"))
        tokenizer.no_padding()
        if 0 < max_len < 10**9:
            tokenizer.enable_truncation(max_len)
        else:
            tokenizer.no_truncation()

        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.intra_op_num_threads = min(4, max(1, os.cpu_count() or 1))
        session = ort.InferenceSession(
            str(verified_dir / "onnx" / "model.onnx"),
            sess_options=so,
            providers=["CPUExecutionProvider"],
        )
        input_names = {inp.name for inp in session.get_inputs()}
    except RizzoError as exc:
        _emit_worker_msg({"ok": False, "errorCode": exc.code})
        return 2
    except ImportError:
        _emit_worker_msg({"ok": False, "errorCode": "RUNTIME_DEPS_MISSING"})
        return 3
    except Exception:
        _emit_worker_msg({"ok": False, "errorCode": "WORKER_LOAD_FAILED"})
        return 4

    cold_ms = (time.perf_counter() - t0) * 1000.0
    cur_rss, peak_rss = _worker_memory_mib()
    _emit_worker_msg(
        {
            "ok": True,
            "event": "ready",
            "coldLoadMs": round(cold_ms, 3),
            "workerRssMiB": round(cur_rss, 2),
            "workerPeakRssMiB": round(peak_rss, 2),
        }
    )

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            _emit_worker_msg({"ok": False, "errorCode": "INVALID_REQUEST"})
            continue
        if not isinstance(req, dict) or req.get("op") == "quit":
            break
        if req.get("op") != "predict" or not isinstance(req.get("text"), str):
            _emit_worker_msg({"ok": False, "errorCode": "UNSUPPORTED_OP"})
            continue

        text = req["text"]
        t_inf = time.perf_counter()
        try:
            enc = tokenizer.encode(text)
            if enc.overflowing:
                cur_rss, peak_rss = _worker_memory_mib()
                _emit_worker_msg(
                    {
                        "ok": False,
                        "errorCode": "RIZZO_TOKEN_OVERFLOW",
                        "inferMs": round((time.perf_counter() - t_inf) * 1000.0, 3),
                        "workerRssMiB": round(cur_rss, 2),
                        "workerPeakRssMiB": round(peak_rss, 2),
                    }
                )
                continue

            ids = np.asarray([enc.ids], dtype=np.int64)
            feeds: dict[str, Any] = {"input_ids": ids}
            if "attention_mask" in input_names:
                feeds["attention_mask"] = np.asarray([enc.attention_mask], dtype=np.int64)
            if "token_type_ids" in input_names:
                feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)

            logits = session.run(["logits"], feeds)[0][0].astype(np.float32, copy=False)
            maxes = np.max(logits, axis=-1, keepdims=True)
            shifted = np.exp(logits - maxes)
            probs = shifted / shifted.sum(axis=-1, keepdims=True)

            tokens: list[tuple[str, float, int, int]] = []
            for idx, (is_special, (s_off, e_off)) in enumerate(zip(enc.special_tokens_mask, enc.offsets)):
                if is_special or e_off <= s_off:
                    continue
                best_idx = int(probs[idx].argmax())
                tokens.append((id2label[best_idx], float(probs[idx][best_idx]), int(s_off), int(e_off)))

            groups: list[list[tuple[str, float, int, int]]] = []
            cur_grp: list[tuple[str, float, int, int]] = []
            for tok in tokens:
                if cur_grp:
                    bi_prefix, base_tag = _bio_tag_parts(tok[0])
                    _, prev_tag = _bio_tag_parts(cur_grp[-1][0])
                    if base_tag == prev_tag and bi_prefix != "B":
                        cur_grp.append(tok)
                        continue
                    groups.append(cur_grp)
                cur_grp = [tok]
            if cur_grp:
                groups.append(cur_grp)

            preds: list[list[Any]] = []
            for grp in groups:
                tag = grp[0][0].split("-", 1)[-1]
                if tag == "O":
                    continue
                start_off = grp[0][2]
                end_off = grp[-1][3]
                mean_score = float(np.nanmean([t[1] for t in grp]))
                preds.append([start_off, end_off, tag, mean_score])

            dt_ms = (time.perf_counter() - t_inf) * 1000.0
            cur_rss, peak_rss = _worker_memory_mib()
            _emit_worker_msg(
                {
                    "ok": True,
                    "predictions": preds,
                    "inferMs": round(dt_ms, 3),
                    "workerRssMiB": round(cur_rss, 2),
                    "workerPeakRssMiB": round(peak_rss, 2),
                }
            )
        except Exception:
            cur_rss, peak_rss = _worker_memory_mib()
            _emit_worker_msg(
                {
                    "ok": False,
                    "errorCode": "WORKER_INFER_EXCEPTION",
                    "inferMs": round((time.perf_counter() - t_inf) * 1000.0, 3),
                    "workerRssMiB": round(cur_rss, 2),
                    "workerPeakRssMiB": round(peak_rss, 2),
                }
            )
    return 0


def _cli_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Isolated optional Rizzo-PII worker & diagnostics")
    parser.add_argument("--worker", action="store_true", help="Run isolated stdin/stdout inference worker")
    parser.add_argument("--model-dir", default="", help="Local directory containing hash-pinned Rizzo weights")
    parser.add_argument("--status", action="store_true", help="Print privacy-safe JSON diagnostic status")
    parser.add_argument("--verify-hashes", action="store_true", help="Verify all 6 pinned SHA-256 digests")
    args = parser.parse_args(argv)
    if args.worker:
        return _run_worker(args.model_dir)
    st = diagnostic_status(
        model_dir=args.model_dir or None,
        verify_hashes=bool(args.verify_hashes),
    )
    print(json.dumps(st, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
