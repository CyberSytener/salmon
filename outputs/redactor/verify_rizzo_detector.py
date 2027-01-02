"""Regression suite for optional internal-alpha Rizzo-PII PDF detector integration.

Verifies:
1. Disabled-by-default invariant, option-off parity, zero model loading, and
   preservation of all 5 DISABLED SAAP hooks and frozen portable packager inventory.
2. Validated Norway Cycle 05 boundary, Unicode whitespace, and word-geometry
   contract (distinguishing valid empty [] from unavailable None/missing weights/
   hash mismatch/overflow and malformed outputs).
3. Execution strictly AFTER baseline rules and Community Packs, unconditional
   mandatory/locked mask precedence, and REVIEW-only candidate routing with
   raw/trimmed offset, geometry, source-revision, and model-revision provenance.
4. Safe fail-closed behaviour in HTTP /api/scan and salmon_cli.py redact-pdf.
5. Workspace isolation and zero external network egress.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
from typing import Any
import urllib.error
import urllib.request

import pymupdf

REDACTOR = Path(__file__).resolve().parent
ROOT = REDACTOR.parents[1]
if str(REDACTOR) not in sys.path:
    sys.path.insert(0, str(REDACTOR))

import diagnose
import hub
import package_windows
import portable_layout
import rizzo_detector as rz
import saap_hooks
import salmon_cli
import salmon_packs
import server


def _make_fictional_pdf() -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page(width=595, height=842)
        rows = [
            "Trondheim Kommune - Intern Saksmelding 2027-418",
            "Søker: Ingrid Solberg Dalen",
            "Bostedsadresse: Furulundveien 18B, 7045 Trondheim",
            "E-post: ingrid.dalen@eksempel.invalid",
            "IBAN: NO93 8601 1117 947",
            "Leverandør Org.nr: 923 609 016 | Faktura KID: 12345678903",
            "Konfidensiell årslønn: NOK 742 500,00 | Offentlig gebyr: NOK 1 310,00",
        ]
        y = 72
        for row in rows:
            page.insert_text((48, y), row, fontsize=11, fontname="helv")
            y += 24
        return doc.tobytes()


def test_default_disabled_and_option_off_parity() -> None:
    rz.shutdown_worker()
    assert rz.ENABLED_BY_DEFAULT is False
    assert rz.is_model_loaded() is False

    # Portable packager and SAAP hooks remain untouched.
    assert "rizzo_detector.py" not in portable_layout.APP_FILES
    assert all("rizzo" not in r.lower() for r in package_windows.RESOURCE_FILES)
    assert all(v["mode"] == "DISABLED" for v in saap_hooks.REGISTRY.status().values())

    diag = diagnose.run_diagnostics()
    assert diag["ok"] is True
    assert diag["containsPii"] is False
    opt_rz = diag["optionalDetectors"]["rizzoPii"]
    assert opt_rz["enabledByDefault"] is False
    assert opt_rz["reviewOnly"] is True
    assert opt_rz["autoDownload"] is False
    assert opt_rz["packagedInPortable"] is False
    assert opt_rz["loaded"] is False
    assert rz.is_model_loaded() is False

    pdf_bytes = _make_fictional_pdf()
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        lines, failed, email_opts = server.scan_text_inputs(pdf[0], server.TEXT_CATEGORIES, review_indirect=True)
    assert failed is False

    base_res = server.scan_layout(0, lines, False, server.TEXT_CATEGORIES, [], email_opts, [], False, failed, None)
    packs = salmon_packs.load_builtin_packs()
    pack_hits = salmon_packs.scan_lines_with_packs(lines, packs, categories=server.TEXT_CATEGORIES)
    seen = {(f.get("kind"), tuple(f.get("box") or ())) for f in base_res["findings"]}
    for ph in pack_hits:
        key = (ph["kind"], tuple(ph["box"]))
        if key not in seen:
            item = {
                "page": 0,
                "box": ph["box"],
                "kind": ph["kind"],
                "label": server.LABELS[ph["kind"]],
                "text": ph["text"],
                "source": ph["source"],
                "reviewOnly": bool(ph.get("reviewOnly")),
            }
            item["evidence"] = server.evidence_contract.adapt_pack_finding(
                item, pack_id=ph["packId"], pack_version=ph["packVersion"], checksum_valid=ph.get("checksumValid")
            ).to_ui_meta()
            base_res["findings"].append(item)
            seen.add(key)

    # Option-off call to augment_pdf_findings does zero loading and returns identical findings.
    off_res = rz.augment_pdf_findings(
        pdf_bytes=pdf_bytes,
        page_number=0,
        lines=lines,
        baseline_findings=base_res["findings"],
        categories=server.TEXT_CATEGORIES,
        labels_map=server.LABELS,
        enabled=False,
    )
    assert off_res.status == "off" and off_res.ok is True
    assert off_res.findings == base_res["findings"]
    assert rz.is_model_loaded() is False


def test_cycle05_boundary_whitespace_and_error_classification() -> None:
    text = " x"
    lines = {1: (text, [(1, 2, (0.10, 0.10, 0.20, 0.15))])}

    def _pred(a: Any, b: Any, tag: str = "FULLNAME", score: Any = 0.9) -> list[Any]:
        return [[a, b, tag, score]]

    # 1. Valid empty predictions [] vs unavailable None vs malformed non-list.
    ev_empty, drop_empty = rz.normalize_predictions("doc1", 0, text, lines, [])
    assert ev_empty == [] and drop_empty == []

    try:
        rz.normalize_predictions("doc1", 0, text, lines, None)
        raise AssertionError("None must raise RizzoUnavailableError")
    except rz.RizzoUnavailableError as exc:
        assert exc.code == "MISSING_PREDICTIONS" and exc.status_kind == "unavailable"

    for bad_payload in ("not-a-list", {"pred": []}, 42):
        try:
            rz.normalize_predictions("doc1", 0, text, lines, bad_payload)
            raise AssertionError("Non-list must raise RizzoMalformedOutputError")
        except rz.RizzoMalformedOutputError as exc:
            assert exc.status_kind == "malformed"

    # 2. Invalid offsets, bools, floats, unknown tags, non-finite / out-of-range scores.
    for invalid_pred in (
        _pred(-1, 1),
        _pred(0, 0),
        _pred(1, 1),
        _pred(0, 3),
        _pred(0, 1, "UNKNOWN_TAG"),
        _pred(0, 1, score=float("nan")),
        _pred(0, 1, score=float("inf")),
        _pred(0, 1, score=1.05),
        _pred(0, 1, score=-0.01),
        _pred(0.0, 1),
        _pred(False, 1),
        _pred(0, True),
        [[0, 1, "FULLNAME"]],
    ):
        try:
            rz.normalize_predictions("doc1", 0, text, lines, invalid_pred)
            raise AssertionError(f"Expected rejection for {invalid_pred!r}")
        except rz.RizzoMalformedOutputError:
            pass

    # 3. Broken or incomplete word geometry rejected even before content projection.
    for broken_lines in (
        {},
        {1: (text, [])},
        {1: (text, [(1, 2, (0.20, 0.10, 0.20, 0.15))])},
        {1: ("ab", [(0, 1, (0.10, 0.10, 0.20, 0.15))])},  # 'b' missing geometry
    ):
        try:
            rz.normalize_predictions("doc1", 0, "\n".join(v[0] for v in broken_lines.values()), broken_lines, _pred(0, 1))
            raise AssertionError("Expected broken geometry rejection")
        except rz.RizzoMalformedOutputError:
            pass

    # 4. Leading whitespace trim preserves BOTH rawSpan [0, 2] and trimmed text_span (1, 2).
    ev_trim, drop_trim = rz.normalize_predictions(
        "doc_sha_abc", 0, text, lines, _pred(0, 2), source_revision="rev-123"
    )
    assert not drop_trim and len(ev_trim) == 1
    e0 = ev_trim[0]
    assert e0.text_span == (1, 2)
    assert e0.provenance["rawSpan"] == [0, 2]
    assert e0.provenance["trimmedSpan"] == [1, 2]
    assert e0.provenance["sourceRevision"] == "rev-123"
    assert e0.provenance["revision"] == rz.MODEL_REVISION
    assert e0.provenance["git"] == rz.ADAPTER_REFERENCE
    assert e0.review_only is True and e0.mandatory is False and e0.ui_state == "REVIEW_REQUIRED"

    # 5. Unicode whitespace-only intervals discarded with privacy-safe drop records.
    for ws_ch in (" ", "\t", "\u00a0", "\u2003"):
        ws_text = ws_ch + "PrivateNameToken"
        ws_lines = {1: (ws_text, [(1, len(ws_text), (0.1, 0.1, 0.4, 0.2))])}
        ev_ws, drops_ws = rz.normalize_predictions("doc_ws", 0, ws_text, ws_lines, _pred(0, 1, "PIVA", 0.77))
        assert ev_ws == [] and len(drops_ws) == 1
        assert drops_ws[0]["reason"] == "WHITESPACE_ONLY"
        assert drops_ws[0]["rawSpan"] == [0, 1]
        assert "PrivateNameToken" not in json.dumps(drops_ws)

    # Multi-line newline-only interval discarded as Unicode whitespace, while content crossing newline fails!
    nl_text = "A\nB"
    nl_lines = {
        1: ("A", [(0, 1, (0.1, 0.1, 0.2, 0.15))]),
        2: ("B", [(0, 1, (0.1, 0.2, 0.2, 0.25))]),
    }
    ev_nl, drops_nl = rz.normalize_predictions("doc_nl", 0, nl_text, nl_lines, _pred(1, 2, "IBAN", 0.65))
    assert ev_nl == [] and len(drops_nl) == 1
    try:
        rz.normalize_predictions("doc_nl", 0, nl_text, nl_lines, _pred(0, 3, "FULLNAME", 0.91))
        raise AssertionError("Cross-line content span must fail")
    except rz.RizzoMalformedOutputError as exc:
        assert exc.code == "CROSS_LINE_BOUNDARY"

    # 6. C0 separators (\x1c-\x1f), zero-width chars, digits, punctuation, and Norwegian letters NEVER qualify as whitespace.
    for non_ws in ("\x1c", "\x1d", "\x1e", "\x1f", "\u200b", "\u200d", "\ufeff", "7", "ø", "å", "."):
        nw_lines = {1: (non_ws, [(0, 1, (0.1, 0.1, 0.2, 0.2))])}
        ev_nw, drops_nw = rz.normalize_predictions("doc_nw", 0, non_ws, nw_lines, _pred(0, 1, "DOCID", 0.88))
        assert len(ev_nw) == 1 and drops_nw == []


def test_mandatory_precedence_packs_and_weight_hash_verification() -> None:
    pdf_bytes = _make_fictional_pdf()
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        lines, failed, email_opts = server.scan_text_inputs(pdf[0], server.TEXT_CATEGORIES, review_indirect=True)
    assert failed is False

    # Collect frozen baseline + all 3 built-in Community Packs first.
    base_findings, _ = server.scan_page(0, lines, False, server.TEXT_CATEGORIES, review_indirect=True)
    packs = salmon_packs.load_builtin_packs()
    seen = {(f.get("kind"), tuple(f.get("box") or ())) for f in base_findings}
    for ph in salmon_packs.scan_lines_with_packs(lines, packs, categories=server.TEXT_CATEGORIES):
        key = (ph["kind"], tuple(ph["box"]))
        if key not in seen:
            pf = {
                "page": 0,
                "box": ph["box"],
                "kind": ph["kind"],
                "label": server.LABELS[ph["kind"]],
                "text": ph["text"],
                "source": ph["source"],
                "reviewOnly": bool(ph.get("reviewOnly")),
            }
            pf["evidence"] = server.evidence_contract.adapt_pack_finding(
                pf, pack_id=ph["packId"], pack_version=ph["packVersion"], checksum_valid=ph.get("checksumValid")
            ).to_ui_meta()
            base_findings.append(pf)
            seen.add(key)

    page_text = "\n".join(txt for txt, _ in lines.values())
    assert any(f["kind"] == "financial" and "NO93" in f["text"] for f in base_findings)
    assert any("no-accounting" in f["source"] and "923 609 016" in f["text"] for f in base_findings)

    def _span_of(substr: str) -> tuple[int, int]:
        idx = page_text.index(substr)
        return (idx, idx + len(substr))

    # Synthetic Rizzo predictor returning:
    # - conflicting tags on mandatory IBAN and locked no-accounting Org.nr
    # - whitespace-only BIO artifact
    # - unmasked private name, street address, and confidential salary
    s_iban = _span_of("NO93 8601 1117 947")
    s_org = _span_of("923 609 016")
    s_name = _span_of("Ingrid Solberg Dalen")
    s_addr = _span_of("Furulundveien 18B, 7045 Trondheim")
    s_sal = _span_of("742 500,00")
    space_idx = page_text.index(" ")

    def _mock_predictor(_txt: str) -> list[list[Any]]:
        return [
            [space_idx, space_idx + 1, "PIVA", 0.62],
            [s_iban[0], s_iban[1], "ORG", 0.96],
            [s_org[0], s_org[1], "DATE", 0.94],
            [s_name[0] - 1, s_name[1], "FULLNAME", 0.97],
            [s_addr[0], s_addr[1], "STREET", 0.91],
            [s_sal[0], s_sal[1], "AMOUNT", 0.89],
        ]

    baseline_snapshot = json.loads(json.dumps(base_findings, ensure_ascii=False))
    aug = rz.augment_pdf_findings(
        pdf_bytes=pdf_bytes,
        page_number=0,
        lines=lines,
        baseline_findings=base_findings,
        categories=server.TEXT_CATEGORIES,
        labels_map=server.LABELS,
        enabled=True,
        workspace_id="audit-ws",
        predictor_fn=_mock_predictor,
    )
    assert aug.ok is True and aug.status == "ok"
    assert aug.whitespace_dropped_count == 1
    assert aug.suppressed_by_locked_count == 2  # IBAN and Org.nr already locked!
    assert aug.added_review_count == 3

    # Exact baseline prefix (including Community Packs & mandatory masks) preserved untouched!
    assert json.loads(json.dumps(aug.findings[: len(base_findings)], ensure_ascii=False)) == baseline_snapshot

    added = aug.findings[len(base_findings) :]
    assert [f["kind"] for f in added] == ["name", "address", "financial"]
    for item in added:
        assert item["reviewOnly"] is True
        assert item["mandatory"] is False
        assert item["rizzoCandidate"] is True
        ev = item["evidence"]
        assert ev["uiState"] == "REVIEW_REQUIRED"
        assert ev["reviewOnly"] is True and ev["mandatory"] is False
        assert ev["detectorId"] == "model:rizzo-pii"
        assert ev["provenance"]["revision"] == rz.MODEL_REVISION
        assert ev["provenance"]["sourceRevision"] == aug.source_revision
        # Privacy check: zero PII strings inside evidence or safe metadata!
        safe_blob = json.dumps({"ev": ev, "meta": aug.to_safe_meta(), "drops": aug.whitespace_drops}, ensure_ascii=False)
        for secret in ("Ingrid", "Solberg", "Furulundveien", "742 500", "NO93"):
            assert secret not in safe_blob

    # Weight verification rejects missing dir, wrong byte count, and tampered SHA-256 without loading ONNX.
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        fail_missing = rz.augment_pdf_findings(
            pdf_bytes=pdf_bytes,
            page_number=0,
            lines=lines,
            baseline_findings=base_findings,
            categories=server.TEXT_CATEGORIES,
            labels_map=server.LABELS,
            enabled=True,
            model_dir=tdir / "nonexistent",
        )
        assert fail_missing.ok is False and fail_missing.status == "unavailable"
        assert fail_missing.error_code == "WEIGHTS_NOT_FOUND"
        assert json.loads(json.dumps(fail_missing.findings, ensure_ascii=False)) == baseline_snapshot

        fake_dir = tdir / "rizzo-pii-0.3B"
        (fake_dir / "onnx").mkdir(parents=True)
        for rel, (_, exp_size) in rz.PINNED_FILES.items():
            # Create small wrong-size files (fast) except test exact-size bad-hash on config.json
            target = fake_dir / rel
            target.write_bytes(b"x" * (exp_size if rel != "onnx/model.onnx_data" else 16))
        try:
            rz.verify_local_weights(fake_dir)
            raise AssertionError("Tampered weights must be rejected")
        except rz.RizzoUnavailableError as exc:
            assert exc.code in ("WEIGHTS_SIZE_MISMATCH", "WEIGHTS_HASH_MISMATCH")


def test_http_workspace_isolation_cli_fail_closed_and_zero_egress() -> None:
    pdf_bytes = _make_fictional_pdf()
    orig_hub = hub._DEFAULT_HUB
    orig_connect = socket.socket.connect

    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        temp_hub = hub.KnowledgeHub(tdir / "rizzo_http.db")
        hub._DEFAULT_HUB = temp_hub
        srv = server.LocalServer(("127.0.0.1", 0), server.Handler)
        port = srv.server_address[1]
        old_port = server.PORT
        server.PORT = port
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()

        # Block all non-loopback network connections to prove zero external egress.
        def _loopback_only(self: socket.socket, address: Any) -> Any:
            host = address[0] if isinstance(address, tuple) else ""
            if host not in ("127.0.0.1", "::1", "localhost"):
                raise RuntimeError(f"EXTERNAL_EGRESS_FORBIDDEN:{address}")
            return orig_connect(self, address)

        socket.socket.connect = _loopback_only  # type: ignore[method-assign]
        try:
            def _http_json(method: str, path: str, body: bytes | dict | None = None, ws: str = "ws-alpha") -> tuple[int, dict]:
                raw = None
                headers = {"X-Redactor": "local", "X-Salmon-Workspace": ws}
                if isinstance(body, dict):
                    raw = json.dumps(body).encode("utf-8")
                    headers["Content-Type"] = "application/json"
                elif isinstance(body, (bytes, bytearray)):
                    raw = bytes(body)
                req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=raw, headers=headers, method=method)
                try:
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        return resp.status, json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as err:
                    return err.code, json.loads(err.read().decode("utf-8"))

            st_code, rz_status = _http_json("GET", "/api/detectors/rizzo")
            assert st_code == 200 and rz_status["enabledByDefault"] is False and rz_status["loaded"] is False

            code_open, opened = _http_json("POST", "/api/open", pdf_bytes, ws="ws-alpha")
            assert code_open == 200
            tok = opened["token"]

            # Workspace isolation: ws-beta cannot scan ws-alpha's document token.
            code_cross, _ = _http_json("POST", f"/api/scan/{tok}/0", {"model": False, "rizzo": True}, ws="ws-beta")
            assert code_cross == 403

            # Option-off parity over HTTP: rizzo omitted vs rizzo=False match bit-for-bit, no rizzo keys injected.
            c_omit, scan_omit = _http_json("POST", f"/api/scan/{tok}/0", {"model": False, "packIds": ["no-accounting"]}, ws="ws-alpha")
            c_false, scan_false = _http_json("POST", f"/api/scan/{tok}/0", {"model": False, "rizzo": False, "packIds": ["no-accounting"]}, ws="ws-alpha")
            assert c_omit == 200 and c_false == 200
            assert scan_omit == scan_false
            assert "rizzo" not in scan_omit and "rizzoMeta" not in scan_omit

            # Enabling rizzo=True without weights configured fails safely, preserving 100% of baseline+pack findings!
            old_env_dir = os.environ.get("REDACTOR_RIZZO_DIR")
            os.environ["REDACTOR_RIZZO_DIR"] = str(tdir / "missing-weights")
            try:
                c_unavail, scan_unavail = _http_json(
                    "POST", f"/api/scan/{tok}/0", {"model": False, "rizzo": True, "packIds": ["no-accounting"]}, ws="ws-alpha"
                )
                assert c_unavail == 200
                assert scan_unavail["rizzo"] == "unavailable"
                assert scan_unavail["rizzoMeta"]["errorCode"] == "WEIGHTS_NOT_FOUND"
                assert scan_unavail["findings"] == scan_omit["findings"]

                # CLI redact-pdf --use-rizzo MUST fail closed (rc=2, RIZZO_DEGRADED, no PDF written) when unavailable.
                in_pdf = tdir / "cli_in.pdf"
                out_pdf = tdir / "cli_out.pdf"
                rep_json = tdir / "cli_rep.json"
                in_pdf.write_bytes(pdf_bytes)
                rc_deg = salmon_cli.main([
                    "redact-pdf", str(in_pdf), str(out_pdf),
                    "--packs", "no-accounting", "--use-rizzo", "--include-review", "--report", str(rep_json),
                ])
                assert rc_deg == 2 and not out_pdf.exists()
                rep_deg = json.loads(rep_json.read_text(encoding="utf-8"))
                assert "RIZZO_DEGRADED" in rep_deg["blockReasons"] and rep_deg["rizzoFailures"] == 1
            finally:
                if old_env_dir is None:
                    os.environ.pop("REDACTOR_RIZZO_DIR", None)
                else:
                    os.environ["REDACTOR_RIZZO_DIR"] = old_env_dir
        finally:
            socket.socket.connect = orig_connect  # type: ignore[method-assign]
            server.PORT = old_port
            srv.shutdown()
            srv.server_close()
            temp_hub.conn.close()
            hub._DEFAULT_HUB = orig_hub


def main() -> None:
    test_default_disabled_and_option_off_parity()
    test_cycle05_boundary_whitespace_and_error_classification()
    test_mandatory_precedence_packs_and_weight_hash_verification()
    test_http_workspace_isolation_cli_fail_closed_and_zero_egress()
    rz.shutdown_worker()
    print("OK: verify_rizzo_detector.py (option-off parity, Cycle 05 boundary/whitespace/geometry, mandatory+pack precedence, safe fail-closed HTTP+CLI, workspace isolation, zero egress)")


if __name__ == "__main__":
    main()
