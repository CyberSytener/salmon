"""Local-only performance instrumentation for Salmon (zero PII, zero remote telemetry).

Reuses process resource signals alongside ``resource_dispatch.py`` so Codex and
internal benchmarks can measure production stage latency and peak RSS without
capturing document text, filenames, names, addresses, or any sensitive values.
"""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
import os
from threading import Lock
import time
from typing import Any

STAGES = (
    "pdf_parsing",
    "ocr_primary",
    "ocr_recovery",
    "structural_analysis",
    "rule_detection",
    "dictionary_matching",
    "pack_detection",
    "model_inference",
    "arbitration",
    "export",
    "verification",
)


def peak_rss_mib() -> float:
    """Return process peak resident set size in MiB (cross-platform, stdlib only)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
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
                return round(pmc.PeakWorkingSetSize / (1024 * 1024), 2)
        except Exception:
            return 0.0
    else:
        try:
            import resource

            ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            # Linux reports KiB; macOS reports bytes.
            import sys
            if sys.platform == "darwin":
                return round(ru / (1024 * 1024), 2)
            return round(ru / 1024.0, 2)
        except Exception:
            return 0.0
    return 0.0


class PerfRecorder:
    """Collect privacy-safe numeric stage timings for one document/page operation."""

    def __init__(self, operation: str = "pipeline"):
        self.operation = str(operation)[:48]
        self.stages_ms: dict[str, float] = {}
        self.counters: dict[str, int] = {}
        self.started_at = time.monotonic()

    @contextmanager
    def stage(self, name: str):
        key = name if name in STAGES else "structural_analysis"
        t0 = time.perf_counter()
        try:
            yield
        finally:
            dt = (time.perf_counter() - t0) * 1000.0
            self.stages_ms[key] = round(self.stages_ms.get(key, 0.0) + dt, 3)

    def add_ms(self, name: str, ms: float) -> None:
        key = name if name in STAGES else "structural_analysis"
        self.stages_ms[key] = round(self.stages_ms.get(key, 0.0) + max(0.0, float(ms)), 3)

    def inc(self, counter: str, amount: int = 1) -> None:
        clean = str(counter)[:48]
        self.counters[clean] = self.counters.get(clean, 0) + int(amount)

    def finish(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "totalMs": round((time.monotonic() - self.started_at) * 1000.0, 3),
            "peakRssMiB": peak_rss_mib(),
            "stagesMs": dict(self.stages_ms),
            "counters": dict(self.counters),
        }


class PerfTracker:
    """Bounded in-memory ring buffer of privacy-safe numeric performance snapshots."""

    def __init__(self, maxlen: int = 100):
        self._lock = Lock()
        self._runs: deque[dict[str, Any]] = deque(maxlen=max(10, int(maxlen)))
        self._stage_totals: dict[str, float] = {s: 0.0 for s in STAGES}
        self._stage_counts: dict[str, int] = {s: 0 for s in STAGES}
        self._total_runs = 0

    def record(self, name: str, ms: float, *, operation: str = "stage") -> None:
        key = name if name in STAGES else "structural_analysis"
        val = max(0.0, round(float(ms), 3))
        with self._lock:
            self._stage_totals[key] = self._stage_totals.get(key, 0.0) + val
            self._stage_counts[key] = self._stage_counts.get(key, 0) + 1
            self._total_runs += 1
            self._runs.append({
                "operation": str(operation)[:48],
                "stagesMs": {key: val},
                "peakRssMiB": peak_rss_mib(),
            })

    def record_run(self, recorder: PerfRecorder) -> dict[str, Any]:
        snap = recorder.finish()
        with self._lock:
            self._total_runs += 1
            self._runs.append(snap)
            for k, v in snap["stagesMs"].items():
                self._stage_totals[k] = self._stage_totals.get(k, 0.0) + float(v)
                self._stage_counts[k] = self._stage_counts.get(k, 0) + 1
        return snap

    @contextmanager
    def measure(self, stage_name: str, *, operation: str = "stage"):
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self.record(stage_name, (time.perf_counter() - t0) * 1000.0, operation=operation)

    def summary(self) -> dict[str, Any]:
        with self._lock:
            stages = {}
            for s in STAGES:
                cnt = self._stage_counts.get(s, 0)
                tot = self._stage_totals.get(s, 0.0)
                stages[s] = {
                    "count": cnt,
                    "totalMs": round(tot, 3),
                    "meanMs": round(tot / cnt, 3) if cnt else 0.0,
                }
            return {
                "totalRuns": self._total_runs,
                "bufferedRuns": len(self._runs),
                "peakRssMiB": peak_rss_mib(),
                "stages": stages,
                "recent": list(self._runs)[-10:],
                "telemetryRemote": False,
                "containsPii": False,
            }

    def reset(self) -> None:
        with self._lock:
            self._runs.clear()
            self._stage_totals = {s: 0.0 for s in STAGES}
            self._stage_counts = {s: 0 for s in STAGES}
            self._total_runs = 0


PERF_TRACKER = PerfTracker(maxlen=100)
