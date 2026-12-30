"""Isolated integration hooks for SAAP Cycle 03 components.

All experimental integration points default to ``HookMode.DISABLED`` and enforce
strict production safety invariants:
- ``DISABLED``: no-op, zero call, zero overhead.
- ``SHADOW``: executes hook on an isolated deep copy, records privacy-safe numeric
  delta metrics, and ALWAYS returns the original production output unchanged.
- ``REVIEW_ONLY``: allows only additive suggestions forced to ``reviewOnly=True``,
  ``mandatory=False``, ``uiState="REVIEW_REQUIRED"``. Removals/downgrades are ignored.
- ``ENABLED``: requires explicit ``review_approved=True`` at registration time AND
  still forbids removing/downgrading ``mandatory=True`` items or auto-rejecting
  from a single label.

Hook exceptions are caught and recorded as privacy-safe error codes so an
experimental component can never crash or silently open up the production pipeline.
"""

from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
import time
from typing import Any, Callable

import perf_metrics


class HookMode(str, Enum):
    DISABLED = "DISABLED"
    SHADOW = "SHADOW"
    REVIEW_ONLY = "REVIEW_ONLY"
    ENABLED = "ENABLED"


HOOK_NAMES = (
    "targeted_ocr_recovery",
    "address_detection",
    "evidence_arbitration",
    "mask_geometry_refinement",
    "performance_instrumentation",
)


@dataclass
class _HookSlot:
    name: str
    mode: HookMode = HookMode.DISABLED
    handler: Callable[[dict[str, Any]], Any] | None = None
    review_approved: bool = False
    version: str = "0.0.0"
    last_error_code: str = ""
    calls: int = 0
    errors: int = 0
    total_ms: float = 0.0
    shadow_deltas: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=50))


class HookRegistry:
    """Thread-safe registry for isolated SAAP Cycle 03 integration hooks."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._slots: dict[str, _HookSlot] = {name: _HookSlot(name=name) for name in HOOK_NAMES}

    def register(
        self,
        name: str,
        handler: Callable[[dict[str, Any]], Any],
        *,
        mode: HookMode = HookMode.DISABLED,
        review_approved: bool = False,
        version: str = "0.1.0",
    ) -> None:
        if name not in self._slots:
            raise ValueError(f"UNKNOWN_HOOK:{name}")
        if not isinstance(mode, HookMode):
            mode = HookMode(str(mode).upper())
        if mode == HookMode.ENABLED and not review_approved:
            raise PermissionError(f"HOOK_REQUIRES_REVIEW:{name}")
        if not callable(handler):
            raise ValueError(f"HOOK_NOT_CALLABLE:{name}")
        with self._lock:
            slot = self._slots[name]
            slot.handler = handler
            slot.mode = mode
            slot.review_approved = bool(review_approved)
            slot.version = str(version)[:32]
            slot.last_error_code = ""

    def set_mode(self, name: str, mode: HookMode) -> None:
        if name not in self._slots:
            raise ValueError(f"UNKNOWN_HOOK:{name}")
        if not isinstance(mode, HookMode):
            mode = HookMode(str(mode).upper())
        with self._lock:
            slot = self._slots[name]
            if mode == HookMode.ENABLED and not slot.review_approved:
                raise PermissionError(f"HOOK_REQUIRES_REVIEW:{name}")
            slot.mode = mode

    def unregister(self, name: str) -> None:
        if name not in self._slots:
            raise ValueError(f"UNKNOWN_HOOK:{name}")
        with self._lock:
            self._slots[name] = _HookSlot(name=name)

    def reset_all(self) -> None:
        with self._lock:
            self._slots = {name: _HookSlot(name=name) for name in HOOK_NAMES}

    def status(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {
                name: {
                    "mode": slot.mode.value,
                    "registered": slot.handler is not None,
                    "reviewApproved": slot.review_approved,
                    "version": slot.version,
                    "calls": slot.calls,
                    "errors": slot.errors,
                    "meanMs": round(slot.total_ms / slot.calls, 3) if slot.calls else 0.0,
                    "lastErrorCode": slot.last_error_code,
                    "shadowDeltaCount": len(slot.shadow_deltas),
                }
                for name, slot in self._slots.items()
            }

    def run_findings_hook(
        self,
        name: str,
        findings: list[dict[str, Any]],
        context: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a findings-stage hook respecting DISABLED / SHADOW / REVIEW_ONLY / ENABLED."""
        with self._lock:
            slot = self._slots.get(name)
            if slot is None or slot.mode == HookMode.DISABLED or slot.handler is None:
                return findings
            mode = slot.mode
            handler = slot.handler

        if mode == HookMode.SHADOW:
            t0 = time.perf_counter()
            err_code = ""
            shadow_count = len(findings)
            try:
                out = handler({"findings": deepcopy(findings), "context": deepcopy(context or {})})
                if isinstance(out, list):
                    shadow_count = len(out)
            except Exception as exc:
                err_code = type(exc).__name__
            dt = (time.perf_counter() - t0) * 1000.0
            perf_metrics.PERF_TRACKER.record("arbitration" if "arbitration" in name else "structural_analysis", dt, operation=f"shadow:{name}")
            with self._lock:
                slot.calls += 1
                slot.total_ms += dt
                if err_code:
                    slot.errors += 1
                    slot.last_error_code = err_code
                slot.shadow_deltas.append({
                    "baselineCount": len(findings),
                    "shadowCount": shadow_count,
                    "delta": shadow_count - len(findings),
                    "ms": round(dt, 3),
                    "errorCode": err_code,
                })
            # SHADOW must NEVER mutate production findings.
            return findings

        t0 = time.perf_counter()
        try:
            proposed = handler({"findings": deepcopy(findings), "context": deepcopy(context or {})})
        except Exception as exc:
            dt = (time.perf_counter() - t0) * 1000.0
            with self._lock:
                slot.calls += 1
                slot.errors += 1
                slot.total_ms += dt
                slot.last_error_code = type(exc).__name__
            return findings
        dt = (time.perf_counter() - t0) * 1000.0
        with self._lock:
            slot.calls += 1
            slot.total_ms += dt

        if not isinstance(proposed, list):
            return findings

        if mode == HookMode.REVIEW_ONLY:
            # Additive-only: preserve all existing findings untouched; only append new items as REVIEW_REQUIRED.
            existing_keys = {
                (item.get("page"), item.get("kind"), tuple(item.get("box") or ()))
                for item in findings
            }
            result = list(findings)
            for item in proposed:
                if not isinstance(item, dict):
                    continue
                key = (item.get("page"), item.get("kind"), tuple(item.get("box") or ()))
                if key in existing_keys:
                    continue
                safe_item = deepcopy(item)
                safe_item["reviewOnly"] = True
                safe_item["mandatory"] = False
                ev = safe_item.get("evidence") if isinstance(safe_item.get("evidence"), dict) else {}
                ev.update({"reviewOnly": True, "mandatory": False, "uiState": "REVIEW_REQUIRED", "detectorId": f"saap:{name}"})
                safe_item["evidence"] = ev
                result.append(safe_item)
                existing_keys.add(key)
            return result

        # ENABLED mode (requires review_approved=True):
        # Strictly preserve every mandatory finding (including same-box category remapping)
        # and refuse single-label auto-rejection.
        mandatory_boxes = {
            (orig.get("page"), tuple(orig.get("box") or ()))
            for orig in findings
            if isinstance(orig, dict)
            and bool(orig.get("mandatory") or (orig.get("evidence") or {}).get("mandatory"))
        }
        merged: list[dict[str, Any]] = []
        for item in proposed:
            if not isinstance(item, dict):
                continue
            key = (item.get("page"), tuple(item.get("box") or ()))
            if key in mandatory_boxes:
                safe_item = deepcopy(item)
                safe_item["mandatory"] = True
                safe_item["reviewOnly"] = False
                ev = safe_item.get("evidence") if isinstance(safe_item.get("evidence"), dict) else {}
                ev["mandatory"] = True
                ev["reviewOnly"] = False
                ev["uiState"] = "MANDATORY_MASK"
                safe_item["evidence"] = ev
                merged.append(safe_item)
            else:
                merged.append(item)
        proposed_keys = {
            (item.get("page"), tuple(item.get("box") or ()))
            for item in merged if isinstance(item, dict)
        }
        for orig in findings:
            is_mandatory = bool(orig.get("mandatory") or (orig.get("evidence") or {}).get("mandatory"))
            key = (orig.get("page"), tuple(orig.get("box") or ()))
            if is_mandatory and key not in proposed_keys:
                merged.append(orig)
                proposed_keys.add(key)
            elif key not in proposed_keys:
                # Prevent silent single-label auto-rejection: keep dropped non-mandatory items as reviewOnly.
                kept = deepcopy(orig)
                kept["reviewOnly"] = True
                ev = kept.get("evidence") if isinstance(kept.get("evidence"), dict) else {}
                ev["reviewOnly"] = True
                ev["uiState"] = "REVIEW_REQUIRED"
                flags = list(ev.get("conflictFlags") or [])
                if "HOOK_DROP_BLOCKED" not in flags:
                    flags.append("HOOK_DROP_BLOCKED")
                ev["conflictFlags"] = flags
                kept["evidence"] = ev
                merged.append(kept)
                proposed_keys.add(key)
        return merged

    def run_recovery_hook(self, context: dict[str, Any]) -> Any:
        """Execute targeted_ocr_recovery hook in isolated SHADOW/REVIEW_ONLY/ENABLED mode."""
        with self._lock:
            slot = self._slots["targeted_ocr_recovery"]
            if slot.mode == HookMode.DISABLED or slot.handler is None:
                return None
            mode = slot.mode
            handler = slot.handler
        t0 = time.perf_counter()
        err_code = ""
        result = None
        try:
            result = handler(deepcopy(context))
        except Exception as exc:
            err_code = type(exc).__name__
        dt = (time.perf_counter() - t0) * 1000.0
        perf_metrics.PERF_TRACKER.record("ocr_recovery", dt, operation=f"{mode.value.lower()}:ocr_recovery")
        with self._lock:
            slot.calls += 1
            slot.total_ms += dt
            if err_code:
                slot.errors += 1
                slot.last_error_code = err_code
        return None if mode == HookMode.SHADOW else result


REGISTRY = HookRegistry()
