"""Reproducible offline synthetic pilot for Norwegian accounting (2 isolated matters).

Exercises the complete client workflow from document upload to pixel-verified PDF export:
  Matter A: ``fjord-bygg-no`` (Bokmal) — EHF 3.0 UBL invoice (NOK), hybrid Factur-X PDF (EUR),
            and engagement PDF with FNR/D-nummer, Kundenummer, Kontonummer, NDA codename, and QI triple.
  Matter B: ``vestland-havbruk-no`` (Nynorsk) — Nynorsk accounting invoice/memo (NOK),
            Organisasjonsnummer, Kontonummer, Kundenr., and separate NDA codename.

All outputs are strictly synthetic and the JSON report contains zero PII.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

import pymupdf

REDACTOR_DIR = Path(__file__).resolve().parents[2]
if str(REDACTOR_DIR) not in sys.path:
    sys.path.insert(0, str(REDACTOR_DIR))

import hub
import pdf_verify
import perf_metrics
import salmon_packs
import security
import server


def _font_path() -> Path:
    win = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf"
    if win.exists():
        return win
    return Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _make_valid_fnr(ddmmyy: str) -> str:
    w1 = (3, 7, 6, 1, 8, 9, 4, 5, 2)
    w2 = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    for indiv in range(100, 999):
        base = f"{ddmmyy}{indiv:03d}"
        k1 = 11 - (sum(int(base[i]) * w1[i] for i in range(9)) % 11)
        k1 = 0 if k1 == 11 else k1
        if k1 == 10:
            continue
        b2 = base + str(k1)
        k2 = 11 - (sum(int(b2[i]) * w2[i] for i in range(10)) % 11)
        k2 = 0 if k2 == 11 else k2
        if k2 == 10:
            continue
        return b2 + str(k2)
    raise RuntimeError("Could not generate synthetic FNR")


def _build_fixtures() -> dict[str, Any]:
    today = date.today()
    overdue_due = (today - timedelta(days=20)).isoformat()
    upcoming_due = (today + timedelta(days=15)).isoformat()
    fnr_a = _make_valid_fnr("150485")
    dnum_a = _make_valid_fnr("520791")  # day 12 + 40 = 52 (D-nummer)

    ehf_fjord = f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>
  <cbc:ID>EHF-FB-2026-104</cbc:ID>
  <cbc:IssueDate>{(today - timedelta(days=50)).isoformat()}</cbc:IssueDate>
  <cbc:DueDate>{overdue_due}</cbc:DueDate>
  <cbc:DocumentCurrencyCode>NOK</cbc:DocumentCurrencyCode>
  <cac:AccountingSupplierParty><cac:Party>
    <cac:PartyName><cbc:Name>Fjord Bygg AS</cbc:Name></cac:PartyName>
    <cac:PartyLegalEntity><cbc:CompanyID>923609016</cbc:CompanyID></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingSupplierParty>
  <cac:AccountingCustomerParty><cac:Party>
    <cac:PartyName><cbc:Name>Trondheim Eiendom AS</cbc:Name></cac:PartyName>
    <cac:PartyLegalEntity><cbc:CompanyID>810393572</cbc:CompanyID></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingCustomerParty>
  <cac:PaymentMeans>
    <cbc:PaymentID>12345678903</cbc:PaymentID>
    <cac:PayeeFinancialAccount><cbc:ID>NO9386011117947</cbc:ID></cac:PayeeFinancialAccount>
  </cac:PaymentMeans>
  <cac:TaxTotal><cbc:TaxAmount currencyID="NOK">25000.00</cbc:TaxAmount></cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:TaxExclusiveAmount currencyID="NOK">100000.00</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="NOK">125000.00</cbc:TaxInclusiveAmount>
  </cac:LegalMonetaryTotal>
</Invoice>""".encode("utf-8")

    cii_eur = f"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
  xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
  xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
  <rsm:ExchangedDocument>
    <ram:ID>FX-FB-2026-105</ram:ID>
    <ram:IssueDateTime><udt:DateTimeString format="102">{today.strftime('%Y%m%d')}</udt:DateTimeString></ram:IssueDateTime>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    <ram:ApplicableHeaderTradeAgreement>
      <ram:SellerTradeParty><ram:Name>Nordisk Maskin GmbH</ram:Name>
        <ram:SpecifiedTaxRegistration><ram:ID>DE123456789</ram:ID></ram:SpecifiedTaxRegistration>
      </ram:SellerTradeParty>
      <ram:BuyerTradeParty><ram:Name>Fjord Bygg AS</ram:Name></ram:BuyerTradeParty>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>
      <ram:SpecifiedTradePaymentTerms>
        <ram:DueDateDateTime><udt:DateTimeString format="102">{(today + timedelta(days=15)).strftime('%Y%m%d')}</udt:DateTimeString></ram:DueDateDateTime>
      </ram:SpecifiedTradePaymentTerms>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:TaxBasisTotalAmount>4000.00</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount>800.00</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>4800.00</ram:GrandTotalAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>""".encode("utf-8")

    font = _font_path()
    with pymupdf.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.insert_font(fontname="f0", fontfile=str(font))
        lines_pdf = [
            "Oppdragsavtale · Fjord Bygg AS (Bokmål)",
            f"Fødselsnummer: {fnr_a}",
            f"D-nummer: {dnum_a}",
            "Organisasjonsnummer: 923 609 016 MVA",
            "Kundenummer: 48291",
            "KID: 12345678903",
            "Kontonummer: 1234 56 78903",
            "IBAN: NO93 8601 1117 947",
            "Kontakt: regnskap@fjordbygg.invalid",
            "Project code: Nordlys",
            "Prosjekt Nordlys — konfidensielt anbud",
            "Stilling: Økonomisjef",
            "Fødselsår: 1979",
            "Kommune: Trondheim",
            f"Forfallsdato FX-FB-2026-105: {upcoming_due}",
        ]
        for i, text in enumerate(lines_pdf):
            p.insert_text((48, 68 + i * 28), text, fontsize=12, fontname="f0")
        doc.embfile_add("factur-x.xml", cii_eur)
        doc.set_metadata({"author": "Fjord Bygg Internal", "title": "Prosjekt Nordlys"})
        hybrid_engagement_pdf = doc.tobytes()

    nynorsk_memo = (
        f"Rekning VH-2026-301 · Vestland Havbruk AS (Nynorsk)\n"
        f"Organisasjonsnummer: 810 393 572\n"
        f"Kundenr.: 77120\n"
        f"Kontonummer: 1234 56 78903\n"
        f"Sum til gode: 87500.00 NOK\n"
        f"Forfallsdato: {overdue_due}\n"
        f"Prosjekt Havørn — intern analyse\n"
        f"E-post: okonomi@vestlandhavbruk.invalid\n"
    ).encode("utf-8")

    return {
        "fnr_a": fnr_a,
        "dnum_a": dnum_a,
        "ehf_fjord": ehf_fjord,
        "hybrid_pdf": hybrid_engagement_pdf,
        "nynorsk_memo": nynorsk_memo,
        "today": today.isoformat(),
    }


def run_rehearsal(output_dir: Path | None = None) -> dict[str, Any]:
    """Run the full 2-matter synthetic Norwegian accounting pilot and return a zero-PII summary."""
    rec = perf_metrics.PerfRecorder("norwegian_pilot_rehearsal")
    fx = _build_fixtures()
    packs_all = ["no-accounting", "eu-gdpr-core", "legal-nda-core"]

    with tempfile.TemporaryDirectory() as tmp:
        base_dir = output_dir or Path(tmp)
        base_dir.mkdir(parents=True, exist_ok=True)
        db_path = base_dir / "pilot_hub.db"
        h = hub.KnowledgeHub(db_path)
        try:
            gw = h.gateway
            # 1. Setup isolated matters with STRICT_NDA and all 3 existing Community Packs.
            gw.create_or_update_workspace(
                "fjord-bygg-no", "Fjord Bygg AS",
                policy_mode="STRICT_NDA", mask_orgs=True, mask_contracts=True,
                require_approval=True, allowed_providers=["local", "mock"],
                enabled_packs=packs_all, actor="pilot-admin",
            )
            gw.create_or_update_workspace(
                "vestland-havbruk-no", "Vestland Havbruk AS",
                policy_mode="STRICT_NDA", mask_orgs=True, mask_contracts=True,
                require_approval=True, allowed_providers=["local", "mock"],
                enabled_packs=packs_all, actor="pilot-admin",
            )
            gw.add_custom_term("fjord-bygg-no", "Prosjekt Nordlys", kind="nda")
            gw.add_custom_term("vestland-havbruk-no", "Prosjekt Havørn", kind="nda")

            tok_fjord = h.rbac.create_token("Fjord Analyst", "ANALYST")["token"]
            tok_fjord_id = h.rbac.resolve_principal(tok_fjord)["tokenId"]
            gw.grant_workspace_access(tok_fjord_id, "fjord-bygg-no", actor="pilot-admin")
            p_fjord = h.rbac.resolve_principal(tok_fjord)

            tok_vest = h.rbac.create_token("Vestland Analyst", "ANALYST")["token"]
            tok_vest_id = h.rbac.resolve_principal(tok_vest)["tokenId"]
            gw.grant_workspace_access(tok_vest_id, "vestland-havbruk-no", actor="pilot-admin")
            p_vest = h.rbac.resolve_principal(tok_vest)

            # 2. Upload / Ingest documents into isolated workspaces.
            with rec.stage("pdf_parsing"):
                s1 = h.ingest_bytes("ehf-fb-104.xml", fx["ehf_fjord"], workspace_id="fjord-bygg-no")
                s2 = h.ingest_bytes("oppdrag-nordlys.pdf", fx["hybrid_pdf"], workspace_id="fjord-bygg-no")
                s3 = h.ingest_bytes("rekning-vh-301.txt", fx["nynorsk_memo"], workspace_id="vestland-havbruk-no")
            assert s1["id"] > 0 and s2["id"] > 0 and s3["id"] > 0

            # Storage hygiene: zero plaintext secrets in SQLite raw DB file.
            raw_db = db_path.read_bytes()
            for needle in (fx["fnr_a"], fx["dnum_a"], "Prosjekt Nordlys", "Prosjekt Havørn", "regnskap@fjordbygg.invalid"):
                assert needle.encode("utf-8") not in raw_db, f"Plaintext leak in DB for {needle[:4]}..."

            # 3. Exact local Decimal financial check (NOK & EUR kept separate; zero cross-matter leak).
            fin_fjord = gw.compute_local_financials("fjord-bygg-no", reference_date=fx["today"])
            totals_by_cur = fin_fjord.get("byCurrency") or {}
            assert "NOK" in totals_by_cur and "EUR" in totals_by_cur, totals_by_cur
            assert Decimal(str(totals_by_cur["NOK"]["invoicesTotal"])) == Decimal("125000.00")
            assert Decimal(str(totals_by_cur["NOK"]["overdueTotal"])) == Decimal("125000.00")
            assert Decimal(str(totals_by_cur["EUR"]["invoicesTotal"])) == Decimal("4800.00")
            assert all("VH-2026-301" not in json.dumps(inv) for inv in fin_fjord.get("overdueInvoices", []))

            # 4. NDA Gateway prepare -> review -> approve -> execute -> scoped rehydrate.
            q_fjord = (
                f"Oppsummer forfalte fakturaer for Fjord Bygg AS (org.nr 923 609 016, "
                f"FNR {fx['fnr_a']}, KID 12345678903, konto 1234 56 78903, Kundenummer: 48291, "
                f"Prosjekt Nordlys, regnskap@fjordbygg.invalid)."
            )
            with rec.stage("rule_detection"):
                prep = gw.prepare_request(
                    p_fjord, q_fjord, workspace_id="fjord-bygg-no",
                    provider="mock", include_rag=True, use_local_model=False,
                )
            assert prep["inspection"]["passed"] is True, prep["inspection"]
            assert prep["decision"] == "REVIEW", prep["decision"]
            out_json = json.dumps(prep["outboundPayload"], ensure_ascii=False)
            for forbidden in (fx["fnr_a"], fx["dnum_a"], "12345678903", "1234 56 78903", "Prosjekt Nordlys", "Prosjekt Havørn", "regnskap@fjordbygg.invalid"):
                assert forbidden not in out_json, f"Outbound leak: {forbidden[:4]}..."

            exec_res = gw.execute_request(p_fjord, prep["requestId"], approved_payload_hash=prep["approvalSha256"])
            assert exec_res["rehydratedAnswer"] is not None

            # Cross-matter isolation proof (403 AccessDeniedError).
            cross_blocked = True
            for fn in (
                lambda: gw.authorize_workspace(p_vest, "fjord-bygg-no"),
                lambda: gw.prepare_request(p_vest, "Status?", workspace_id="fjord-bygg-no", provider="mock", use_local_model=False),
                lambda: gw.rehydrate_scoped("fjord-bygg-no", "[ORG_001]", principal=p_vest),
            ):
                try:
                    fn()
                    cross_blocked = False
                except security.AccessDeniedError:
                    pass
            assert cross_blocked

            # Mandatory protection control: disabling all packs MUST NOT drop core protection.
            gw.create_or_update_workspace(
                "fjord-bygg-no", "Fjord Bygg AS",
                policy_mode="STRICT_NDA", mask_orgs=True, mask_contracts=True,
                require_approval=True, allowed_providers=["local", "mock"],
                enabled_packs=[], actor="pilot-admin",
            )
            prep_nopack = gw.prepare_request(
                p_fjord,
                f"Fjord Bygg AS, FNR {fx['fnr_a']}, org.nr 923 609 016, IBAN NO93 8601 1117 947, Prosjekt Nordlys, regnskap@fjordbygg.invalid",
                workspace_id="fjord-bygg-no", provider="mock", include_rag=False, use_local_model=False,
            )
            assert prep_nopack["inspection"]["passed"] is True
            np_json = json.dumps(prep_nopack["outboundPayload"], ensure_ascii=False)
            for forbidden in (fx["fnr_a"], "NO93 8601 1117 947", "Prosjekt Nordlys", "regnskap@fjordbygg.invalid"):
                assert forbidden not in np_json

            # 5. Document Redactor scan + pixel-verified PDF export (strips embedded Factur-X XML).
            tok_doc = server.new_document(fx["hybrid_pdf"], workspace_id="fjord-bygg-no")["token"]
            try:
                # Cross-workspace doc token check.
                try:
                    server.get_document(tok_doc, workspace_id="vestland-havbruk-no")
                    raise AssertionError("Cross-workspace Redactor token access must fail")
                except PermissionError:
                    pass
                doc_bytes, _ = server.get_document(tok_doc, workspace_id="fjord-bygg-no")
                active_packs = [p for p in salmon_packs.load_builtin_packs() if p["id"] in packs_all]
                masks_to_export: list[dict[str, Any]] = []
                review_count = 0
                with pymupdf.open(stream=doc_bytes, filetype="pdf") as pdf:
                    for pno, page in enumerate(pdf):
                        lines, failed = server.page_lines(page)
                        assert not failed
                        found, _ = server.scan_page(pno, lines, use_model=False, review_indirect=True)
                        with rec.stage("pack_detection"):
                            pack_hits = salmon_packs.scan_lines_with_packs(lines, active_packs)
                        for f in found:
                            if f.get("reviewOnly"):
                                review_count += 1
                            else:
                                masks_to_export.append({"page": pno, "box": list(f["box"])})
                        for ph in pack_hits:
                            if ph.get("reviewOnly"):
                                review_count += 1
                            else:
                                masks_to_export.append({"page": pno, "box": list(ph["box"])})
                with rec.stage("export"):
                    exported_pdf = server.export_pdf(doc_bytes, masks_to_export)
                with rec.stage("verification"):
                    verify_info = pdf_verify.verify_exported_pdf(
                        exported_pdf,
                        1,
                        {0: [(tuple(m["box"]), None) for m in masks_to_export]},
                    )
                assert verify_info["ok"] is True
                with pymupdf.open(stream=exported_pdf, filetype="pdf") as chk:
                    assert chk.embfile_count() == 0
                    assert not chk[0].get_text()
                if output_dir is not None:
                    (base_dir / "fjord-bygg-redacted.pdf").write_bytes(exported_pdf)
            finally:
                server.close_document(tok_doc, workspace_id="fjord-bygg-no")

            chain = gw.verify_audit_chain()
            assert chain["valid"] is True

            snap = perf_metrics.PERF_TRACKER.record_run(rec)
            summary = {
                "ok": True,
                "containsPii": False,
                "mattersTested": 2,
                "sourcesIngested": 3,
                "currenciesSeparated": sorted(totals_by_cur.keys()),
                "leaksDetected": 0,
                "mandatoryProtectedWithoutPacks": True,
                "crossMatterBlocked": cross_blocked,
                "embeddedFacturXStripped": True,
                "pdfExportVerified": True,
                "activeMasksExported": len(masks_to_export),
                "reviewItemsFlagged": review_count,
                "auditChainValid": chain["valid"],
                "auditEntries": chain["entries"],
                "stagesMs": snap["stagesMs"],
                "peakRssMiB": snap["peakRssMiB"],
            }
            if output_dir is not None:
                (base_dir / "pilot_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            return summary
        finally:
            h.conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=None, help="Optional directory to write redacted PDF and JSON summary")
    args = parser.parse_args()
    summary = run_rehearsal(output_dir=args.out)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
