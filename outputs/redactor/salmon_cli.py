"""Minimal offline CLI for Salmon core workflows (zero extra deps, zero PII in output).

Subcommands:
  diagnose         Run privacy-safe readiness diagnostics across Salmon subsystems.
  redact-pdf       Redact a PDF with built-in rules + optional Community Packs and pixel verification.
  gateway-prepare  Prepare an NDA-protected outbound JSON package without dispatching it.
  pilot-rehearsal  Run the reproducible 2-matter synthetic Norwegian accounting pilot.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

import pymupdf

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import diagnose
import hub
import pdf_verify
import perf_metrics
import salmon_packs
import server


def _cmd_diagnose(args: argparse.Namespace) -> int:
    report = diagnose.run_diagnostics()
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Salmon Diagnostics — ok={report['ok']}")
        for key in ("python", "ocr", "packs", "security", "saapHooks", "portableManifest"):
            print(f"  [{'OK' if report[key]['ok'] else 'WARN'}] {key}")
    return 0 if report["ok"] else 1


def _cmd_redact_pdf(args: argparse.Namespace) -> int:
    in_path = Path(args.input_pdf)
    out_path = Path(args.output_pdf)
    if not in_path.is_file():
        print(json.dumps({"ok": False, "error": "INPUT_NOT_FOUND"}))
        return 1
    data = in_path.read_bytes()
    if not data.startswith(b"%PDF-"):
        print(json.dumps({"ok": False, "error": "INPUT_NOT_PDF"}))
        return 1

    rec = perf_metrics.PerfRecorder("cli_redact_pdf")
    wanted_packs = [p.strip() for p in (args.packs or "").split(",") if p.strip()]
    active_packs = []
    if wanted_packs:
        builtins = salmon_packs.load_builtin_packs()
        by_id = {p["id"]: p for p in builtins}
        unknown = [pid for pid in wanted_packs if pid not in by_id]
        if unknown:
            print(json.dumps({"ok": False, "error": f"UNKNOWN_PACK:{','.join(unknown)}"}))
            return 1
        active_packs = [by_id[pid] for pid in wanted_packs]

    masks: list[dict[str, Any]] = []
    category_counts: Counter[str] = Counter()
    review_pending = 0
    ocr_failures = 0
    model_failures = 0
    rizzo_failures = 0
    use_rizzo = bool(getattr(args, "use_rizzo", False))
    ws_norm = str(args.workspace or "default").strip().lower() or "default"

    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        page_count = len(pdf)
        for pno, page in enumerate(pdf):
            words = page.get_text("words")
            ocr_used = bool(server.needs_ocr(page, words))
            with rec.stage("pdf_parsing"):
                lines, failed = server.page_lines(page, words=words)
            if failed:
                ocr_failures += 1
            with rec.stage("rule_detection"):
                findings, model_status = server.scan_page(
                    pno, lines, use_model=bool(args.use_model), raster_text=ocr_used, review_indirect=True,
                )
            if bool(args.use_model) and model_status != "ok":
                model_failures += 1

            page_findings: list[dict[str, Any]] = list(findings)
            seen = {(f.get("kind"), tuple(f.get("box") or ())) for f in page_findings}
            if active_packs:
                with rec.stage("pack_detection"):
                    for ph in salmon_packs.scan_lines_with_packs(lines, active_packs):
                        key = (ph["kind"], tuple(ph["box"]))
                        if key in seen:
                            continue
                        pack_item = {
                            "page": pno,
                            "box": ph["box"],
                            "kind": ph["kind"],
                            "label": server.LABELS.get(ph["kind"], ph["kind"]),
                            "text": ph["text"],
                            "source": ph["source"],
                            "reviewOnly": bool(ph.get("reviewOnly")),
                        }
                        ev = server.evidence_contract.adapt_pack_finding(
                            pack_item,
                            pack_id=ph["packId"],
                            pack_version=ph["packVersion"],
                            ocr_used=ocr_used,
                            workspace_id=ws_norm,
                            checksum_valid=ph.get("checksumValid"),
                        )
                        pack_item["evidence"] = ev.to_ui_meta()
                        page_findings.append(pack_item)
                        seen.add(key)

            if use_rizzo:
                with rec.stage("model_assisted"):
                    try:
                        import rizzo_detector as _rizzo
                    except ModuleNotFoundError:
                        rizzo_failures += 1
                    else:
                        rz_res = _rizzo.augment_pdf_findings(
                            pdf_bytes=data,
                            page_number=pno,
                            lines=lines,
                            baseline_findings=page_findings,
                            categories=server.TEXT_CATEGORIES,
                            labels_map=server.LABELS,
                            enabled=True,
                            ocr_used=ocr_used,
                            ocr_failed=failed,
                            workspace_id=ws_norm,
                        )
                        page_findings = rz_res.findings
                        if not rz_res.ok:
                            rizzo_failures += 1

            for f in page_findings:
                if f.get("reviewOnly") and not args.include_review:
                    review_pending += 1
                    continue
                masks.append({"page": pno, "box": list(f["box"])})
                category_counts[str(f.get("kind") or "other")] += 1

    block_reasons: list[str] = []
    if ocr_failures > 0:
        block_reasons.append("OCR_FAILURE")
    if model_failures > 0:
        block_reasons.append("MODEL_DEGRADED")
    if rizzo_failures > 0:
        block_reasons.append("RIZZO_DEGRADED")
    if review_pending > 0:
        block_reasons.append("UNRESOLVED_REVIEW")

    if block_reasons:
        snap = perf_metrics.PERF_TRACKER.record_run(rec)
        summary = {
            "ok": False,
            "error": block_reasons[0],
            "blockReasons": block_reasons,
            "containsPii": False,
            "workspaceId": ws_norm,
            "pages": page_count,
            "packsApplied": [p["id"] for p in active_packs],
            "masksExported": 0,
            "masksByCategory": dict(sorted(category_counts.items())),
            "reviewPendingCount": review_pending,
            "ocrFailures": ocr_failures,
            "modelFailures": model_failures,
            **({"rizzoFailures": rizzo_failures} if use_rizzo else {}),
            "verified": False,
            "stagesMs": snap["stagesMs"],
            "peakRssMiB": snap["peakRssMiB"],
        }
        if args.report:
            rp = Path(args.report)
            rp.parent.mkdir(parents=True, exist_ok=True)
            rp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 2

    with rec.stage("export"):
        redacted = server.export_pdf(data, masks)
    grouped: dict[int, list[tuple[Any, Any]]] = {}
    for m in masks:
        grouped.setdefault(int(m["page"]), []).append((tuple(m["box"]), None))
    with rec.stage("verification"):
        v_info = pdf_verify.verify_exported_pdf(redacted, page_count, grouped)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(redacted)
    snap = perf_metrics.PERF_TRACKER.record_run(rec)

    summary = {
        "ok": True,
        "containsPii": False,
        "workspaceId": ws_norm,
        "pages": page_count,
        "packsApplied": [p["id"] for p in active_packs],
        "masksExported": len(masks),
        "masksByCategory": dict(sorted(category_counts.items())),
        "reviewPendingCount": review_pending,
        "ocrFailures": ocr_failures,
        "modelFailures": model_failures,
        **({"rizzoFailures": rizzo_failures} if use_rizzo else {}),
        "verified": bool(v_info.get("ok")),
        "stagesMs": snap["stagesMs"],
        "peakRssMiB": snap["peakRssMiB"],
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def _cmd_gateway_prepare(args: argparse.Namespace) -> int:
    wanted_packs = [p.strip() for p in (args.packs or "").split(",") if p.strip()]
    ws_id = str(args.workspace or "default").strip().lower() or "default"
    policy = str(args.policy or "STRICT_NDA").strip().upper()
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(args.db) if args.db else Path(tmp) / "cli_hub.db"
        h = hub.KnowledgeHub(db_path)
        try:
            gw = h.gateway
            existing = {w["id"] for w in gw.list_workspaces()}
            if ws_id not in existing or wanted_packs:
                gw.create_or_update_workspace(
                    ws_id, ws_id,
                    policy_mode=policy,
                    enabled_packs=wanted_packs if wanted_packs else None,
                    actor="salmon-cli",
                )
            ingested = 0
            for item in (args.ingest or []):
                p = Path(item)
                if not p.is_file():
                    raise ValueError(f"INGEST_FILE_NOT_FOUND:{p.name}")
                h.ingest_bytes(p.name, p.read_bytes(), workspace_id=ws_id)
                ingested += 1
            principal = h.rbac.resolve_principal("")
            prep = gw.prepare_request(
                principal,
                str(args.question),
                workspace_id=ws_id,
                provider="mock",
                include_rag=ingested > 0 or bool(args.db),
                use_local_model=False,
            )
            chain = gw.verify_audit_chain()
            summary = {
                "ok": True,
                "containsPii": False,
                "requestId": prep["requestId"],
                "workspaceId": prep["workspaceId"],
                "decision": prep["decision"],
                "payloadSha256": prep["payloadSha256"],
                "maskedCount": prep["maskedCount"],
                "ingestedCount": ingested,
                "inspectionPassed": bool(prep["inspection"]["passed"]),
                "reasons": list(prep["inspection"].get("reasons") or []),
                "auditChainValid": bool(chain.get("valid")),
            }
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 0
        finally:
            h.conn.close()


def _cmd_pilot_rehearsal(args: argparse.Namespace) -> int:
    from portable_layout import PILOT
    pilot_dir = PILOT / "nda-pilot"
    if str(pilot_dir) not in sys.path:
        sys.path.insert(0, str(pilot_dir))
    import run_pilot_rehearsal  # type: ignore

    out_dir = Path(args.out) if args.out else None
    summary = run_pilot_rehearsal.run_rehearsal(output_dir=out_dir)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="salmon_cli", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_diag = sub.add_parser("diagnose", help="Run offline readiness diagnostics")
    p_diag.add_argument("--json", action="store_true", help="Print JSON output")
    p_diag.set_defaults(func=_cmd_diagnose)

    p_red = sub.add_parser("redact-pdf", help="Redact PDF with pixel verification (zero-PII report)")
    p_red.add_argument("input_pdf")
    p_red.add_argument("output_pdf")
    p_red.add_argument("--workspace", default="default")
    p_red.add_argument("--packs", default="", help="Comma-separated Community Pack IDs")
    p_red.add_argument("--use-model", action="store_true")
    p_red.add_argument("--use-rizzo", action="store_true", help="Enable optional local Rizzo-PII candidate detector (REVIEW-only)")
    p_red.add_argument("--include-review", action="store_true", help="Also mask reviewOnly suggestions")
    p_red.add_argument("--report", default="", help="Optional path for zero-PII JSON summary")
    p_red.set_defaults(func=_cmd_redact_pdf)

    p_gw = sub.add_parser("gateway-prepare", help="Prepare an NDA-protected outbound package (no dispatch)")
    p_gw.add_argument("--workspace", required=True)
    p_gw.add_argument("--question", required=True)
    p_gw.add_argument("--db", default="", help="Optional SQLite Hub path (defaults to temp DB)")
    p_gw.add_argument("--packs", default="", help="Comma-separated Community Pack IDs")
    p_gw.add_argument("--policy", default="STRICT_NDA", choices=["STRICT_NDA", "STANDARD_PII", "LOCAL_ONLY"])
    p_gw.add_argument("--ingest", action="append", default=[], help="Optional local file to ingest into workspace")
    p_gw.set_defaults(func=_cmd_gateway_prepare)

    p_pil = sub.add_parser("pilot-rehearsal", help="Run synthetic 2-matter Norwegian accounting pilot")
    p_pil.add_argument("--out", default="", help="Optional output directory for redacted PDF and summary")
    p_pil.set_defaults(func=_cmd_pilot_rehearsal)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
