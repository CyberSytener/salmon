"""Cross-platform privacy-safe self-diagnostics for Salmon (no PII, no user paths, no secrets)."""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import platform
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _check_python() -> dict[str, Any]:
    mods: dict[str, bool] = {}
    for name in ("pymupdf", "PIL", "numpy", "cv2", "cryptography"):
        try:
            importlib.import_module(name)
            mods[name] = True
        except Exception:
            mods[name] = False
    req_path = HERE / "requirements.txt"
    pinned = 0
    if req_path.is_file():
        pinned = sum(
            1 for ln in req_path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        )
    from portable_layout import PORTABLE
    core_ok = all(mods.values()) if PORTABLE else all(mods[k] for k in ("pymupdf", "PIL", "numpy", "cv2"))
    return {
        "ok": core_ok and pinned == 4,
        "version": platform.python_version(),
        "platform": sys.platform,
        "modules": mods,
        "requirementsPinnedCount": pinned,
    }


def _check_ocr() -> dict[str, Any]:
    try:
        import server as srv
        tess_dir = Path(srv.TESSDATA)
    except Exception:
        tess_dir = ROOT / "work" / "tessdata"
    exists = tess_dir.is_dir()
    langs = {
        lang: (tess_dir / f"{lang}.traineddata").is_file() if exists else False
        for lang in ("eng", "nor", "rus")
    }
    return {
        "ok": exists and all(langs.values()),
        "tessdataAvailable": exists,
        "languages": langs,
    }


def _check_packs() -> dict[str, Any]:
    try:
        import salmon_packs
        loaded = salmon_packs.load_builtin_packs()
        return {
            "ok": len(loaded) >= 3,
            "count": len(loaded),
            "selfTestsPassed": True,
            "packs": [
                {
                    "id": p["id"],
                    "version": p["version"],
                    "origin": p["origin"],
                    "license": p["license"],
                    "ruleCount": len(p["rules"]),
                }
                for p in loaded
            ],
        }
    except Exception as exc:
        return {"ok": False, "count": 0, "selfTestsPassed": False, "errorCode": type(exc).__name__}


def _check_security(hub_instance: Any = None) -> dict[str, Any]:
    if hub_instance is None:
        return {"ok": True, "hubInitialized": False}
    try:
        vault_status = hub_instance.vault.status()
        chain = hub_instance.gateway.verify_audit_chain()
        return {
            "ok": bool(chain.get("valid", False)),
            "hubInitialized": True,
            "vaultLocked": bool(vault_status.get("locked", False)),
            "egressMode": hub_instance.rbac.get_egress_mode(),
            "anonymousRole": hub_instance.rbac.get_anonymous_role(),
            "auditChainValid": bool(chain.get("valid", False)),
            "auditEntries": int(chain.get("entries", 0)),
        }
    except Exception as exc:
        return {"ok": False, "hubInitialized": True, "errorCode": type(exc).__name__}


def _check_saap_hooks() -> dict[str, Any]:
    try:
        import saap_hooks
        status = saap_hooks.REGISTRY.status()
        all_disabled = all(v["mode"] == "DISABLED" for v in status.values())
        return {
            "ok": all_disabled,
            "allExperimentalDisabled": all_disabled,
            "hooks": {k: {"mode": v["mode"], "errors": v["errors"]} for k, v in status.items()},
        }
    except Exception as exc:
        return {"ok": False, "allExperimentalDisabled": False, "errorCode": type(exc).__name__}


def _check_portable_manifest() -> dict[str, Any]:
    try:
        from portable_layout import APP_FILES
        missing_app = [name for name in APP_FILES if not (HERE / name).is_file()]
    except Exception as exc:
        return {"ok": False, "errorCode": type(exc).__name__}
    portable_packs = HERE / "packs"
    repo_packs = ROOT / "packs"
    packs_dir = portable_packs if portable_packs.is_dir() else repo_packs
    pack_files = sorted(p.name for p in packs_dir.glob("*.salmonpack.json")) if packs_dir.is_dir() else []
    return {
        "ok": not missing_app and len(pack_files) >= 3,
        "appFilesCount": len(APP_FILES),
        "missingAppFiles": missing_app,
        "packFiles": pack_files,
        "isPortableBundle": (HERE.parent / "portable.json").is_file(),
    }


def _check_optional_detectors() -> dict[str, Any]:
    try:
        import rizzo_detector
    except ModuleNotFoundError:
        return {
            "ok": True,
            "rizzoPii": {
                "detectorId": "model:rizzo-pii",
                "enabledByDefault": False,
                "packagedInPortable": False,
                "installed": False,
                "available": False,
                "loaded": False,
                "status": "NOT_PACKAGED",
                "containsPii": False,
            },
        }
    except Exception as exc:
        return {"ok": False, "errorCode": type(exc).__name__}

    st = rizzo_detector.diagnostic_status(verify_hashes=False)
    safe_default = st.get("enabledByDefault") is False and st.get("containsPii") is False
    return {
        "ok": safe_default,
        "rizzoPii": {"installed": True, **st},
    }


def run_diagnostics(hub_instance: Any = None) -> dict[str, Any]:
    """Run privacy-safe offline readiness diagnostics across Salmon subsystems."""
    py = _check_python()
    ocr = _check_ocr()
    packs = _check_packs()
    sec = _check_security(hub_instance=hub_instance)
    hooks = _check_saap_hooks()
    portable = _check_portable_manifest()
    opt_det = _check_optional_detectors()
    overall = all((py["ok"], ocr["ok"], packs["ok"], sec["ok"], hooks["ok"], portable["ok"], opt_det["ok"]))
    return {
        "ok": overall,
        "containsPii": False,
        "telemetryRemote": False,
        "python": py,
        "ocr": ocr,
        "packs": packs,
        "security": sec,
        "saapHooks": hooks,
        "portableManifest": portable,
        "optionalDetectors": opt_det,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Output structured JSON diagnostics")
    args = parser.parse_args()
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    report = run_diagnostics()
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Salmon Diagnostics — ok={report['ok']}")
        for key in ("python", "ocr", "packs", "security", "saapHooks", "portableManifest", "optionalDetectors"):
            print(f"  [{'OK' if report[key]['ok'] else 'WARN'}] {key}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
