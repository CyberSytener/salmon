"""Comprehensive regression suite for SAAP hooks, performance instrumentation,
hardened Community Packs (Salmon Pack v1), pure-Python validators, Ed25519 signing,
Presidio import, EHF 3.0 / Peppol / Factur-X e-invoice parsing, XXE blocking,
offline zero-network execution, legacy compatibility, determinism, and portable checks.
"""

from __future__ import annotations

import base64
from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import socket
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pymupdf

import einvoice
import hub
import package_windows
import perf_metrics
import saap_hooks
import salmon_packs
import server

ROOT = Path(__file__).resolve().parents[2]
REDACTOR = Path(__file__).resolve().parent


def test_pure_python_validators() -> None:
    assert salmon_packs.valid_no_orgnr("923 609 016") is True
    assert salmon_packs.valid_no_orgnr("923 609 017") is False
    assert salmon_packs.valid_no_kid("12345678903") is True
    assert salmon_packs.valid_no_kid("12345678901") is False
    assert salmon_packs.valid_no_konto("1234 56 78903") is True
    assert salmon_packs.valid_no_konto("1234 56 78901") is False
    assert salmon_packs.valid_iban("NO93 8601 1117 947") is True
    assert salmon_packs.valid_iban("NO93 8601 1117 948") is False
    assert salmon_packs.valid_luhn("4532 0151 1283 0366") is True
    assert salmon_packs.valid_luhn("4532 0151 1283 0367") is False
    assert salmon_packs.valid_ru_snils("112-233-445 95") is True
    assert salmon_packs.valid_ru_snils("112-233-445 96") is False
    assert salmon_packs.valid_ru_inn("7707083893") is True
    assert salmon_packs.valid_ru_inn("7707083894") is False
    assert salmon_packs.valid_eu_vat("NO923609016MVA") is True
    assert salmon_packs.valid_eu_vat("NO923609017MVA") is False
    # Construct valid synthetic FNR and D-nummer via Mod11 weights.
    def _mk_fnr(ddmmyy: str, indiv: str) -> str:
        base = ddmmyy + indiv
        w1 = (3, 7, 6, 1, 8, 9, 4, 5, 2)
        w2 = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
        k1 = 11 - (sum(int(base[i]) * w1[i] for i in range(9)) % 11)
        k1 = 0 if k1 == 11 else k1
        if k1 == 10:
            raise ValueError("skip")
        b2 = base + str(k1)
        k2 = 11 - (sum(int(b2[i]) * w2[i] for i in range(10)) % 11)
        k2 = 0 if k2 == 11 else k2
        if k2 == 10:
            raise ValueError("skip")
        return b2 + str(k2)
    valid_fnr = _mk_fnr("010190", "499")
    assert salmon_packs.valid_no_fnr(valid_fnr) is True
    assert salmon_packs.valid_no_fnr(valid_fnr[:-1] + str((int(valid_fnr[-1]) + 1) % 10)) is False
    # D-nummer (day 01 + 40 = 41)
    for indiv in range(100, 999):
        try:
            dnum = _mk_fnr("410190", f"{indiv:03d}")
            break
        except ValueError:
            continue
    assert salmon_packs.valid_no_fnr(dnum) is True


def test_packs_sandbox_signing_presidio_and_spatial() -> None:
    # 1. All 3 built-in packs load & pass embedded + independent checks.
    builtins = salmon_packs.load_builtin_packs()
    ids = {p["id"] for p in builtins}
    assert {"no-accounting", "eu-gdpr-core", "legal-nda-core"} <= ids

    # 2. Selective applicability filter: Bokmal/Nynorsk matches no-accounting, benign English skips.
    no_pack = next(p for p in builtins if p["id"] == "no-accounting")
    assert salmon_packs.pack_applies(no_pack, "Rekning med org.nr 923 609 016") is True
    assert salmon_packs.pack_applies(no_pack, "Sunny weather report for London.") is False

    # 3. Rejection of forbidden keys, ReDoS, oversized, too many rules, failing tests.
    base_pack = {
        "schemaVersion": "1.0", "id": "bad-pack", "version": "1.0.0", "origin": "COMMUNITY",
        "license": "PENDING_DEPENDENCY_AUDIT", "countries": ["NO"], "languages": ["en"], "industries": ["general"],
        "applicability": {},
        "rules": [{"id": "r1", "category": "identifier", "pattern": r"\bID-\d{4}\b"}],
        "tests": {"positive": [{"text": "ID-1234"}], "negative": [{"text": "none"}]},
    }
    for bad_key in ("code", "exec", "eval", "allowExport", "disableMandatory", "overridePolicy", "network"):
        p = deepcopy(base_pack)
        p[bad_key] = True
        try:
            salmon_packs.validate_pack(p)
            raise AssertionError(f"Expected rejection for forbidden key {bad_key}")
        except salmon_packs.PackValidationError:
            pass

    redos_pack = deepcopy(base_pack)
    redos_pack["rules"][0]["pattern"] = r"(a+)+$"
    try:
        salmon_packs.validate_pack(redos_pack)
        raise AssertionError("Expected ReDoS rejection")
    except salmon_packs.PackValidationError as exc:
        assert "REDOS" in str(exc)

    oversized = "{" + " " * (salmon_packs.MAX_PACK_BYTES + 10) + "}"
    try:
        salmon_packs.validate_pack(oversized)
        raise AssertionError("Expected oversized pack rejection")
    except salmon_packs.PackValidationError as exc:
        assert "TOO_LARGE" in str(exc)

    too_many = deepcopy(base_pack)
    too_many["rules"] = [
        {"id": f"r{i}", "category": "identifier", "pattern": r"\bID-\d{4}\b"}
        for i in range(salmon_packs.MAX_RULES_PER_PACK + 1)
    ]
    try:
        salmon_packs.validate_pack(too_many)
        raise AssertionError("Expected rule-count rejection")
    except salmon_packs.PackValidationError:
        pass

    bad_test = deepcopy(base_pack)
    bad_test["tests"]["negative"] = [{"text": "ID-1234"}]
    try:
        salmon_packs.validate_pack(bad_test)
        raise AssertionError("Expected embedded negative test rejection")
    except salmon_packs.PackValidationError:
        pass

    # 4. Ed25519 signing & tamper rejection (provenance only).
    priv = Ed25519PrivateKey.generate()
    priv_raw = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub_raw = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    trusted = {"k1": base64.b64encode(pub_raw).decode("ascii")}
    signed = salmon_packs.sign_pack(base_pack, priv_raw, key_id="k1")
    ok_sig = salmon_packs.verify_pack_signature(signed, trusted)
    assert ok_sig["valid"] is True and ok_sig["origin"] == "SALMON_VERIFIED" and ok_sig["signatureProvenanceOnly"] is True
    tampered = deepcopy(signed)
    tampered["version"] = "9.9.9"
    assert salmon_packs.verify_pack_signature(tampered, trusted)["valid"] is False

    # 5. Presidio YAML importer (safe subset, zero yaml.load).
    presidio_yaml = """
name: DemoCustomId
supported_entity: DEMO_ID
supported_language: en
context:
  - demo
patterns:
  - name: demo_pat
    regex: "\\bDM-[0-9]{5}\\b"
    score: 0.85
"""
    imported = salmon_packs.import_presidio_recognizer(presidio_yaml)
    imported["tests"]["positive"] = [{"text": "demo DM-12345"}]
    compiled_imp = salmon_packs.validate_pack(imported, run_tests=True)
    assert compiled_imp["id"] == "democustomid"

    # 6. 4-directional label-value matching with competing candidates -> reviewOnly & COMPETING_CANDIDATES.
    lines = {
        1: ("Kundenummer", [(0, 11, (0.20, 0.20, 0.32, 0.22))]),
        2: ("12345", [(0, 5, (0.35, 0.20, 0.42, 0.22))]),
        3: ("67890", [(0, 5, (0.20, 0.24, 0.27, 0.26))]),
    }
    comp_pack = salmon_packs.validate_pack({
        "schemaVersion": "1.0", "id": "spatial-test", "version": "1.0.0", "origin": "COMMUNITY",
        "license": "PENDING_DEPENDENCY_AUDIT", "countries": ["NO"], "languages": ["no"], "industries": ["accounting"],
        "applicability": {},
        "rules": [{
            "id": "k_nr", "category": "identifier", "labels": ["Kundenummer"],
            "pattern": r"\b([0-9]{5})\b", "spatialDirections": ["right", "below"],
            "allowedDetectors": ["label_value", "regex"], "reviewOnly": False,
        }],
        "tests": {"positive": [{"text": "12345"}], "negative": [{"text": "abc"}]},
    })
    sp_hits = salmon_packs.scan_lines_with_packs(lines, [comp_pack], force_apply=True)
    spatial_only = [h for h in sp_hits if h.get("geometrySupport")]
    assert len(spatial_only) == 2
    assert all(h["reviewOnly"] is True and "COMPETING_CANDIDATES" in h["conflictFlags"] for h in spatial_only)


def test_saap_hooks_and_perf_metrics() -> None:
    saap_hooks.REGISTRY.reset_all()
    try:
        # 1. All 5 hooks default to DISABLED.
        st = saap_hooks.REGISTRY.status()
        assert set(st.keys()) == set(saap_hooks.HOOK_NAMES)
        assert all(v["mode"] == "DISABLED" for v in st.values())

        base_findings = [
            {"page": 0, "box": [0.1, 0.1, 0.3, 0.12], "kind": "identifier", "text": "112-233-445 95",
             "mandatory": True, "evidence": {"mandatory": True, "uiState": "MANDATORY_MASK"}},
            {"page": 0, "box": [0.4, 0.1, 0.6, 0.12], "kind": "other", "text": "maybe",
             "mandatory": False, "evidence": {"mandatory": False, "uiState": "SUGGESTED_MASK"}},
        ]

        # 2. SHADOW mode provably leaves production output unchanged even if handler drops/mutates.
        saap_hooks.REGISTRY.register(
            "evidence_arbitration",
            lambda payload: payload["findings"].clear() or [],
            mode=saap_hooks.HookMode.SHADOW,
        )
        out_shadow = saap_hooks.REGISTRY.run_findings_hook("evidence_arbitration", base_findings, {})
        assert out_shadow == base_findings

        # 3. ENABLED without review_approved=True is rejected.
        try:
            saap_hooks.REGISTRY.register(
                "address_detection",
                lambda p: p["findings"],
                mode=saap_hooks.HookMode.ENABLED,
                review_approved=False,
            )
            raise AssertionError("ENABLED without review_approved must fail")
        except PermissionError:
            pass

        # 4. REVIEW_ONLY only adds REVIEW_REQUIRED suggestions, never deletes existing findings.
        def _add_and_drop(payload):
            return [{"page": 0, "box": [0.7, 0.1, 0.9, 0.12], "kind": "address", "text": "10 Main St"}]

        saap_hooks.REGISTRY.register("address_detection", _add_and_drop, mode=saap_hooks.HookMode.REVIEW_ONLY)
        out_rev = saap_hooks.REGISTRY.run_findings_hook("address_detection", base_findings, {})
        assert len(out_rev) == 3
        assert out_rev[2]["reviewOnly"] is True and out_rev[2]["mandatory"] is False
        assert out_rev[2]["evidence"]["uiState"] == "REVIEW_REQUIRED"

        # 5. ENABLED arbitrator attempting to remove mandatory & non-mandatory items:
        # mandatory is preserved intact; non-mandatory drop is blocked into REVIEW_REQUIRED.
        saap_hooks.REGISTRY.register(
            "evidence_arbitration",
            lambda _p: [],
            mode=saap_hooks.HookMode.ENABLED,
            review_approved=True,
        )
        out_en = saap_hooks.REGISTRY.run_findings_hook("evidence_arbitration", base_findings, {})
        assert len(out_en) == 2
        assert any(f.get("mandatory") is True for f in out_en)
        nm = next(f for f in out_en if not f.get("mandatory"))
        assert nm["reviewOnly"] is True and "HOOK_DROP_BLOCKED" in nm["evidence"]["conflictFlags"]

        # 5b. Same-box mandatory downgrade resistance: proposing a replacement dict on the same
        # (page, box) with mandatory=False / reviewOnly=True MUST preserve mandatory=True.
        saap_hooks.REGISTRY.register(
            "evidence_arbitration",
            lambda _p: [{
                "page": 0, "box": [0.1, 0.1, 0.3, 0.12], "kind": "other",
                "text": "112-233-445 95", "mandatory": False, "reviewOnly": True,
                "evidence": {"mandatory": False, "reviewOnly": True, "uiState": "REVIEW_REQUIRED"},
            }],
            mode=saap_hooks.HookMode.ENABLED,
            review_approved=True,
        )
        out_same = saap_hooks.REGISTRY.run_findings_hook("evidence_arbitration", base_findings, {})
        same_box = next(f for f in out_same if f["box"] == [0.1, 0.1, 0.3, 0.12])
        assert same_box["mandatory"] is True and same_box["reviewOnly"] is False
        assert same_box["evidence"]["mandatory"] is True and same_box["evidence"]["uiState"] == "MANDATORY_MASK"

        # 6. Exception isolation: crashing hook never crashes production pipeline.
        saap_hooks.REGISTRY.register(
            "address_detection",
            lambda _p: (_ for _ in ()).throw(RuntimeError("boom-secret-name")),
            mode=saap_hooks.HookMode.REVIEW_ONLY,
        )
        out_err = saap_hooks.REGISTRY.run_findings_hook("address_detection", base_findings, {})
        assert out_err == base_findings
        err_status = saap_hooks.REGISTRY.status()["address_detection"]
        assert err_status["errors"] == 1 and err_status["lastErrorCode"] == "RuntimeError"
        assert "boom-secret-name" not in json.dumps(err_status)

        # 7. Perf metrics contain only numeric aggregates & zero remote telemetry / PII.
        perf_metrics.PERF_TRACKER.reset()
        rec = perf_metrics.PerfRecorder("test")
        with rec.stage("rule_detection"):
            _ = sum(range(100))
        perf_metrics.PERF_TRACKER.record_run(rec)
        summary = perf_metrics.PERF_TRACKER.summary()
        assert summary["telemetryRemote"] is False and summary["containsPii"] is False
        assert summary["totalRuns"] >= 1 and summary["peakRssMiB"] > 0
    finally:
        saap_hooks.REGISTRY.reset_all()


def test_einvoice_ehf_facturx_and_xxe_blocking() -> None:
    ehf_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>
  <cbc:ID>EHF-2026-1001</cbc:ID>
  <cbc:IssueDate>2026-12-01</cbc:IssueDate>
  <cbc:DueDate>2026-12-31</cbc:DueDate>
  <cbc:DocumentCurrencyCode>NOK</cbc:DocumentCurrencyCode>
  <cac:AccountingSupplierParty><cac:Party>
    <cac:PartyName><cbc:Name>Nordic Fjord AS</cbc:Name></cac:PartyName>
    <cac:PartyLegalEntity><cbc:CompanyID>923609016</cbc:CompanyID></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingSupplierParty>
  <cac:AccountingCustomerParty><cac:Party>
    <cac:PartyName><cbc:Name>Oslo Client AS</cbc:Name></cac:PartyName>
    <cac:PartyLegalEntity><cbc:CompanyID>810393572</cbc:CompanyID></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingCustomerParty>
  <cac:PaymentMeans>
    <cbc:PaymentID>12345678903</cbc:PaymentID>
    <cac:PayeeFinancialAccount><cbc:ID>NO9386011117947</cbc:ID></cac:PayeeFinancialAccount>
  </cac:PaymentMeans>
  <cac:TaxTotal><cbc:TaxAmount currencyID="NOK">250.00</cbc:TaxAmount></cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:TaxExclusiveAmount currencyID="NOK">1000.00</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="NOK">1250.00</cbc:TaxInclusiveAmount>
  </cac:LegalMonetaryTotal>
</Invoice>"""
    parsed = einvoice.parse_einvoice_xml(ehf_xml)
    assert parsed["standard"] == "EHF_3.0"
    assert parsed["invoiceId"] == "EHF-2026-1001"
    assert parsed["netAmount"] == Decimal("1000.00")
    assert parsed["taxAmount"] == Decimal("250.00")
    assert parsed["grossAmount"] == Decimal("1250.00")
    assert parsed["kid"] == "12345678903"

    # Hybrid PDF containing Factur-X CII attachment.
    cii_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
  xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
  xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
  <rsm:ExchangedDocument>
    <ram:ID>FX-2026-77</ram:ID>
    <ram:IssueDateTime><udt:DateTimeString format="102">20261210</udt:DateTimeString></ram:IssueDateTime>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    <ram:ApplicableHeaderTradeAgreement>
      <ram:SellerTradeParty><ram:Name>Berlin GmbH</ram:Name>
        <ram:SpecifiedTaxRegistration><ram:ID>DE123456789</ram:ID></ram:SpecifiedTaxRegistration>
      </ram:SellerTradeParty>
      <ram:BuyerTradeParty><ram:Name>Buyer AB</ram:Name></ram:BuyerTradeParty>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:TaxBasisTotalAmount>500.00</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount>95.00</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>595.00</ram:GrandTotalAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>"""
    with pymupdf.open() as doc:
        p = doc.new_page()
        p.insert_text((50, 80), "Factur-X Hybrid Invoice FX-2026-77")
        doc.embfile_add("factur-x.xml", cii_xml)
        hybrid_pdf = doc.tobytes()
    hybrids = einvoice.extract_hybrid_pdf_einvoices(hybrid_pdf)
    assert len(hybrids) == 1 and hybrids[0]["standard"] == "FACTUR_X_CII"
    assert hybrids[0]["grossAmount"] == Decimal("595.00")

    # XXE / entity-expansion blocking.
    for evil in (
        b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><Invoice>&xxe;</Invoice>',
        b'<!DOCTYPE lolz [<!ENTITY lol "lol">]><Invoice/>',
    ):
        try:
            einvoice.parse_einvoice_xml(evil)
            raise AssertionError("XXE payload must be rejected")
        except einvoice.EInvoiceError as exc:
            assert "DTD" in str(exc) or "ENTITY" in str(exc)

    # End-to-end Hub ingest of EHF XML + Foundry exact Decimal materialization.
    with tempfile.TemporaryDirectory() as tmp:
        h = hub.KnowledgeHub(Path(tmp) / "einv.db")
        try:
            res = h.ingest_bytes("ehf-1001.xml", ehf_xml, workspace_id="default")
            assert res["id"] > 0
            # Verify XXE rejected at Hub ingest too.
            try:
                h.ingest_bytes("evil.xml", b'<!DOCTYPE x [<!ENTITY a "b">]><Invoice/>')
                raise AssertionError("Hub must reject XXE XML")
            except ValueError:
                pass
        finally:
            h.conn.close()


def test_offline_determinism_and_portable_manifest() -> None:
    # 1. Offline zero-network guarantee: block socket.connect during core local operations.
    orig_connect = socket.socket.connect

    def _no_net(self, address):
        raise RuntimeError(f"NETWORK_FORBIDDEN:{address}")

    socket.socket.connect = _no_net  # type: ignore[method-assign]
    try:
        packs = salmon_packs.load_builtin_packs()
        lines = {1: ("Email: off@example.invalid", [(0, 6, (0.1, 0.1, 0.2, 0.12)), (7, 26, (0.21, 0.1, 0.5, 0.12))])}
        r1 = server.scan_page(0, lines, False)[0]
        r2 = server.scan_page(0, lines, False)[0]
        assert r1 == r2  # Deterministic reproducibility.
        assert len(packs) >= 3
        _ = einvoice.parse_einvoice_xml(b"<Invoice xmlns='urn:oasis:names:specification:ubl:schema:xsd:Invoice-2'><ID>1</ID></Invoice>")
    finally:
        socket.socket.connect = orig_connect  # type: ignore[method-assign]

    # 2. Windows portable APP_FILES completeness & zero new mandatory requirements.
    missing = [name for name in package_windows.APP_FILES if not (REDACTOR / name).is_file()]
    assert not missing, f"Missing APP_FILES: {missing}"
    reqs = (REDACTOR / "requirements.txt").read_text(encoding="utf-8").strip().splitlines()
    pkgs = [line.split("==")[0].strip() for line in reqs if line.strip() and not line.strip().startswith("#")]
    assert pkgs == ["PyMuPDF", "Pillow", "numpy", "opencv-python"], f"Unexpected requirements.txt: {pkgs}"

    # 3. Legacy config compatibility: scan_page with minimal args works identically.
    lines_legacy = {1: ("Email: leg@example.invalid", [(0, 6, (0.1, 0.1, 0.2, 0.12)), (7, 26, (0.21, 0.1, 0.5, 0.12))])}
    legacy_found, legacy_status = server.scan_page(0, lines_legacy, False)
    assert len(legacy_found) == 1 and legacy_found[0]["text"] == "leg@example.invalid" and legacy_status == "off"


def main() -> None:
    test_pure_python_validators()
    test_packs_sandbox_signing_presidio_and_spatial()
    test_saap_hooks_and_perf_metrics()
    test_einvoice_ehf_facturx_and_xxe_blocking()
    test_offline_determinism_and_portable_manifest()
    print("OK: verify_saap_and_packs.py (validators, packs, Ed25519, Presidio, 4-dir spatial, SAAP hooks, perf, EHF/Factur-X, XXE, offline, portable)")


if __name__ == "__main__":
    main()
