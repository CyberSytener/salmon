"""Safe XXE-blocking parser for Norwegian EHF 3.0 / Peppol BIS 3.0 (UBL 2.1)
and Factur-X / ZUGFeRD (CII CrossIndustryInvoice) e-invoices, including hybrid PDF
embedded XML extraction with exact Decimal monetary values.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re
from typing import Any
import xml.etree.ElementTree as ET

import pymupdf

MAX_XML_BYTES = 5 * 1024 * 1024
MAX_XML_DEPTH = 32

_FORBIDDEN_XML_RE = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b|\bSYSTEM\b|\bPUBLIC\b", re.IGNORECASE)


class EInvoiceError(ValueError):
    """Raised when an e-invoice XML violates safety bounds or cannot be parsed."""


def _local(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _check_xml_safety(raw: bytes) -> None:
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise EInvoiceError("EMPTY_XML")
    if len(raw) > MAX_XML_BYTES:
        raise EInvoiceError("XML_TOO_LARGE")
    if _FORBIDDEN_XML_RE.search(raw):
        raise EInvoiceError("XML_DTD_OR_ENTITY_FORBIDDEN")


def _check_depth(elem: ET.Element, depth: int = 0) -> None:
    if depth > MAX_XML_DEPTH:
        raise EInvoiceError("XML_DEPTH_EXCEEDED")
    for child in elem:
        _check_depth(child, depth + 1)


def _find_text(elem: ET.Element | None, *local_path: str) -> str:
    cur = elem
    for step in local_path:
        if cur is None:
            return ""
        nxt = None
        for child in cur:
            if _local(child.tag) == step:
                nxt = child
                break
        cur = nxt
    return (cur.text or "").strip() if cur is not None else ""


def _find_child(elem: ET.Element | None, local_name: str) -> ET.Element | None:
    if elem is None:
        return None
    for child in elem:
        if _local(child.tag) == local_name:
            return child
    return None


def _to_decimal(raw: str) -> Decimal | None:
    clean = (raw or "").strip().replace(",", ".")
    if not clean:
        return None
    try:
        return Decimal(clean)
    except InvalidOperation:
        return None


def _parse_ubl(root: ET.Element) -> dict[str, Any]:
    invoice_id = _find_text(root, "ID")
    issue_date = _find_text(root, "IssueDate")
    due_date = _find_text(root, "DueDate")
    currency = _find_text(root, "DocumentCurrencyCode") or "NOK"
    profile_id = _find_text(root, "ProfileID")
    customization = _find_text(root, "CustomizationID")

    supplier_party = _find_child(_find_child(root, "AccountingSupplierParty"), "Party")
    customer_party = _find_child(_find_child(root, "AccountingCustomerParty"), "Party")
    supplier_name = _find_text(supplier_party, "PartyName", "Name") or _find_text(
        supplier_party, "PartyLegalEntity", "RegistrationName"
    )
    supplier_org = _find_text(supplier_party, "PartyLegalEntity", "CompanyID") or _find_text(
        supplier_party, "EndpointID"
    )
    customer_name = _find_text(customer_party, "PartyName", "Name") or _find_text(
        customer_party, "PartyLegalEntity", "RegistrationName"
    )
    customer_org = _find_text(customer_party, "PartyLegalEntity", "CompanyID") or _find_text(
        customer_party, "EndpointID"
    )

    pm = _find_child(root, "PaymentMeans")
    kid = _find_text(pm, "PaymentID")
    iban_or_konto = _find_text(pm, "PayeeFinancialAccount", "ID")

    monetary = _find_child(root, "LegalMonetaryTotal")
    tax_total = _find_child(root, "TaxTotal")
    net_amount = _to_decimal(_find_text(monetary, "TaxExclusiveAmount"))
    tax_amount = _to_decimal(_find_text(tax_total, "TaxAmount"))
    gross_amount = _to_decimal(_find_text(monetary, "TaxInclusiveAmount")) or _to_decimal(
        _find_text(monetary, "PayableAmount")
    )
    if currency == "NOK":
        for child_name in ("PayableAmount", "TaxInclusiveAmount"):
            node = _find_child(monetary, child_name)
            if node is not None and node.attrib.get("currencyID"):
                currency = node.attrib["currencyID"].strip().upper()
                break

    standard = "EHF_3.0" if ("ehf" in customization.lower() or "peppol" in customization.lower() or "peppol" in profile_id.lower()) else "UBL_2.1"
    return {
        "standard": standard,
        "documentType": _local(root.tag),
        "invoiceId": invoice_id,
        "issueDate": issue_date,
        "dueDate": due_date,
        "currency": currency,
        "supplier": {"name": supplier_name, "orgNumber": supplier_org},
        "customer": {"name": customer_name, "orgNumber": customer_org},
        "kid": kid,
        "bankAccount": iban_or_konto,
        "netAmount": net_amount,
        "taxAmount": tax_amount,
        "grossAmount": gross_amount,
        "provenance": "xml:einvoice",
    }


def _parse_cii(root: ET.Element) -> dict[str, Any]:
    exch = _find_child(root, "ExchangedDocument")
    invoice_id = _find_text(exch, "ID")
    issue_raw = _find_text(exch, "IssueDateTime", "DateTimeString")
    issue_date = f"{issue_raw[0:4]}-{issue_raw[4:6]}-{issue_raw[6:8]}" if len(issue_raw) == 8 and issue_raw.isdigit() else issue_raw

    txn = _find_child(root, "SupplyChainTradeTransaction")
    agr = _find_child(txn, "ApplicableHeaderTradeAgreement")
    deliv = _find_child(txn, "ApplicableHeaderTradeSettlement")
    currency = _find_text(deliv, "InvoiceCurrencyCode") or "EUR"

    seller = _find_child(agr, "SellerTradeParty")
    buyer = _find_child(agr, "BuyerTradeParty")
    seller_name = _find_text(seller, "Name")
    seller_tax = _find_text(seller, "SpecifiedTaxRegistration", "ID")
    buyer_name = _find_text(buyer, "Name")
    buyer_tax = _find_text(buyer, "SpecifiedTaxRegistration", "ID")

    pm = _find_child(deliv, "SpecifiedTradeSettlementPaymentMeans")
    iban = _find_text(pm, "PayeePartyCreditorFinancialAccount", "IBANID")
    kid = _find_text(deliv, "PaymentReference")
    due_raw = _find_text(deliv, "SpecifiedTradePaymentTerms", "DueDateDateTime", "DateTimeString")
    due_date = f"{due_raw[0:4]}-{due_raw[4:6]}-{due_raw[6:8]}" if len(due_raw) == 8 and due_raw.isdigit() else due_raw

    summ = _find_child(deliv, "SpecifiedTradeSettlementHeaderMonetarySummation")
    net_amount = _to_decimal(_find_text(summ, "TaxBasisTotalAmount"))
    tax_amount = _to_decimal(_find_text(summ, "TaxTotalAmount"))
    gross_amount = _to_decimal(_find_text(summ, "GrandTotalAmount")) or _to_decimal(
        _find_text(summ, "DuePayableAmount")
    )

    return {
        "standard": "FACTUR_X_CII",
        "documentType": "CrossIndustryInvoice",
        "invoiceId": invoice_id,
        "issueDate": issue_date,
        "dueDate": due_date,
        "currency": currency,
        "supplier": {"name": seller_name, "orgNumber": seller_tax},
        "customer": {"name": buyer_name, "orgNumber": buyer_tax},
        "kid": kid,
        "bankAccount": iban,
        "netAmount": net_amount,
        "taxAmount": tax_amount,
        "grossAmount": gross_amount,
        "provenance": "xml:einvoice",
    }


def parse_einvoice_xml(raw: bytes) -> dict[str, Any]:
    """Parse EHF 3.0 / Peppol BIS 3.0 (UBL 2.1) or Factur-X / ZUGFeRD (CII) safely."""
    _check_xml_safety(raw)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise EInvoiceError(f"XML_PARSE_ERROR:{type(exc).__name__}")
    _check_depth(root)
    local_root = _local(root.tag)
    if local_root in ("Invoice", "CreditNote"):
        return _parse_ubl(root)
    if local_root == "CrossIndustryInvoice":
        return _parse_cii(root)
    raise EInvoiceError("UNSUPPORTED_EINVOICE_ROOT")


def extract_hybrid_pdf_einvoices(pdf_bytes: bytes) -> list[dict[str, Any]]:
    """Detect and safely parse Factur-X / ZUGFeRD / UBL XML attachments embedded in a PDF."""
    if not pdf_bytes.startswith(b"%PDF-"):
        return []
    found: list[dict[str, Any]] = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for name in doc.embfile_names():
            low = name.lower()
            if not (low.endswith(".xml") or "factur-x" in low or "zugferd" in low or "ehf" in low):
                continue
            raw = doc.embfile_get(name)
            try:
                parsed = parse_einvoice_xml(raw)
                parsed["attachmentName"] = name
                found.append(parsed)
            except EInvoiceError:
                continue
    return found


def format_einvoice_text(inv: dict[str, Any]) -> str:
    """Render canonical text lines for indexing/PII masking while preserving exact Decimal values."""
    parts = [
        f"E-Invoice ({inv['standard']}): {inv['invoiceId']}",
        f"Issue date: {inv['issueDate']} | Due date: {inv['dueDate']}",
        f"Supplier: {inv['supplier'].get('name', '')} | Org.nr: {inv['supplier'].get('orgNumber', '')}",
        f"Customer: {inv['customer'].get('name', '')} | Org.nr: {inv['customer'].get('orgNumber', '')}",
    ]
    if inv.get("kid"):
        parts.append(f"KID: {inv['kid']}")
    if inv.get("bankAccount"):
        parts.append(f"Bank account: {inv['bankAccount']}")
    if inv.get("grossAmount") is not None:
        parts.append(
            f"Net: {inv.get('netAmount')} {inv['currency']} | "
            f"Tax: {inv.get('taxAmount')} {inv['currency']} | "
            f"Total: {inv.get('grossAmount')} {inv['currency']}"
        )
    return "\n".join(parts)
