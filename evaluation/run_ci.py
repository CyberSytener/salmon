"""SAL-022: Unified CI runner for Salmon Private Context Engine & NDA AI Privacy Gateway.

Explicitly separates two distinct test classes so mock-assisted pipeline checks
are never conflated with unassisted detection recall benchmarks:
1. ``pipeline_and_security_regressions`` — unit, contract, export pixel verification,
   and deterministic mock-model pipeline/isolation gates (``gateway_leakage_bench.py``,
   ``pilot_e2e_bench.py``).
2. ``detection_quality_and_research_isolation`` — blinded unassisted rule/pack/OCR
   detection quality (``detection_quality_bench.py``, zero mock hints) and isolated
   SAAP benchmark schema/CLI verification (``evaluation.salmon_benchmark``,
   ``evaluation/algorithm_selection/test_saap.py``).

Supports ``--suite {all,ci-regression,detection}`` for targeted runs.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
REDACTOR_DIR = ROOT / "outputs" / "redactor"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite",
        default="all",
        choices=("all", "ci-regression", "detection"),
        help="Select 'ci-regression' (pipeline + mock isolation), 'detection' (unassisted quality + SAAP benchmark), or 'all'.",
    )
    args = parser.parse_args(argv)

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REDACTOR_DIR) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONUNBUFFERED"] = "1"

    ci_regression_steps: list[tuple[str, str, list[str]]] = []
    if shutil.which("node"):
        ci_regression_steps.append(("ci_regression", "node --check app.js", ["node", "--check", str(REDACTOR_DIR / "app.js")]))
    ci_regression_steps.extend([
        ("ci_regression", "verify.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify.py")]),
        ("ci_regression", "verify_spatial.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_spatial.py")]),
        ("ci_regression", "verify_dictionary.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_dictionary.py")]),
        ("ci_regression", "verify_indirect.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_indirect.py")]),
        ("ci_regression", "verify_variants.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_variants.py")]),
        ("ci_regression", "verify_photo_names.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_photo_names.py")]),
        ("ci_regression", "verify_pdf_export.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_pdf_export.py")]),
        ("ci_regression", "verify_evidence_contract.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_evidence_contract.py")]),
        ("ci_regression", "verify_saap_and_packs.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_saap_and_packs.py")]),
        ("ci_regression", "verify_alpha_workflow.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_alpha_workflow.py")]),
        ("ci_regression", "verify_security.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_security.py")]),
        ("ci_regression", "verify_hub.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_hub.py")]),
        ("ci_regression", "verify_foundry.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_foundry.py")]),
        ("ci_regression", "verify_gateway.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_gateway.py")]),
        ("ci_regression", "verify_financial_evidence.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_financial_evidence.py")]),
        ("ci_regression", "test_contract.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_contract.py")]),
        ("ci_regression", "test_company_match.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_company_match.py")]),
        ("ci_regression", "test_org_memory.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_org_memory.py")]),
        ("ci_regression", "test_dispatch.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_dispatch.py")]),
        ("ci_regression", "test_email_hyphens.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_email_hyphens.py")]),
        ("mock_pipeline_gate", "gateway_leakage_bench.py", [sys.executable, "-B", str(ROOT / "evaluation" / "gateway_leakage_bench.py")]),
        ("mock_pipeline_gate", "pilot_e2e_bench.py", [sys.executable, "-B", str(ROOT / "evaluation" / "pilot_e2e_bench.py")]),
    ])

    detection_steps: list[tuple[str, str, list[str]]] = [
        ("detection_unassisted", "detection_quality_bench.py", [sys.executable, "-B", str(ROOT / "evaluation" / "detection_quality_bench.py")]),
        ("saap_isolated_bench", "salmon_benchmark (unit)", [sys.executable, "-B", "-m", "unittest", "evaluation.salmon_benchmark.test_benchmark"]),
        ("saap_isolated_bench", "salmon_benchmark (CLI)", [sys.executable, "-B", "-m", "evaluation.salmon_benchmark", "report"]),
        ("saap_isolated_bench", "algorithm_selection (unit)", [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(ROOT / "evaluation" / "algorithm_selection"), "-p", "test_saap.py"]),
    ]

    steps: list[tuple[str, str, list[str]]] = []
    if args.suite in ("all", "ci-regression"):
        steps.extend(ci_regression_steps)
    if args.suite in ("all", "detection"):
        steps.extend(detection_steps)

    results: list[tuple[str, str, bool, float, int]] = []
    overall_ok = True
    print(f"=== Salmon CI Runner (suite={args.suite}, {len(steps)} checks) ===")
    for group, name, cmd in steps:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=str(ROOT), env=env)
        dt = time.perf_counter() - t0
        ok = proc.returncode == 0
        results.append((group, name, ok, dt, proc.returncode))
        status = "PASS" if ok else f"FAIL (rc={proc.returncode})"
        print(f"[{status}] [{group}] {name} ({dt:.2f}s)")
        if not ok:
            overall_ok = False

    print("\n=== Summary ===")
    total_t = sum(r[3] for r in results)
    for group, name, ok, dt, rc in results:
        print(f"  {'OK  ' if ok else 'FAIL'}  [{group:<20}]  {name:<28} {dt:6.2f}s  rc={rc}")
    print(f"Total time: {total_t:.2f}s · Passed: {sum(1 for r in results if r[2])}/{len(results)}")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
