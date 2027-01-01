"""Dependency and license audit inventory for Salmon (pending owner sign-off).

Inspects outputs/redactor/requirements.txt, evaluation/requirements-ci.txt,
package_windows.py, setup_runtime.py, THIRD_PARTY.txt,
docs/portable-build/licenses/*, salmon-4b.json, and packs/*.salmonpack.json.
Verifies wheel license metadata against pinned versions when installed.
Does NOT create or modify any LICENSE file.
"""

from __future__ import annotations

import argparse
import importlib.metadata as importlib_metadata
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REDACTOR = ROOT / "outputs" / "redactor"
CI_REQ_PATH = ROOT / "evaluation" / "requirements-ci.txt"
PACKS_DIR = ROOT / "packs"
LICENSES_DIR = ROOT / "docs" / "portable-build" / "licenses"
THIRD_PARTY = ROOT / "docs" / "portable-build" / "THIRD_PARTY.txt"

PYTHON_PACKAGE_KEYS = (
    "PyMuPDF",
    "Pillow",
    "numpy",
    "opencv-python",
    "opencv-python-headless",
    "cryptography",
    "cffi",
    "pycparser",
    "onnxruntime",
    "rapidfuzz",
    "jsonschema",
    "psutil",
)

KNOWN_LICENSES: dict[str, dict[str, Any]] = {
    "PyMuPDF": {
        "license": "AGPL-3.0-or-Commercial",
        "category": "copyleft_strong",
        "bundled": True,
        "expectedTokens": ("affero", "agpl"),
        "notes": "Dual-licensed AGPL-3.0 / commercial (Artifex). Determines core license options.",
    },
    "Pillow": {
        "license": "MIT-CMU",
        "category": "permissive",
        "bundled": True,
        "expectedTokens": ("mit-cmu", "cmu", "hpnd"),
        "notes": "Permissive image library.",
    },
    "numpy": {
        "license": "BSD-3-Clause",
        "category": "permissive",
        "bundled": True,
        "expectedTokens": ("bsd-3-clause", "bsd"),
        "notes": "Permissive numerical library.",
    },
    "opencv-python": {
        "license": "Apache-2.0",
        "category": "permissive",
        "bundled": True,
        "expectedTokens": ("apache",),
        "notes": "Permissive CV library (check wheels for bundled FFmpeg/GTK notices).",
    },
    "opencv-python-headless": {
        "license": "Apache-2.0",
        "category": "permissive",
        "bundled": False,
        "expectedTokens": ("apache",),
        "notes": "Headless OpenCV wheel used in Linux CI runners without X11/GUI libraries.",
    },
    "cryptography": {
        "license": "Apache-2.0 OR BSD-3-Clause",
        "category": "permissive",
        "bundled": True,
        "expectedTokens": ("apache-2.0", "bsd-3-clause"),
        "notes": "Bundled in Windows portable runtime for Hub/Gateway (AES-256-GCM, PBKDF2, Ed25519 pack signing).",
    },
    "cffi": {
        "license": "MIT-0",
        "category": "permissive",
        "bundled": True,
        "expectedTokens": ("mit-0", "mit"),
        "notes": "Pinned CPython runtime wheel required by cryptography==50.0.2 in package_windows.py.",
    },
    "pycparser": {
        "license": "BSD-3-Clause",
        "category": "permissive",
        "bundled": True,
        "expectedTokens": ("bsd-3-clause", "bsd"),
        "notes": "Pinned pure-Python C parser wheel required by cffi==2.1.1 in package_windows.py.",
    },
    "onnxruntime": {
        "license": "MIT",
        "category": "permissive",
        "bundled": False,
        "expectedTokens": ("mit",),
        "notes": "Optional local ONNX runtime for auxiliary detectors.",
    },
    "rapidfuzz": {
        "license": "MIT",
        "category": "permissive",
        "bundled": False,
        "expectedTokens": ("mit",),
        "notes": "Optional fuzzy matching helper in Hub/Gateway entity matching.",
    },
    "jsonschema": {
        "license": "MIT",
        "category": "permissive",
        "bundled": False,
        "expectedTokens": ("mit",),
        "notes": "CI and benchmark JSON Schema validator (evaluation/salmon_benchmark).",
    },
    "psutil": {
        "license": "BSD-3-Clause",
        "category": "permissive",
        "bundled": False,
        "expectedTokens": ("bsd-3-clause", "bsd"),
        "notes": "CI and SAAP benchmark process memory and CPU telemetry helper.",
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


def _inspect_installed_metadata(pkg_name: str, expected_tokens: tuple[str, ...]) -> dict[str, Any]:
    """Read installed wheel metadata (Version, License-Expression, License, Classifiers)."""
    try:
        meta = importlib_metadata.metadata(pkg_name)
    except importlib_metadata.PackageNotFoundError:
        return {
            "installed": False,
            "installedVersion": None,
            "wheelLicense": None,
            "metadataVerified": None,
        }
    installed_ver = (meta.get("Version") or "").strip()
    lic_expr = (meta.get("License-Expression") or "").strip()
    lic_raw = (meta.get("License") or "").strip()
    classifiers = [c for c in (meta.get_all("Classifier") or []) if "License ::" in c]
    combined = " | ".join(p for p in [lic_expr, lic_raw, *classifiers] if p)
    combined_low = combined.lower()
    verified = bool(expected_tokens) and any(tok in combined_low for tok in expected_tokens)
    return {
        "installed": True,
        "installedVersion": installed_ver,
        "wheelLicense": lic_expr or lic_raw or (classifiers[0] if classifiers else ""),
        "metadataVerified": verified,
    }


def _parse_requirements_file(req_path: Path, *, verify_installed: bool = False) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not req_path.is_file():
        return items
    for raw in req_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "==" in line:
            name, ver = line.split("==", 1)
            pinned = True
        else:
            name, ver = line, ""
            pinned = False
        clean_name = name.strip()
        clean_ver = ver.strip()
        meta = KNOWN_LICENSES.get(clean_name, {})
        entry: dict[str, Any] = {
            "name": clean_name,
            "version": clean_ver,
            "pinnedExact": pinned and bool(clean_ver),
            "license": meta.get("license", "UNKNOWN"),
            "category": meta.get("category", "unknown"),
        }
        if verify_installed:
            entry.update(_inspect_installed_metadata(clean_name, tuple(meta.get("expectedTokens") or ())))
        items.append(entry)
    return items


def parse_requirements() -> list[dict[str, Any]]:
    return _parse_requirements_file(REDACTOR / "requirements.txt", verify_installed=False)


def parse_ci_requirements() -> list[dict[str, Any]]:
    return _parse_requirements_file(CI_REQ_PATH, verify_installed=True)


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
    ci_reqs = parse_ci_requirements()
    packs = audit_packs()
    license_files = sorted(p.name for p in LICENSES_DIR.iterdir() if p.is_file()) if LICENSES_DIR.is_dir() else []
    model_pin = json.loads((REDACTOR / "salmon-4b.json").read_text(encoding="utf-8"))

    sys.path.insert(0, str(REDACTOR))
    try:
        import package_windows  # type: ignore
        app_files = list(package_windows.APP_FILES)
        resource_files = list(package_windows.RESOURCE_FILES)
        raw_portable_pins = list(getattr(package_windows, "PORTABLE_EXTRA_PINS", ()))
    finally:
        if sys.path and sys.path[0] == str(REDACTOR):
            sys.path.pop(0)

    portable_extra_pins: list[dict[str, Any]] = []
    for raw in raw_portable_pins:
        if "==" in raw:
            pname, pver = raw.split("==", 1)
            pinned = True
        else:
            pname, pver = raw, ""
            pinned = False
        clean_name, clean_ver = pname.strip(), pver.strip()
        meta = KNOWN_LICENSES.get(clean_name, {})
        entry: dict[str, Any] = {
            "name": clean_name,
            "version": clean_ver,
            "pinnedExact": pinned and bool(clean_ver),
            "license": meta.get("license", "UNKNOWN"),
            "category": meta.get("category", "unknown"),
        }
        entry.update(_inspect_installed_metadata(clean_name, tuple(meta.get("expectedTokens") or ())))
        portable_extra_pins.append(entry)

    missing_app_files = [f for f in app_files if not (REDACTOR / f).is_file()]
    root_license_exists = (ROOT / "LICENSE").exists()
    packs_license_exists = (PACKS_DIR / "LICENSE").exists()

    return {
        "status": "PENDING_OWNER_APPROVAL",
        "rootLicensePresent": root_license_exists,
        "packsLicensePresent": packs_license_exists,
        "requirementsPinned": reqs,
        "portableRuntimeExtraPins": portable_extra_pins,
        "ciRequirementsPinned": ci_reqs,
        "optionalHubGatewayDeps": [
            {"name": k, **{ kk: vv for kk, vv in KNOWN_LICENSES[k].items() if kk != "expectedTokens" }}
            for k in ("cryptography", "cffi", "pycparser", "onnxruntime", "rapidfuzz")
        ],
        "ciAndBenchmarkDeps": [
            {"name": k, **{ kk: vv for kk, vv in KNOWN_LICENSES[k].items() if kk != "expectedTokens" }}
            for k in ("opencv-python-headless", "jsonschema", "psutil")
        ],
        "bundledComponents": [
            {"name": k, **{ kk: vv for kk, vv in v.items() if kk != "expectedTokens" }}
            for k, v in KNOWN_LICENSES.items()
            if k not in PYTHON_PACKAGE_KEYS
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
    core_versions: dict[str, str] = {}
    for item in report["requirementsPinned"]:
        if not item.get("pinnedExact"):
            issues.append(f"Unpinned package in requirements.txt: {item['name']}")
        if item["license"] == "UNKNOWN":
            issues.append(f"Undocumented license for requirement: {item['name']}")
        core_versions[item["name"]] = item["version"]

    portable_extra = report.get("portableRuntimeExtraPins") or []
    portable_by_name = {item["name"]: item for item in portable_extra}
    for req_portable in ("cryptography", "cffi", "pycparser"):
        if req_portable not in portable_by_name:
            issues.append(f"Missing pinned portable runtime wheel in package_windows.py: {req_portable}")
    for item in portable_extra:
        name = item["name"]
        if not item.get("pinnedExact"):
            issues.append(f"Unpinned portable runtime wheel in package_windows.py: {name}")
        if item["license"] == "UNKNOWN":
            issues.append(f"Undocumented license for portable runtime wheel: {name}")
        if item.get("installed"):
            if item.get("installedVersion") != item["version"]:
                issues.append(
                    f"Installed version mismatch for portable wheel {name}: "
                    f"installed={item.get('installedVersion')} != pinned={item['version']}"
                )
            if not item.get("metadataVerified"):
                issues.append(
                    f"Installed wheel license metadata mismatch for {name}=={item['version']}: "
                    f"expected={item['license']}, wheel={item.get('wheelLicense')!r}"
                )

    ci_items = report.get("ciRequirementsPinned") or []
    if not ci_items:
        issues.append("Missing or empty evaluation/requirements-ci.txt")
    ci_by_name = {item["name"]: item for item in ci_items}
    for required_ci_pkg in ("jsonschema", "psutil", "opencv-python-headless", "cryptography", "onnxruntime", "rapidfuzz"):
        if required_ci_pkg not in ci_by_name:
            issues.append(f"Missing expected CI package in evaluation/requirements-ci.txt: {required_ci_pkg}")

    for item in ci_items:
        name = item["name"]
        if not item.get("pinnedExact"):
            issues.append(f"Unpinned CI dependency in evaluation/requirements-ci.txt: {name}")
        if item["license"] == "UNKNOWN":
            issues.append(f"Undocumented license for CI dependency: {name}")
        # Ensure core and portable versions in CI match requirements.txt / package_windows.py
        sync_target = "opencv-python" if name == "opencv-python-headless" else name
        if sync_target in core_versions and item["version"] != core_versions[sync_target]:
            issues.append(
                f"Version drift between requirements-ci.txt ({name}=={item['version']}) "
                f"and requirements.txt ({sync_target}=={core_versions[sync_target]})"
            )
        if name in portable_by_name and item["version"] != portable_by_name[name]["version"]:
            issues.append(
                f"Version drift between requirements-ci.txt ({name}=={item['version']}) "
                f"and package_windows.py ({name}=={portable_by_name[name]['version']})"
            )
        if item.get("installed"):
            if item.get("installedVersion") != item["version"]:
                issues.append(
                    f"Installed version mismatch for CI dependency {name}: "
                    f"installed={item.get('installedVersion')} != pinned={item['version']}"
                )
            if not item.get("metadataVerified"):
                issues.append(
                    f"Installed wheel license metadata mismatch for {name}=={item['version']}: "
                    f"expected={item['license']}, wheel={item.get('wheelLicense')!r}"
                )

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
        verified_n = sum(1 for item in report["ciRequirementsPinned"] if item.get("metadataVerified") is True)
        print(f"Salmon Dependency & License Audit — status={report['status']}")
        print(f"  requirements.txt pinned: {len(report['requirementsPinned'])}")
        print(f"  requirements-ci.txt pinned: {len(report['ciRequirementsPinned'])} (wheel metadata verified: {verified_n})")
        print(f"  portable APP_FILES: {report['portableAppFilesCount']} (missing={len(report['missingAppFiles'])})")
        print(f"  license notice files: {len(report['licenseNoticeFiles'])}")
        print(f"  packs audited: {len(report['packs'])}")
        print(f"  root LICENSE present: {report['rootLicensePresent']} | packs/LICENSE present: {report['packsLicensePresent']}")
        if issues:
            print("  ISSUES:")
            for iss in issues:
                print(f"    - {iss}")
        else:
            print("  OK: runtime + CI dependency inventory complete, no unapproved LICENSE committed.")
    return 1 if (args.check and issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())
