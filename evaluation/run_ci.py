"""SAL-022: Unified CI runner for Salmon Private Context Engine & NDA AI Privacy Gateway."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
REDACTOR_DIR = ROOT / "outputs" / "redactor"


def main() -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REDACTOR_DIR) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONUNBUFFERED"] = "1"

    steps: list[tuple[str, list[str]]] = []
    if shutil.which("node"):
        steps.append(("node --check app.js", ["node", "--check", str(REDACTOR_DIR / "app.js")]))
    steps.extend([
        ("verify.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify.py")]),
        ("verify_dictionary.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_dictionary.py")]),
        ("verify_indirect.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_indirect.py")]),
        ("verify_variants.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_variants.py")]),
        ("verify_photo_names.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_photo_names.py")]),
        ("verify_pdf_export.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_pdf_export.py")]),
        ("verify_evidence_contract.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_evidence_contract.py")]),
        ("verify_saap_and_packs.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_saap_and_packs.py")]),
        ("verify_alpha_workflow.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_alpha_workflow.py")]),
        ("verify_security.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_security.py")]),
        ("verify_hub.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_hub.py")]),
        ("verify_foundry.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_foundry.py")]),
        ("verify_gateway.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_gateway.py")]),
        ("test_contract.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_contract.py")]),
        ("test_company_match.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_company_match.py")]),
        ("test_org_memory.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_org_memory.py")]),
        ("test_dispatch.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_dispatch.py")]),
        ("test_email_hyphens.py", [sys.executable, "-B", str(ROOT / "evaluation" / "test_email_hyphens.py")]),
        ("gateway_leakage_bench.py", [sys.executable, "-B", str(ROOT / "evaluation" / "gateway_leakage_bench.py")]),
        ("pilot_e2e_bench.py", [sys.executable, "-B", str(ROOT / "evaluation" / "pilot_e2e_bench.py")]),
    ])
    win_arial = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf"
    if win_arial.exists():
        steps.append(("verify_spatial.py", [sys.executable, "-B", str(REDACTOR_DIR / "verify_spatial.py")]))

    results: list[tuple[str, bool, float, int]] = []
    overall_ok = True
    print(f"=== Salmon CI Runner ({len(steps)} checks) ===")
    for name, cmd in steps:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=str(ROOT), env=env)
        dt = time.perf_counter() - t0
        ok = proc.returncode == 0
        results.append((name, ok, dt, proc.returncode))
        status = "PASS" if ok else f"FAIL (rc={proc.returncode})"
        print(f"[{status}] {name} ({dt:.2f}s)")
        if not ok:
            overall_ok = False

    print("\n=== Summary ===")
    total_t = sum(r[2] for r in results)
    for name, ok, dt, rc in results:
        print(f"  {'OK  ' if ok else 'FAIL'}  {name:<26} {dt:6.2f}s  rc={rc}")
    print(f"Total time: {total_t:.2f}s · Passed: {sum(1 for r in results if r[1])}/{len(results)}")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
