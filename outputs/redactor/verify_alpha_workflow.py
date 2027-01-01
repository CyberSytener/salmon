"""End-to-end verification suite for Public Alpha workflow (D -> A-B -> E -> C).

Covers:
1. Dependency license audit (--check) and absence of unapproved LICENSE files.
2. Offline diagnostics (diagnose.py + GET /api/diagnostics) with zero PII and all 5 SAAP hooks DISABLED.
3. End-to-end Community Packs in NDAGateway and HTTP API (enabledPacks, isException, different-people, /api/scan packIds).
4. Mandatory protection non-weakening proof when all Community Packs are disabled (enabledPacks=[]).
5. Full 2-matter synthetic Norwegian accounting pilot offline (socket.socket.connect blocked).
6. Minimal CLI subcommands: diagnose, redact-pdf, gateway-prepare, pilot-rehearsal (zero PII in JSON output).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.request

import pymupdf

REDACTOR = Path(__file__).resolve().parent
ROOT = REDACTOR.parents[1]
from portable_layout import PILOT
PILOT_DIR = PILOT / "nda-pilot"

if str(REDACTOR) not in sys.path:
    sys.path.insert(0, str(REDACTOR))
if str(PILOT_DIR) not in sys.path:
    sys.path.insert(0, str(PILOT_DIR))

import diagnose
import hub
import pdf_verify
import run_pilot_rehearsal
import saap_hooks
import server


def test_license_audit_and_diagnostics() -> None:
    proc = subprocess.run(
        [sys.executable, "-B", str(ROOT / "tools" / "license_audit.py"), "--check", "--json"],
        cwd=str(ROOT), capture_output=True, text=True, check=True,
    )
    audit = json.loads(proc.stdout)
    assert audit["ok"] is True
    assert audit["rootLicensePresent"] is False
    assert audit["packsLicensePresent"] is False
    assert len(audit["requirementsPinned"]) == 4
    ci_by_name = {item["name"]: item for item in audit["ciRequirementsPinned"]}
    assert len(ci_by_name) == 11
    assert ci_by_name["jsonschema"]["license"] == "MIT" and ci_by_name["jsonschema"]["metadataVerified"] is True
    assert ci_by_name["psutil"]["license"] == "BSD-3-Clause" and ci_by_name["psutil"]["metadataVerified"] is True
    assert ci_by_name["cffi"]["license"] == "MIT-0" and ci_by_name["cffi"]["metadataVerified"] is True
    assert ci_by_name["pycparser"]["license"] == "BSD-3-Clause" and ci_by_name["pycparser"]["metadataVerified"] is True

    diag = diagnose.run_diagnostics()
    assert diag["ok"] is True
    assert diag["containsPii"] is False
    assert diag["telemetryRemote"] is False
    assert diag["saapHooks"]["allExperimentalDisabled"] is True
    assert all(v["mode"] == "DISABLED" for v in saap_hooks.REGISTRY.status().values())
    assert diag["portableManifest"]["missingAppFiles"] == []


def test_gateway_packs_api_and_non_weakening() -> None:
    fx = run_pilot_rehearsal._build_fixtures()
    rich_payload = (
        f"Customer: Fjord Bygg AS, Договор №ДГ-2026-55, "
        f"Fødselsnummer: {fx['fnr_a']}, Org.nr: 923 609 016, "
        f"KID: 12345678903, Kontonummer: 1234 56 78903, Kundenummer: 48291, "
        f"IBAN: NO93 8601 1117 947, Card: 4532 0151 1283 0366, "
        f"SNILS: 112-233-445 95, ИНН: 7707083893, "
        f"Email: secret@fjordbygg.invalid, Phone: +47 901 23 456, "
        f"API_KEY=sk-live-1234567890abcdef, Prosjekt Nordlys\n"
        f"Role: Director\nAge: 46\nDepartment: Finance"
    )
    with tempfile.TemporaryDirectory() as tmp:
        h = hub.KnowledgeHub(Path(tmp) / "alpha_gw.db")
        try:
            gw = h.gateway
            principal = h.rbac.resolve_principal("")

            # A. With all 3 Community Packs enabled
            ws_on = gw.create_or_update_workspace(
                "alpha-packs", "Alpha Packs",
                policy_mode="STRICT_NDA", mask_orgs=True, mask_contracts=True,
                require_approval=False, allowed_providers=["local", "mock"],
                enabled_packs=["no-accounting", "eu-gdpr-core", "legal-nda-core"],
            )
            assert ws_on["enabledPacks"] == ["eu-gdpr-core", "legal-nda-core", "no-accounting"]
            gw.add_custom_term("alpha-packs", "Prosjekt Nordlys", kind="nda")
            prep_on = gw.prepare_request(
                principal, rich_payload, workspace_id="alpha-packs",
                provider="mock", include_rag=False, use_local_model=False,
            )
            assert prep_on["inspection"]["passed"] is True
            assert prep_on["decision"] == "REVIEW"
            assert "pack_review_required" in prep_on["inspection"]["inspectorNotes"]
            on_json = json.dumps(prep_on["outboundPayload"], ensure_ascii=False)
            for secret in (
                fx["fnr_a"], "12345678903", "1234 56 78903", "NO93 8601 1117 947",
                "4532 0151 1283 0366", "112-233-445 95", "7707083893",
                "secret@fjordbygg.invalid", "sk-live-1234567890abcdef", "Prosjekt Nordlys",
            ):
                assert secret not in on_json, f"Leak with packs ON: {secret[:6]}"

            # B. Disable ALL packs — mandatory protection MUST remain 100% enforced!
            ws_off = gw.create_or_update_workspace(
                "alpha-packs", "Alpha Packs",
                policy_mode="STRICT_NDA", mask_orgs=True, mask_contracts=True,
                require_approval=False, allowed_providers=["local", "mock"],
                enabled_packs=[],
            )
            assert ws_off["enabledPacks"] == []
            assert ws_off["policyVersion"] == ws_on["policyVersion"] + 1
            prep_off = gw.prepare_request(
                principal, rich_payload, workspace_id="alpha-packs",
                provider="mock", include_rag=False, use_local_model=False,
            )
            assert prep_off["inspection"]["passed"] is True
            assert prep_off["decision"] == "REVIEW"
            assert "indirect_quasi_identifier_review" in prep_off["inspection"]["inspectorNotes"]
            off_json = json.dumps(prep_off["outboundPayload"], ensure_ascii=False)
            for mandatory_secret in (
                fx["fnr_a"], "NO93 8601 1117 947", "4532 0151 1283 0366",
                "112-233-445 95", "7707083893", "secret@fjordbygg.invalid",
                "sk-live-1234567890abcdef", "Prosjekt Nordlys", "ДГ-2026-55",
            ):
                assert mandatory_secret not in off_json, f"Mandatory leak with packs OFF: {mandatory_secret[:6]}"

            # 2nd-pass leak DENY still catches unmasked secret when packs are OFF
            insp = gw._inspect_serialized_payload(
                json.dumps({"text": "Leak test: secret@fjordbygg.invalid and NO93 8601 1117 947"}),
                {}, ws_off,
            )
            assert insp["passed"] is False and insp["leakCount"] >= 2

            # 2nd-pass leak DENY ALSO catches unmasked pack checksum (KID) when packs are ON
            insp_kid = gw._inspect_serialized_payload(
                json.dumps({"text": "Faktura KID: 12345678903"}),
                {}, ws_on,
            )
            assert insp_kid["passed"] is False
            assert any("no_kid" in l["reason"] for l in insp_kid["leaks"])
            # C. Workspace policy drift P0 regression: executing a previously prepared packet
            # after workspace policy or NDA dictionary changes MUST fail closed (HTTP 409 / SecurityError).
            gw.create_or_update_workspace(
                "drift-ws", "Drift Workspace",
                policy_mode="STANDARD_PII", mask_orgs=False, mask_contracts=False,
                require_approval=False, allowed_providers=["local", "mock"],
                enabled_packs=[],
            )
            prep_before = gw.prepare_request(
                principal, "Summarize Fjord Bygg AS project Nordlys status.",
                workspace_id="drift-ws", provider="mock", include_rag=False, use_local_model=False,
            )
            assert prep_before["decision"] in ("ALLOW", "MASK")
            # Mutate workspace policy after prepare (e.g. tighten to STRICT_NDA or LOCAL_ONLY)
            gw.create_or_update_workspace(
                "drift-ws", "Drift Workspace",
                policy_mode="STRICT_NDA", mask_orgs=True, mask_contracts=True,
                require_approval=True, allowed_providers=["local"],
                enabled_packs=["no-accounting"],
            )
            try:
                gw.execute_request(principal, prep_before["requestId"], approved_payload_hash=prep_before["approvalSha256"])
                raise AssertionError("Expected policy drift to block stale prepared packet execution")
            except server.security.SecurityError as exc:
                assert getattr(exc, "status", 0) == 409 and "POLICY_DRIFT" in str(exc)

            try:
                gw.compare_providers(principal, prep_before["requestId"], ["local"], approved_payload_hash=prep_before["approvalSha256"])
                raise AssertionError("Expected policy drift to block stale compare_providers")
            except server.security.SecurityError as exc:
                assert getattr(exc, "status", 0) == 409 and "POLICY_DRIFT" in str(exc)

            # Dictionary mutation after prepare MUST ALSO invalidate stale prepared packet!
            prep_dict = gw.prepare_request(
                principal, "Internal memo about Prosjekt Polarstjerne.",
                workspace_id="drift-ws", provider="local", include_rag=False, use_local_model=False,
            )
            gw.add_custom_term("drift-ws", "Prosjekt Polarstjerne", kind="nda")
            try:
                gw.execute_request(principal, prep_dict["requestId"], approved_payload_hash=prep_dict["approvalSha256"])
                raise AssertionError("Expected custom NDA term addition to block stale prepared packet")
            except server.security.SecurityError as exc:
                assert getattr(exc, "status", 0) == 409 and "POLICY_DRIFT" in str(exc)
        finally:
            h.conn.close()

    # Verify HTTP API endpoints (GET /api/diagnostics, POST /api/gateway/workspaces, terms isException, different-people)
    orig_hub = hub._DEFAULT_HUB
    with tempfile.TemporaryDirectory() as tmp:
        temp_hub = hub.KnowledgeHub(Path(tmp) / "http_alpha.db")
        hub._DEFAULT_HUB = temp_hub
        srv = server.LocalServer(("127.0.0.1", 0), server.Handler)
        port = srv.server_address[1]
        old_port = server.PORT
        server.PORT = port
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            def _req(method: str, path: str, body: dict | None = None, ws: str = "default") -> dict:
                data = json.dumps(body).encode("utf-8") if body is not None else None
                headers = {"X-Redactor": "local", "X-Salmon-Workspace": ws}
                if data is not None:
                    headers["Content-Type"] = "application/json"
                r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method=method)
                with urllib.request.urlopen(r, timeout=10) as resp:
                    return json.loads(resp.read().decode("utf-8"))

            diag_http = _req("GET", "/api/diagnostics")
            assert diag_http["ok"] is True and diag_http["containsPii"] is False

            ws_res = _req("POST", "/api/gateway/workspaces", {
                "id": "http-no", "name": "HTTP NO", "policyMode": "STRICT_NDA",
                "enabledPacks": ["no-accounting"],
            })
            assert ws_res["enabledPacks"] == ["no-accounting"]

            t_exc = _req("POST", "/api/gateway/workspaces/http-no/terms", {
                "term": "Анна Ли парк", "kind": "name", "isException": True,
            })
            assert t_exc["isException"] is True

            dp = _req("POST", "/api/gateway/workspaces/http-no/different-people", {
                "nameA": "Anna Hansen", "nameB": "Ana Hansen",
            })
            assert dp["recorded"] is True
            dp_list = _req("GET", "/api/gateway/workspaces/http-no/different-people")
            assert len(dp_list["decisions"]) == 1

            # /api/scan with packIds
            open_res = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/open",
                data=fx["hybrid_pdf"],
                headers={"X-Redactor": "local", "X-Salmon-Workspace": "http-no"},
                method="POST",
            )
            with urllib.request.urlopen(open_res, timeout=10) as resp:
                tok = json.loads(resp.read().decode("utf-8"))["token"]
            scan_res = _req("POST", f"/api/scan/{tok}/0", {
                "model": False, "categories": ["identifier", "financial", "contact", "secret", "other"],
                "packIds": ["no-accounting"],
            }, ws="http-no")
            assert any("no-accounting" in str(f.get("source", "")) for f in scan_res["findings"])
            _req("POST", f"/api/close/{tok}", {}, ws="http-no")
        finally:
            server.PORT = old_port
            srv.shutdown()
            srv.server_close()
            temp_hub.conn.close()
            hub._DEFAULT_HUB = orig_hub


def test_offline_pilot_and_cli() -> None:
    # Block outbound socket connects during pilot rehearsal.
    orig_connect = socket.socket.connect

    def _no_net(self, address):
        raise RuntimeError(f"NETWORK_FORBIDDEN:{address}")

    socket.socket.connect = _no_net  # type: ignore[method-assign]
    try:
        res = run_pilot_rehearsal.run_rehearsal()
        assert res["ok"] is True and res["leaksDetected"] == 0 and res["pdfExportVerified"] is True
    finally:
        socket.socket.connect = orig_connect  # type: ignore[method-assign]

    # Exercise all 4 salmon_cli subcommands via subprocess.
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REDACTOR)
    cli = str(REDACTOR / "salmon_cli.py")
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        fx = run_pilot_rehearsal._build_fixtures()
        in_pdf = tdir / "in.pdf"
        out_pdf = tdir / "out.pdf"
        blocked_pdf = tdir / "blocked.pdf"
        blocked_rep = tdir / "blocked_report.json"
        rep_json = tdir / "report.json"
        ehf_xml = tdir / "ehf.xml"
        in_pdf.write_bytes(fx["hybrid_pdf"])
        ehf_xml.write_bytes(fx["ehf_fjord"])

        # 1. diagnose
        p1 = subprocess.run([sys.executable, "-B", cli, "diagnose", "--json"], env=env, capture_output=True, text=True, check=True)
        assert json.loads(p1.stdout)["ok"] is True

        # 2a. redact-pdf WITHOUT --include-review MUST fail closed on unresolved REVIEW items (P0 regression)
        p2_block = subprocess.run(
            [sys.executable, "-B", cli, "redact-pdf", str(in_pdf), str(blocked_pdf),
             "--workspace", "fjord-bygg-no", "--packs", "no-accounting", "--report", str(blocked_rep)],
            env=env, capture_output=True, text=True,
        )
        assert p2_block.returncode == 2
        r2_block = json.loads(p2_block.stdout)
        assert r2_block["ok"] is False and r2_block["error"] == "UNRESOLVED_REVIEW"
        assert r2_block["reviewPendingCount"] > 0 and not blocked_pdf.exists()
        assert fx["fnr_a"] not in p2_block.stdout

        # 2b. redact-pdf WITH --include-review masks all review suggestions and verifies export
        p2 = subprocess.run(
            [sys.executable, "-B", cli, "redact-pdf", str(in_pdf), str(out_pdf),
             "--workspace", "fjord-bygg-no", "--packs", "no-accounting",
             "--include-review", "--report", str(rep_json)],
            env=env, capture_output=True, text=True, check=True,
        )
        r2 = json.loads(p2.stdout)
        assert r2["ok"] is True and r2["verified"] is True and r2["containsPii"] is False
        assert r2["reviewPendingCount"] == 0
        assert out_pdf.is_file() and rep_json.is_file()
        assert fx["fnr_a"] not in rep_json.read_text(encoding="utf-8")
        assert "regnskap@fjordbygg.invalid" not in rep_json.read_text(encoding="utf-8")
        with pymupdf.open(stream=out_pdf.read_bytes(), filetype="pdf") as chk:
            assert chk.embfile_count() == 0 and not chk[0].get_text()

        # 2c. redact-pdf MUST ALSO fail closed on OCR failure without writing output PDF (P0 regression)
        import salmon_cli
        ocr_fail_out = tdir / "ocr_fail_out.pdf"
        orig_page_lines = server.page_lines
        server.page_lines = lambda page, **kw: ({}, True)  # type: ignore[assignment]
        try:
            rc_ocr = salmon_cli.main([
                "redact-pdf", str(in_pdf), str(ocr_fail_out), "--include-review",
            ])
            assert rc_ocr == 2 and not ocr_fail_out.exists()
        finally:
            server.page_lines = orig_page_lines  # type: ignore[assignment]

        # 3. gateway-prepare
        p3 = subprocess.run(
            [sys.executable, "-B", cli, "gateway-prepare",
             "--workspace", "cli-ws", "--packs", "no-accounting",
             "--ingest", str(ehf_xml),
             "--question", f"Summary for Fjord Bygg AS FNR {fx['fnr_a']} regnskap@fjordbygg.invalid"],
            env=env, capture_output=True, text=True, check=True,
        )
        r3 = json.loads(p3.stdout)
        assert r3["ok"] is True and r3["inspectionPassed"] is True and r3["auditChainValid"] is True
        assert fx["fnr_a"] not in p3.stdout and "regnskap@fjordbygg.invalid" not in p3.stdout

        # 4. pilot-rehearsal
        p4 = subprocess.run(
            [sys.executable, "-B", cli, "pilot-rehearsal", "--out", str(tdir / "pilot-out")],
            env=env, capture_output=True, text=True, check=True,
        )
        r4 = json.loads(p4.stdout)
        assert r4["ok"] is True and r4["pdfExportVerified"] is True and (tdir / "pilot-out" / "fjord-bygg-redacted.pdf").is_file()


def test_staged_portable_bundle_layout() -> None:
    """Validate staged Redactor Windows/{app,Pilot,runtime/python,resources,portable.json} layout."""
    import shutil
    import portable_layout
    import package_windows

    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "Redactor Windows"
        app = bundle / "app"
        app.mkdir(parents=True)
        for name in portable_layout.APP_FILES:
            shutil.copy2(REDACTOR / name, app / name)
        shutil.copytree(ROOT / "packs", app / "packs")
        shutil.copytree(REDACTOR / "pilot", bundle / "Pilot", ignore=shutil.ignore_patterns("Results", "__pycache__"))
        (bundle / "runtime" / "python").mkdir(parents=True)
        tess = bundle / "resources" / "tessdata"
        tess.mkdir(parents=True)
        src_tess = Path(server.TESSDATA)
        for lang in ("eng", "nor", "rus"):
            shutil.copy2(src_tess / f"{lang}.traineddata", tess / f"{lang}.traineddata")
        (bundle / "portable.json").write_text(
            json.dumps({"defaultModel": package_windows.MODEL, "platform": "Windows x64"}),
            encoding="utf-8",
        )
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        d = subprocess.run(
            [sys.executable, "-B", str(app / "salmon_cli.py"), "diagnose", "--json"],
            cwd=str(app), env=env, capture_output=True, text=True, check=True,
        )
        d_json = json.loads(d.stdout)
        assert d_json["ok"] is True and d_json["portableManifest"]["isPortableBundle"] is True
        assert d_json["portableManifest"]["appFilesCount"] == len(portable_layout.APP_FILES)
        p = subprocess.run(
            [sys.executable, "-B", str(app / "salmon_cli.py"), "pilot-rehearsal"],
            cwd=str(app), env=env, capture_output=True, text=True, check=True,
        )
        p_json = json.loads(p.stdout)
        assert p_json["ok"] is True and p_json["leaksDetected"] == 0 and p_json["pdfExportVerified"] is True


def main() -> None:
    test_license_audit_and_diagnostics()
    test_gateway_packs_api_and_non_weakening()
    test_offline_pilot_and_cli()
    test_staged_portable_bundle_layout()
    print("OK: verify_alpha_workflow.py (license audit, diagnostics, packs+non-weakening, policy-drift P0, Norwegian pilot offline, staged portable layout, 4-command fail-closed CLI)")


if __name__ == "__main__":
    main()
