"""Comprehensive P0 regression tests: pixel-verified PDF export (V01-V07),
workspace-bound document tokens, and fragment-safe SSE alias rehydration.
"""

from __future__ import annotations

import io
import json
import math
import os
from pathlib import Path
from perf_metrics import peak_rss_mib
import sys
import threading
import time
import urllib.error
import urllib.request

import numpy as np
from PIL import Image, ImageDraw
import pymupdf

import media
import nda_gateway
import pdf_verify
import server


def _make_pdf(pages: int = 1, *, rotation: int = 0, add_secret: str = "SECRET-TOKEN-9941",
              add_annot: bool = False, add_embfile: bool = False, author: str = "") -> tuple[bytes, list[dict]]:
    masks: list[dict] = []
    with pymupdf.open() as doc:
        if add_embfile:
            doc.embfile_add("hidden.txt", b"secret-attachment")
        if author:
            doc.set_metadata({"author": author, "title": "Confidential"})
        for pno in range(pages):
            page = doc.new_page(width=560, height=720)
            page.insert_text((48, 80), f"Page {pno + 1} header", fontsize=14, fontname="helv")
            page.insert_text((48, 140), f"Value: {add_secret}", fontsize=16, fontname="helv")
            if add_annot and pno == 0:
                page.add_text_annot((48, 220), "sensitive-note")
            if rotation:
                page.set_rotation(rotation)
            rect = page.search_for(add_secret)[0] * page.rotation_matrix
            w, h = page.rect.width, page.rect.height
            masks.append({
                "page": pno,
                "box": [rect.x0 / w, rect.y0 / h, rect.x1 / w, rect.y1 / h],
            })
        return doc.tobytes(), masks


def _tamper_pdf_bytes(pdf_bytes: bytes, mode: str, mask_box: list[float]) -> bytes:
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        page = doc[0]
        if mode == "text":
            page.insert_text((10, 10), "LEAK", fontsize=8)
        elif mode == "annot":
            page.add_text_annot((20, 20), "LEAK")
        elif mode == "embfile":
            doc.embfile_add("a.bin", b"LEAK")
        elif mode in ("producer", "creationDate", "modDate"):
            doc.set_metadata({mode: "synthetic"})
        elif mode == "custom_info":
            doc.xref_set_key(-1, "Info", "<</VendorField(Synthetic)>>")
        elif mode == "catalog_info":
            doc.xref_set_key(doc.pdf_catalog(), "Info", "<</Producer(Synthetic)>>")
        elif mode == "piece_info":
            doc.xref_set_key(page.xref, "PieceInfo", "<</VendorPiece(Synthetic)>>")
        elif mode == "outline":
            doc.set_toc([[1, "LEAK", 1]])
        elif mode == "open_action":
            doc.xref_set_key(doc.pdf_catalog(), "OpenAction", "<</S/JavaScript/JS(1)>>")
        elif mode == "page_xml":
            xmp = doc.get_new_xref()
            doc.update_object(xmp, "<</Type/Metadata/Subtype/XML>>")
            doc.update_stream(xmp, b"<x:xmpmeta>LEAK</x:xmpmeta>")
            doc.xref_set_key(page.xref, "Metadata", f"{xmp} 0 R")
        elif mode == "metadata":
            doc.set_metadata({"author": "Alice"})
        elif mode == "white_pixel_rect":
            xref = page.get_image_info(xrefs=True)[0]["xref"]
            raw = doc.extract_image(xref)["image"]
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            W, H = img.size
            cx = int((mask_box[0] + mask_box[2]) * 0.5 * W)
            cy = int((mask_box[1] + mask_box[3]) * 0.5 * H)
            img.putpixel((cx, cy), (255, 255, 255))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            page.replace_image(xref, stream=buf.getvalue())
        elif mode == "white_pixel_poly":
            xref = page.get_image_info(xrefs=True)[0]["xref"]
            raw = doc.extract_image(xref)["image"]
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            W, H = img.size
            # mask_box carries centroid for polygon test
            img.putpixel((int(mask_box[0] * W), int(mask_box[1] * H)), (12, 0, 0))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            page.replace_image(xref, stream=buf.getvalue())
        elif mode == "drawing":
            page.draw_rect(pymupdf.Rect(1, 1, 5, 5))
        return doc.tobytes()


def test_v01_to_v04_clean_rotations_and_polygons() -> None:
    # V01/V02: Clean export across rotations 0/90/180/270 with hidden annot/embfile/metadata stripped.
    for rot in (0, 90, 180, 270):
        src, masks = _make_pdf(1, rotation=rot, add_annot=True, add_embfile=True, author="HiddenAuthor")
        out = server.export_pdf(src, masks)
        assert b"/Info" not in out and b"Producer" not in out
        info = pdf_verify.verify_exported_pdf(out, 1, {0: [(tuple(masks[0]["box"]), None)]})
        assert info["ok"] and info["masksVerified"] == 1

    # V03/V04: Triangle (3-vertex) and quad (4-vertex) convex polygons accepted & verified.
    src, _ = _make_pdf(1)
    tri = [[0.15, 0.25], [0.45, 0.25], [0.30, 0.45]]
    quad = [[0.55, 0.20], [0.82, 0.22], [0.80, 0.38], [0.53, 0.36]]
    poly_masks = [
        {"page": 0, "box": [0.15, 0.25, 0.45, 0.45], "polygon": tri},
        {"page": 0, "box": [0.53, 0.20, 0.82, 0.38], "polygon": quad},
    ]
    checked = media.checked_masks([{"effect": "solid", "box": m["box"], "polygon": m["polygon"]} for m in poly_masks])
    assert len(checked) == 2
    out_poly = server.export_pdf(src, poly_masks)
    assert pdf_verify.verify_exported_pdf(out_poly, 1, {0: [(tuple(m["box"]), m["polygon"]) for m in poly_masks]})["ok"]

    # Reject collinear/zero-area polygons and >64 vertices in checked_masks.
    for bad in (
        [[0.1, 0.1], [0.2, 0.2], [0.3, 0.3]],
        [[0.1, 0.1], [0.2, 0.1]],
        [[0.5 + 0.1 * math.cos(2 * math.pi * i / 65), 0.5 + 0.1 * math.sin(2 * math.pi * i / 65)] for i in range(65)],
    ):
        try:
            media.checked_masks([{"effect": "solid", "box": [0.1, 0.1, 0.6, 0.6], "polygon": bad}])
            raise AssertionError("Bad polygon should have been rejected")
        except ValueError:
            pass

    # Negative control: white pixel inside triangle must fail with UNCOVERED_POLYGON_PIXEL.
    tampered_poly = _tamper_pdf_bytes(out_poly, "white_pixel_poly", [0.30, 0.33, 0.30, 0.33])
    try:
        pdf_verify.verify_exported_pdf(tampered_poly, 1, {0: [(tuple(poly_masks[0]["box"]), tri)]})
        raise AssertionError("Tampered polygon PDF must fail verification")
    except pdf_verify.PDFVerificationError as exc:
        assert exc.code == "UNCOVERED_POLYGON_PIXEL" and exc.page == 1


def test_v05_negative_controls_and_privacy_safe_errors() -> None:
    secret = "TOPSECRET-USER-987654"
    src, masks = _make_pdf(1, add_secret=secret)
    clean_out = server.export_pdf(src, masks)

    expected_codes = {
        "text": "TEXT_LAYER_PRESENT",
        "annot": "ANNOTATIONS_PRESENT",
        "embfile": "EMBEDDED_FILES_PRESENT",
        "metadata": "INFO_METADATA_PRESENT",
        **dict.fromkeys(("producer", "creationDate", "modDate", "custom_info", "catalog_info", "piece_info"), "INFO_METADATA_PRESENT"),
        "outline": "OUTLINES_PRESENT",
        "open_action": "ACTIVE_CONTENT_PRESENT",
        "page_xml": "XML_METADATA_PRESENT",
        "white_pixel_rect": "UNCOVERED_RECT_PIXEL",
        "drawing": "DRAWINGS_PRESENT",
    }
    for mode, code in expected_codes.items():
        bad = _tamper_pdf_bytes(clean_out, mode, masks[0]["box"])
        try:
            pdf_verify.verify_exported_pdf(bad, 1, {0: [(tuple(masks[0]["box"]), None)]})
            raise AssertionError(f"Expected PDFVerificationError({code}) for mode={mode}")
        except pdf_verify.PDFVerificationError as exc:
            assert exc.code == code, (mode, exc.code, code)
            msg = str(exc)
            assert secret not in msg and "Alice" not in msg and "LEAK" not in msg


def test_v06_v07_scale_and_memory() -> None:
    timings = {}
    for count in (1, 10, 40):
        src, masks = _make_pdf(count)
        t0 = time.perf_counter()
        out = server.export_pdf(src, masks)
        dt = (time.perf_counter() - t0) * 1000.0
        assert out.startswith(b"%PDF-")
        timings[count] = round(dt, 1)
    rss_mib = peak_rss_mib()
    print(f"PDF export+verify timings ms: {timings}, peak_rss_mib={rss_mib}")


def test_workspace_token_isolation_and_http_error_path() -> None:
    src, masks = _make_pdf(1, add_secret="MATTER-A-SECRET")
    tok_info = server.new_document(src, workspace_id="client-a")
    tok = tok_info["token"]
    assert tok_info["workspaceId"] == "client-a"

    # Same workspace succeeds.
    data, _ = server.get_document(tok, workspace_id="client-a")
    assert data == src

    # Different workspace rejected with PermissionError.
    for other_ws in ("client-b", "default"):
        try:
            server.get_document(tok, workspace_id=other_ws)
            raise AssertionError(f"Cross-workspace access should fail for {other_ws}")
        except PermissionError:
            pass
        try:
            server.close_document(tok, workspace_id=other_ws)
            raise AssertionError(f"Cross-workspace close should fail for {other_ws}")
        except PermissionError:
            pass

    # HTTP server check: cross-workspace 403 & PDFVerificationError 500 without PDF/PII bytes.
    srv = server.LocalServer(("127.0.0.1", 0), server.Handler)
    port = srv.server_address[1]
    old_port = server.PORT
    server.PORT = port
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/export/{tok}",
            data=json.dumps(masks).encode("utf-8"),
            headers={"X-Redactor": "local", "X-Salmon-Workspace": "client-b", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError("Expected 403 on cross-workspace export")
        except urllib.error.HTTPError as e:
            assert e.code == 403
            body = e.read().decode("utf-8")
            assert "MATTER-A-SECRET" not in body and "%PDF-" not in body

        # Force verification failure in HTTP path and ensure JSON error leaks no PDF or secret.
        orig_verify = pdf_verify.verify_exported_pdf

        def _fail_verify(*_args, **_kwargs):
            raise pdf_verify.PDFVerificationError("UNCOVERED_RECT_PIXEL", 1)

        pdf_verify.verify_exported_pdf = _fail_verify
        try:
            req_fail = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/export/{tok}",
                data=json.dumps(masks).encode("utf-8"),
                headers={"X-Redactor": "local", "X-Salmon-Workspace": "client-a", "Content-Type": "application/json"},
                method="POST",
            )
            try:
                urllib.request.urlopen(req_fail, timeout=10)
                raise AssertionError("Expected 500 on verification failure")
            except urllib.error.HTTPError as e:
                assert e.code == 500
                body = e.read().decode("utf-8")
                parsed = json.loads(body)
                assert parsed["code"] == "UNCOVERED_RECT_PIXEL" and parsed["page"] == 1
                assert "MATTER-A-SECRET" not in body and "%PDF-" not in body
        finally:
            pdf_verify.verify_exported_pdf = orig_verify

        # Close via owner workspace succeeds.
        req_close = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/close/{tok}",
            data=b"{}",
            headers={"X-Redactor": "local", "X-Salmon-Workspace": "client-a"},
            method="POST",
        )
        with urllib.request.urlopen(req_close, timeout=10) as resp:
            assert resp.status == 200
    finally:
        server.PORT = old_port
        srv.shutdown()
        srv.server_close()


def test_streaming_alias_rehydrator_sse() -> None:
    alias_map = {"[ORG_001]": "Nordic Solar AS", "[PERSON_002]": "Kari Nordmann"}
    raw = "Contract between [ORG_001] and [PERSON_002]. Foreign token [ORG_999] stays masked."
    expected = "Contract between Nordic Solar AS and Kari Nordmann. Foreign token [ORG_999] stays masked."

    # Test every chunk size 1..30 (worst-case fragmentation across bracket boundaries).
    for size in range(1, 31):
        reh = nda_gateway.StreamingAliasRehydrator(alias_map, allowed_tokens={"[ORG_001]", "[PERSON_002]"})
        chunks = nda_gateway.iter_safe_sse_chunks(raw, reh, chunk_size=size)
        joined = "".join(chunks)
        assert joined == expected, (size, joined, expected)
        assert reh.rehydrated_count == 2
        assert "[ORG_999]" in reh.rejected_tokens

    # Cross-tenant / disallowed token inside allowed_tokens=set() never rehydrates.
    reh_deny = nda_gateway.StreamingAliasRehydrator(alias_map, allowed_tokens=set())
    denied = "".join(nda_gateway.iter_safe_sse_chunks("[ORG_001] / [ORG_999]", reh_deny, chunk_size=3))
    assert denied == "[ORG_001] / [ORG_999]"
    assert reh_deny.rehydrated_count == 0


def main() -> None:
    test_v01_to_v04_clean_rotations_and_polygons()
    test_v05_negative_controls_and_privacy_safe_errors()
    test_v06_v07_scale_and_memory()
    test_workspace_token_isolation_and_http_error_path()
    test_streaming_alias_rehydrator_sse()
    print("OK: verify_pdf_export.py (V01-V07, polygons, privacy-safe errors, workspace isolation, SSE fragmentation)")


if __name__ == "__main__":
    main()
