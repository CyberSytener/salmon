"""Dependency and license audit inventory for Salmon (pending owner sign-off).

Inspects requirements.txt, package_windows.py, setup_runtime.py, THIRD_PARTY.txt,
docs/portable-build/licenses/*, salmon-4b.json, and packs/*.salmonpack.json.
Does NOT create or modify any LICENSE file.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REDACTOR = ROOT / "outputs" / "redactor"
PACKS_DIR = ROOT / "packs"
LICENSES_DIR = ROOT / "docs" / "portable-build" / "licenses"
THIRD_PARTY = ROOT / "docs" / "portable-build" / "THIRD_PARTY.txt"

KNOWN_LICENSES: dict[str, dict[str, Any]] = {
    "PyMuPDF": {
        "license": "AGPL-3.0-or-Commercial",
        "category": "copyleft_strong",
        "bundled": True,
        "notes": "Dual-licensed AGPL-3.0 / commercial (Artifex). Determines core license options.",
    },
    "Pillow": {
        "license": "MIT-CMU",
        "category": "permissive",
        "bundled": True,
        "notes": "Permissive image library.",
    },
    "numpy": {
        "license": "BSD-3-Clause",
        "category": "permissive",
        "bundled": True,
        "notes": "Permissive numerical library.",
    },
    "opencv-python": {
        "license": "Apache-2.0",
        "category": "permissive",
        "bundled": True,
        "notes": "Permissive CV library (check wheels for bundled FFmpeg/GTK notices).",
    },
    "cryptography": {
        "license": "Apache-2.0 OR BSD-3-Clause",
        "category": "permissive",
        "bundled": False,
        "notes": "Optional/Hub & Gateway mode (AES-256-GCM, PBKDF2, Ed25519 pack signing).",
    },
    "onnxruntime": {
        "license": "MIT",
        "category": "permissive",
        "bundled": False,
        "notes": "Optional local ONNX runtime for auxiliary detectors.",
    },
    "rapidfuzz": {
        "license": "MIT",
        "category": "permissive",
        "bundled": False,
        "notes": "Optional fuzzy matching helper in Hub/Gateway entity matching.",
    },
    "llama.cpp": {
        "license": "MIT",
        "category": "permissive",
        "bundled": True,
        "notes": "Local LLM server binary (b13146 Vulkan).",
    },
    "Qwen3-4B / Salmon LoRA v4": {
        "license": "Apache-2.0",
        "category": "permissive",
        "bundled": True,
        "notes": "Base Qwen/Qwen3-4B (Apache-2.0) + local PEFT LoRA adapter.",
    },
    "Tesseract-tessdata_fast": {
        "license": "Apache-2.0",
        "category": "permissive",
        "bundled": True,
        "notes": "eng, nor, rus traineddata files.",
    },
    "YuNet": {
        "license": "MIT",
        "category": "permissive",
        "bundled": True,
        "notes": "Face detection ONNX model (opencv_zoo).",
    },
    "YOLOX-tiny plate detector": {
        "license": "Apache-2.0",
        "category": "permissive",
        "bundled": True,
        "notes": "Attribution file docs/portable-build/licenses/YOLOX-tiny-attribution.md.",
    },
    "FFmpeg Essentials": {
        "license": "GPL-3.0 / LGPL-2.1+ (build-dependent)",
        "category": "copyleft_binary",
        "bundled": True,
        "notes": "External CLI binary; check -buildconf and ship FFmpeg-LICENSE + FFmpeg-README.txt.",
    },
    "Python 3.12.10 embeddable": {
        "license": "PSF-2.0",
        "category": "permissive",
        "bundled": True,
        "notes": "Windows portable runtime.",
    },
    "Microsoft VC++ Redistributable (app-local)": {
        "license": "Proprietary-Redistributable",
        "category": "redistributable",
        "bundled": True,
        "notes": "msvcp140.dll, vcruntime140.dll, vcruntime140_1.dll per Microsoft redist terms.",
    },
}


def parse_requirements() -> list[dict[str, str]]:
    req_path = REDACTOR / "requirements.txt"
    items: list[dict[str, str]] = []
    for raw in req_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "==" in line:
            name, ver = line.split("==", 1)
        else:
            name, ver = line, ""
        meta = KNOWN_LICENSES.get(name.strip(), {})
        items.append({
            "name": name.strip(),
            "version": ver.strip(),
            "license": meta.get("license", "UNKNOWN"),
            "category": meta.get("category", "unknown"),
        })
    return items


def audit_packs() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not PACKS_DIR.is_dir():
        return out
    for pf in sorted(PACKS_DIR.glob("*.salmonpack.json")):
        data = json.loads(pf.read_text(encoding="utf-8"))
        out.append({
            "file": pf.relative_to(ROOT).as_posix(),
            "id": data.get("id", ""),
            "version": data.get("version", ""),
            "license": data.get("license", ""),
            "origin": data.get("origin", ""),
        })
    return out


def build_report() -> dict[str, Any]:
    reqs = parse_requirements()
    packs = audit_packs()
    license_files = sorted(p.name for p in LICENSES_DIR.iterdir() if p.is_file()) if LICENSES_DIR.is_dir() else []
    model_pin = json.loads((REDACTOR / "salmon-4b.json").read_text(encoding="utf-8"))

    # Read APP_FILES safely via AST-free import? Just parse tuple via compile/import from REDACTOR.
    sys.path.insert(0, str(REDACTOR))
    try:
        import package_windows  # type: ignore
        app_files = list(package_windows.APP_FILES)
        resource_files = list(package_windows.RESOURCE_FILES)
    finally:
        if sys.path and sys.path[0] == str(REDACTOR):
            sys.path.pop(0)

    missing_app_files = [f for f in app_files if not (REDACTOR / f).is_file()]
    root_license_exists = (ROOT / "LICENSE").exists()
    packs_license_exists = (PACKS_DIR / "LICENSE").exists()

    return {
        "status": "PENDING_OWNER_APPROVAL",
        "rootLicensePresent": root_license_exists,
        "packsLicensePresent": packs_license_exists,
        "requirementsPinned": reqs,
        "optionalHubGatewayDeps": [
            {"name": k, **KNOWN_LICENSES[k]}
            for k in ("cryptography", "onnxruntime", "rapidfuzz")
        ],
        "bundledComponents": [
            {"name": k, **v}
            for k, v in KNOWN_LICENSES.items()
            if k not in ("PyMuPDF", "Pillow", "numpy", "opencv-python", "cryptography", "onnxruntime", "rapidfuzz")
        ],
        "portableAppFilesCount": len(app_files),
        "missingAppFiles": missing_app_files,
        "portableResourceFiles": resource_files,
        "thirdPartyNoticePresent": THIRD_PARTY.is_file(),
        "licenseNoticeFiles": license_files,
        "modelFile": model_pin.get("file", ""),
        "packs": packs,
    }


def check_report(report: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    if len(report["requirementsPinned"]) != 4:
        issues.append(f"Expected 4 pinned packages in requirements.txt, got {len(report['requirementsPinned'])}")
    for item in report["requirementsPinned"]:
        if item["license"] == "UNKNOWN":
            issues.append(f"Undocumented license for requirement: {item['name']}")
    if report["missingAppFiles"]:
        issues.append(f"Missing APP_FILES: {report['missingAppFiles']}")
    if not report["thirdPartyNoticePresent"]:
        issues.append("Missing docs/portable-build/THIRD_PARTY.txt")
    for p in report["packs"]:
        if p["license"] != "PENDING_DEPENDENCY_AUDIT":
            issues.append(f"Pack {p['id']} license changed unexpectedly before owner approval: {p['license']}")
    if report["rootLicensePresent"]:
        issues.append("Root LICENSE exists before owner approval of dependency audit")
    if report["packsLicensePresent"]:
        issues.append("packs/LICENSE exists before owner approval of dependency audit")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print full structured audit report as JSON")
    parser.add_argument("--check", action="store_true", help="Fail non-zero on audit gaps or premature LICENSE files")
    args = parser.parse_args()

    report = build_report()
    issues = check_report(report)
    if args.json:
        print(json.dumps({**report, "issues": issues, "ok": not issues}, indent=2, ensure_ascii=False))
    else:
        print(f"Salmon Dependency & License Audit — status={report['status']}")
        print(f"  requirements.txt pinned: {len(report['requirementsPinned'])}")
        print(f"  portable APP_FILES: {report['portableAppFilesCount']} (missing={len(report['missingAppFiles'])})")
        print(f"  license notice files: {len(report['licenseNoticeFiles'])}")
        print(f"  packs audited: {len(report['packs'])}")
        print(f"  root LICENSE present: {report['rootLicensePresent']} | packs/LICENSE present: {report['packsLicensePresent']}")
        if issues:
            print("  ISSUES:")
            for iss in issues:
                print(f"    - {iss}")
        else:
            print("  OK: inventory complete, no unapproved LICENSE committed.")
    return 1 if (args.check and issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())
