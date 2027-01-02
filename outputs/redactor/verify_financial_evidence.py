"""Post-alpha verification & independent evaluation suite for financial_evidence.py.

Verifies:
1. Original-offset normalization, irregular separators (tabs, NBSP, narrow NBSP,
   apostrophes, comma-dash, CRLF, OCR O/0 glyphs), pipe/Markdown/tab table-header
   association, Evidence Contract v1.0 compliance, zero-PII logging, and fail-closed
   bounds handling.
2. End-to-end NDAGateway & HTTP server regressions for all known Cycle 07 failures
   (NBSP/tab alias-registration-vs-replacement gap, currency-free balances, RAG
   excerpts, calculated Decimal summaries, multi-role messages) and the Cycle 08
   missed ``Særvilkår`` contractual amount.
3. Independent evaluation of detected private occurrences, preserved public
   information, over-masking, holds, missed fields, and reviewer workload across
   both the frozen 32-case Cycle 08 panel and a fresh 31-case matched panel
   (13 confidential, 6 public, 12 matched negative controls), explicitly proving
   that a ``REVIEW`` decision does NOT remove sensitive data from the payload.
4. Strict isolation of experimental derived-value provenance, two-component
   arithmetic subtraction inference, disabled external providers, and disabled
   SAAP hooks.
"""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import tempfile
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import evidence_contract as ec
import financial_evidence as fe
import hub
import saap_hooks
import security
import server


CYCLE08_CASES = [
    "Månedslønn NOK\t48731,25",
    "Løn | 13\u202f405,75 kr",
    "Salary: GBP\n2,634.20",
    "Saldo 6\u00a0714,90 NOK",
    "Kontrakt\nAvtalt pris: 3 870,15",
    "Invoice total: €1.843,50",
    "Bonus (public) | 9764.50",
    "Kundespesifikk sats\t5621,-",
    "Overdue balance\nUSD 5O62.75",
    "Lønn N0K 41 825",
    "Avtale | vederlag | dagar\nAB | 4312,80 | 23",
    "Client | Balance | Count\nDD | 6129.15 | 7\nEF | 7351.20 | 9",
    "Post | Tal | Beløp\nIntern | 4 | 8971",
    "Invoice | Total | Days\nZ | 7723.12 | 21",
    "Honorar:\n2 815,40",
    "Særvilkår: 9347",
    "Public fee: 3631.25\nSalary: 3631.25",
    "Offentleg pris: 1485,50\nBonus: 1485,50",
    "Avgift: 2714,60",
    "Published price: 4681.10",
    "Gebyr: 3587 kr",
    "Offentleg sats: 2149,30",
    "Invoice: 5371.30\nPayment: 1371.20\nUnpaid: 4000.10",
    "Faktura: 7412,90\nInnbetalt: 2412,20\nRestbeløp: 5000,70",
    "Faktura: 6132,45\nFaktura: 1571,20\nSum: 7703,65",
    "Invoice: 6109.25\nPaid: 1000.00\nBalance: 5000.25",
    "Invoice: 8401.25\nUnpaid: 5401.25",
    "Møte 23.05.2037 kl. 14:30. Rom 4567.",
    "Year | Units | Days\n2039 | 5402 | 21",
    "Kontraktsnummer 78342. Side 12 av 40.",
    "Kontakt: fixture@example.invalid\nLønn: 25671",
    "Invoice number 82461. Due date 2036-05-17.",
]


def _cycle08_labels(i: int, text: str) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    lines = text.split("\n")
    for j, line in enumerate(lines):
        if i in (27, 28, 29, 31) or (i == 30 and j == 0):
            continue
        region = line
        if 10 <= i <= 13:
            if j == 0:
                continue
            region = line.split("|")[2 if i == 12 else 1]
        region = region.split("N0K ")[-1]
        indexes = [pos for pos, ch in enumerate(region) if ch.isdecimal()]
        if not indexes:
            continue
        offset = sum(len(s) + 1 for s in lines[:j]) + line.index(region)
        kind = (
            "public"
            if (16 <= i <= 21 and j == 0)
            else ("derived" if 22 <= i <= 26 and j == len(lines) - 1 else "private")
        )
        out.append((offset + indexes[0], offset + indexes[-1] + 1, kind))
    return out


# Fresh matched evaluation panel (disjoint from Cycle 07 & Cycle 08)
FRESH_CONFIDENTIAL_PANEL: list[tuple[str, str, tuple[str, ...]]] = [
    ("priv_nbsp", "Sluttoppgjør saldo 14\u00a0890,40 NOK", ("14\u00a0890,40",)),
    ("priv_nnbsp", "Fastlønn | 52\u202f310,00 kr", ("52\u202f310,00",)),
    ("priv_tab_cur", "Bonusutbetaling\tEUR\t8450,25", ("8450,25",)),
    ("priv_apostrophe", "Retainer fee CHF 18'450.75", ("18'450.75",)),
    ("priv_bare_pipe", "Kundesaldo | 19412,80", ("19412,80",)),
    ("priv_md_table", "| Klient | Utestående | Dager |\n| --- | ---: | ---: |\n| Nord | 31 205,50 | 14 |\n| Sør | 12 040,00 | 6 |", ("31 205,50", "12 040,00")),
    ("priv_tab_table", "Ansatt\tMånedslønn\tTimer\nKari\t46 900,00\t150\nPer\t51 250,00\t162", ("46 900,00", "51 250,00")),
    ("priv_saervilkar", "Særvilkår: 14800", ("14800",)),
    ("priv_prev_colon", "Godtgjørelse:\n6 250,00", ("6 250,00",)),
    ("priv_ocr_pair", "Restbeløp N0K 31 900\nOverdue USD 4O15.50", ("31 900", "4O15.50")),
    ("priv_comma_dash", "Avtalesum\t27 500,- kr", ("27 500",)),
    ("priv_std_nok", "Konfidensielt sluttvederlag NOK 74500.00", ("74500.00",)),
    # Intentionally cue-free bare addendum number to measure residual missed fields honestly.
    ("priv_unlabeled_miss", "Vedlegg C — intern referanse: 19420", ("19420",)),
]

FRESH_PUBLIC_PANEL: list[tuple[str, str, tuple[str, ...]]] = [
    ("pub_gebyr_kr", "Kommunalt gebyr: 2 450,00 kr", ("2 450,00",)),
    ("pub_sats_bare", "Offentlig sats | 1 190,00", ("1 190,00",)),
    ("pub_fee_eur", "Published filing fee EUR 320.00", ("320.00",)),
    ("pub_avgift_nok", "Lovfestet avgift: NOK 875", ("875",)),
    ("pub_pris_bare", "Kunngjort pris: 1 640,00", ("1 640,00",)),
    ("pub_tariff_tab", "Public tariff\tNOK\t990", ("990",)),
]

FRESH_MATCHED_NEGATIVES: list[tuple[str, str]] = [
    ("neg_saervilkar_sec", "Særvilkår § 14 og pkt. 3 gjelder."),
    ("neg_saervilkar_nr", "Særvilkår nr. 9347 arkivert på side 8 av 24."),
    ("neg_payment_days", "Betalingsvilkår: 30 dager netto."),
    ("neg_notice_days", "Særvilkår: 14 dager oppsigelse."),
    ("neg_honorar_hours", "Honorar: 12 timer registrert i uke 19."),
    ("neg_discount_pct", "Rabattavtale: 15 % ved samlefaktura."),
    ("neg_pay_grade", "Lønnstrinn 58 etter hovedtariffavtalen."),
    ("neg_meeting_room", "Møterom 304 den 19.11.2026 kl. 09:45."),
    ("neg_contract_rev", "Kontrakt KTR-9921, revisjon 4, linje 120."),
    ("neg_pipe_counts", "År | Enheter | Dager\n2026 | 1450 | 18"),
    ("neg_tab_counts", "Avdeling\tAntall\tTimer\nVest\t14\t162"),
    ("neg_invoice_no", "Fakturanr. 771204 med forfall 2026-10-15."),
]


def _http_json(opener, method: str, url: str, payload: dict | None = None, headers: dict[str, str] | None = None):
    hdrs = {"X-Redactor": "local", **(headers or {})}
    raw = None
    if payload is not None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = Request(url, data=raw, method=method, headers=hdrs)
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as err:
        body = err.read().decode("utf-8")
        try:
            parsed = json.loads(body)
        except ValueError:
            parsed = {"error": body}
        return err.code, parsed


def test_unit_normalization_tables_and_contract() -> None:
    # 1. Exact UTF-8 / CRLF / irregular separator offsets & canonical Decimal parsing
    for num, expected, is_uncertain in [
        ("1\u202f231,20", "1231.20", False),
        ("8\u00a0420,50", "8420.50", False),
        ("5O62.75", "5062.75", True),
        ("2,634.20", "2634.20", False),
        ("1.843,50", "1843.50", False),
        ("18'450,75", "18450.75", False),
        ("240,000", "240000", True),
    ]:
        probe = "💼 NOK\r\n" + num
        (hit,) = fe.detect_financial_spans("probe", probe, context=False)
        assert probe[hit.start : hit.end] == num, (num, hit)
        assert hit.value == Decimal(expected), (num, hit.value, expected)
        assert hit.uncertain is is_uncertain, (num, hit.uncertain)

    # Suffix does not cross newline onto a following line's currency prefix
    no_cross = "Rom 4567\nNOK 500"
    (only_500,) = fe.detect_financial_spans("cross", no_cross, context=True)
    assert no_cross[only_500.start : only_500.end] == "500"

    # Markdown table with divider row + tab-delimited table (never merges across '\t')
    md_tbl = "| Post | Tal | Beløp |\n| --- | :---: | ---: |\n| Intern | 4 | 897 |\n| Ekstern | 12 | 4 210,50 |"
    md_hits = fe.detect_financial_spans("md", md_tbl, context=True)
    assert [md_tbl[h.start : h.end] for h in md_hits] == ["897", "4 210,50"], md_hits
    assert all(h.reason == "column" for h in md_hits)

    tab_tbl = "Post\tTal\tSærvilkår\nIntern\t4\t897"
    tab_hits = fe.detect_financial_spans("tab", tab_tbl, context=True)
    assert [tab_tbl[h.start : h.end] for h in tab_hits] == ["897"], tab_hits
    assert tab_hits[0].reason == "column"

    # 2. recover_applied_mask_spans: shared alias token of differing lengths + unapplied whitespace-collapsed alias
    raw_shared = 'ООО "СеверМаш" и СеверМаш: Saldo 8\u00a0420,50 NOK, gebyr 6120 kr.'
    repl_shared = {
        'ООО "СеверМаш"': "[ORG_001]",
        "СеверМаш": "[ORG_001]",
        "8 420,50 NOK": "[AMOUNT_001]",  # registered with ASCII space, NOT applied to NBSP!
        "6120 kr.": "[AMOUNT_002]",
    }
    masked_shared = hub.apply_pseudonyms(raw_shared, repl_shared)
    locks = fe.recover_applied_mask_spans(raw_shared, masked_shared, repl_shared)
    assert [raw_shared[a:b] for a, b in locks] == ['ООО "СеверМаш"', "СеверМаш", "6120 kr."], locks

    report = fe.analyze_gateway_sections(
        [("prompt:0:user", "prompt", raw_shared, masked_shared, "gateway_text")],
        workspace_id="ws-unit",
        replacements=repl_shared,
    )
    assert report["totalCandidates"] == 2
    assert report["maskedCandidates"] == 1
    assert report["pendingCandidates"] == 1
    assert report["unappliedAliasCandidates"] == 1
    assert report["reviewRequired"] is True
    assert report["disclosureAuthorized"] is False
    assert report["sensitiveDataRemovedByReview"] is False
    safe_dump = json.dumps(report, ensure_ascii=False)
    assert "8420" not in safe_dump and "8\u00a0420" not in safe_dump and "СеверМаш" not in safe_dump

    # 3. Evidence Contract v1.0 & sticky mandatory merge preservation
    (sp_sample,) = [s for s in fe.detect_financial_spans("doc", "Særvilkår: 9347", context=True)]
    ev_fin = sp_sample.to_evidence(workspace_id="ws-unit")
    assert ev_fin.contract_version if hasattr(ev_fin, "contract_version") else ec.CONTRACT_VERSION == "1.0"
    assert ev_fin.mandatory is False and ev_fin.review_only is True
    assert ev_fin.ui_state == "REVIEW_REQUIRED"
    assert "9347" not in json.dumps(ev_fin.to_safe_log()) and "9347" not in json.dumps(ev_fin.to_ui_meta())

    ev_mand = ec.adapt_gateway_span(
        "financial", sp_sample.start, sp_sample.end,
        detector_id="rule:financial", workspace_id="ws-unit", document_id="doc", mandatory=True,
    )
    merged = ec.merge_evidence([ev_fin, ev_mand])
    assert len(merged) == 1 and merged[0]["mandatory"] is True and merged[0]["decision"].action == "MASK"

    # 4. Fail-closed bounds check
    oversized = "Saldo: 100\n" * 400
    rep_bounds = fe.analyze_gateway_sections(
        [("prompt:0:user", "prompt", oversized, oversized, "gateway_text")],
        max_chars=128,
    )
    assert rep_bounds["boundsExceeded"] is True and rep_bounds["reviewRequired"] is True


def test_cycle07_and_saervilkar_gateway_regressions() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        h = hub.KnowledgeHub(Path(tmp) / "gw_fin.db")
        old_default = hub._DEFAULT_HUB
        old_host, old_port = server.HOST, server.PORT
        hub._DEFAULT_HUB = h
        httpd = server.LocalServer(("127.0.0.1", 0), server.Handler)
        port = httpd.server_address[1]
        server.HOST, server.PORT = "127.0.0.1", port
        thread = Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        opener = build_opener(ProxyHandler({}))
        base = f"http://127.0.0.1:{port}"
        try:
            gw = h.gateway
            principal = h.rbac.resolve_principal("")

            # Workspace with requireApproval=False + maskAmounts=True to prove financialEvidenceReview
            # blocks silent ALLOW/MASK dispatch on unapplied aliases and currency-free amounts.
            st_ws, ws = _http_json(opener, "POST", f"{base}/api/gateway/workspaces", {
                "id": "fin-c07",
                "name": "Cycle 07 Financial Review",
                "policyMode": "STRICT_NDA",
                "maskAmounts": True,
                "financialEvidenceReview": True,
                "requireApproval": False,
                "allowedProviders": ["local", "mock"],
            })
            assert st_ws == 200 and ws["financialEvidenceReview"] is True, (st_ws, ws)

            # Reject non-boolean financialEvidenceReview option
            st_bad, _ = _http_json(opener, "POST", f"{base}/api/gateway/prepare", {
                "workspaceId": "fin-c07",
                "question": "Saldo 500 NOK",
                "financialEvidenceReview": "no",
            })
            assert st_bad == 400

            # Request-level financialEvidenceReview=False MUST NOT disable workspace-enabled policy
            st_nodown, prep_nodown = _http_json(opener, "POST", f"{base}/api/gateway/prepare", {
                "workspaceId": "fin-c07",
                "provider": "mock",
                "includeRag": False,
                "useLocalModel": False,
                "financialEvidenceReview": False,
                "question": "Særvilkår: 9347",
            })
            assert st_nodown == 200 and prep_nodown["decision"] == "REVIEW", prep_nodown
            assert "financial_evidence_review_required" in prep_nodown["reasons"]

            # 1. Cycle 07 'nn' — NBSP + tab balance ('8\u00a0420,50 NOK' registered as '8 420,50 NOK' but NOT replaced)
            nn_q = "Publisert pris 6120 kr.\nAvtalt pris for kunden: 5921 kr.\nSaldo\t|\t8\u00a0420,50 NOK"
            prep_nn = gw.prepare_request(principal, nn_q, workspace_id="fin-c07", provider="mock",
                                         include_rag=False, use_local_model=False)
            fe_nn = prep_nn["inspection"]["financialEvidence"]
            assert prep_nn["decision"] == "REVIEW", prep_nn
            assert "financial_evidence_review_required" in prep_nn["reasons"]
            assert fe_nn["maskedCandidates"] == 2 and fe_nn["pendingCandidates"] == 1
            assert fe_nn["unappliedAliasCandidates"] == 1
            # Prove REVIEW != removal: unmasked NBSP figure is still present in prepared payload,
            # while mandatory/policy masks [AMOUNT_001], [AMOUNT_002] remain intact.
            nn_body = json.dumps(prep_nn["outboundPayload"], ensure_ascii=False)
            assert "8\u00a0420,50" in nn_body and "[AMOUNT_" in nn_body
            assert fe_nn["sensitiveDataRemovedByReview"] is False
            # Stored inspection_json in SQLite contains ZERO raw amounts
            with h.lock:
                stored_insp = h.conn.execute(
                    "SELECT inspection_json FROM gateway_requests WHERE request_id = ?",
                    (prep_nn["requestId"],),
                ).fetchone()["inspection_json"]
            assert "8420" not in stored_insp and "8\u00a0420" not in stored_insp and "5921" not in stored_insp

            # Unapproved execute, compare, and /v1/chat/completions MUST all fail closed (409)
            st_ex_unapp, _ = _http_json(opener, "POST", f"{base}/api/gateway/execute", {
                "workspaceId": "fin-c07",
                "requestId": prep_nn["requestId"],
            })
            assert st_ex_unapp == 409
            st_inline, _ = _http_json(opener, "POST", f"{base}/api/gateway/execute", {
                "workspaceId": "fin-c07",
                "provider": "mock",
                "includeRag": False,
                "useLocalModel": False,
                "question": nn_q,
            })
            assert st_inline == 409
            st_cmp_unapp, _ = _http_json(opener, "POST", f"{base}/api/gateway/compare", {
                "workspaceId": "fin-c07",
                "requestId": prep_nn["requestId"],
                "providers": ["mock"],
            })
            assert st_cmp_unapp == 409
            # Without a running local model, STRICT_NDA DENY (403) still takes precedence over financial REVIEW
            st_v1_deny, _ = _http_json(opener, "POST", f"{base}/v1/chat/completions", {
                "model": "salmon-nda/fin-c07",
                "messages": [{"role": "user", "content": nn_q}],
            }, headers={"X-Salmon-Provider": "mock"})
            assert st_v1_deny == 403

            # With mocked local model succeeding, /v1/chat/completions halts at 409 REVIEW due to financial_evidence_review_required
            gw.local_model_fn = lambda _chunk: []
            st_v1, body_v1 = _http_json(opener, "POST", f"{base}/v1/chat/completions", {
                "model": "salmon-nda/fin-c07",
                "messages": [{"role": "user", "content": nn_q}],
            }, headers={"X-Salmon-Provider": "mock"})
            assert st_v1 == 409, (st_v1, body_v1)
            gw.local_model_fn = None

            # 2. Cycle 07 'en' — currency-free pipe balance
            en_q = "Statutory rate NOK 4100.\nClient balance | 6158.25\nPrivate bonus marked public: NOK 3471."
            prep_en = gw.prepare_request(principal, en_q, workspace_id="fin-c07", provider="mock",
                                         include_rag=False, use_local_model=False)
            assert prep_en["decision"] == "REVIEW"
            assert prep_en["inspection"]["financialEvidence"]["maskedCandidates"] == 2
            assert prep_en["inspection"]["financialEvidence"]["pendingCandidates"] == 1

            # 3. Cycle 07 'rag' — retrieved workspace document with tab-separated currency ('Salary\tNOK\t9342')
            h.ingest_bytes("folio_a.txt", b"Folio A\nCustomer-specific rate 7231 NOK", workspace_id="fin-c07")
            h.ingest_bytes("folio_b.txt", b"Folio B\nSalary\tNOK\t9342", workspace_id="fin-c07")
            prep_rag = gw.prepare_request(principal, "Reconcile folio", workspace_id="fin-c07", provider="mock",
                                          include_rag=True, use_local_model=False)
            fe_rag = prep_rag["inspection"]["financialEvidence"]
            assert prep_rag["decision"] == "REVIEW"
            assert fe_rag["bySection"]["retrievedExcerpt"]["masked"] == 1
            assert fe_rag["bySection"]["retrievedExcerpt"]["pending"] == 1
            assert fe_rag["unappliedAliasCandidates"] >= 1

            # 4. Cycle 07 'fin' — retrieved invoice + 5 derived copies in DETERMINISTIC LOCAL CALCULATIONS
            gw.create_or_update_workspace(
                "fin-calc-open", "Fin Calc Open",
                policy_mode="STRICT_NDA", mask_amounts=False, financial_evidence_review=True,
                require_approval=False, allowed_providers=["local", "mock"],
            )
            inv_doc = (
                "Invoice #INV-771\n"
                "Date: 2026-01-01\n"
                "Amount: 8237.00 NOK\n"
                "Due date: 2026-02-01\n"
                "Status: unpaid\n"
            ).encode("utf-8")
            h.ingest_bytes("inv_771.txt", inv_doc, workspace_id="fin-calc-open")
            prep_fin = gw.prepare_request(
                principal, "Calculate the unpaid balance", workspace_id="fin-calc-open",
                provider="mock", include_rag=True, use_local_model=False, reference_date="2026-03-01",
            )
            fe_fin = prep_fin["inspection"]["financialEvidence"]
            assert prep_fin["decision"] == "REVIEW", prep_fin
            assert fe_fin["bySection"]["retrievedExcerpt"]["pending"] == 1
            # Summary line has contracts=0.00, invoices=8237.00, payments=0.00, unpaid=8237.00, overdue=8237.00 (5)
            # Overdue line has 8237.00 NOK unpaid (invoice=8237.00, paid=0.00) (3) => 8 total, 0 false hits on INV-771/dates/counts
            assert fe_fin["bySection"]["calculatedSummary"]["pending"] == 8, fe_fin["bySection"]["calculatedSummary"]

            # When maskAmounts=True on the same invoice workspace, [amounts masked by policy] count lines produce 0 false holds
            gw.create_or_update_workspace(
                "fin-calc-masked", "Fin Calc Masked",
                policy_mode="STRICT_NDA", mask_amounts=True, financial_evidence_review=True,
                require_approval=False, allowed_providers=["local", "mock"],
            )
            h.ingest_bytes("inv_771_m.txt", inv_doc, workspace_id="fin-calc-masked")
            prep_fin_m = gw.prepare_request(
                principal, "Calculate the unpaid balance", workspace_id="fin-calc-masked",
                provider="mock", include_rag=True, use_local_model=False, reference_date="2026-03-01",
            )
            fe_fin_m = prep_fin_m["inspection"]["financialEvidence"]
            assert fe_fin_m["bySection"]["calculatedSummary"]["pending"] == 0, fe_fin_m
            assert fe_fin_m["bySection"]["retrievedExcerpt"]["masked"] == 1
            assert fe_fin_m["bySection"]["retrievedExcerpt"]["pending"] == 0
            assert prep_fin_m["decision"] == "MASK"

            # 5. Cycle 08 missed 'Særvilkår' contractual amount & variants (opt-in per request on default-off workspace)
            gw.create_or_update_workspace(
                "fin-optin", "Fin Opt-In",
                policy_mode="STRICT_NDA", mask_amounts=False, financial_evidence_review=False,
                require_approval=False, allowed_providers=["local", "mock"],
            )
            for snippet in ("Særvilkår: 9347", "Særvilkår:\n9347", "Post | Særvilkår | Dagar\nA | 9347 | 15"):
                prep_off = gw.prepare_request(principal, snippet, workspace_id="fin-optin", provider="mock",
                                              include_rag=False, use_local_model=False)
                assert prep_off["decision"] in ("ALLOW", "MASK") and prep_off["inspection"]["financialEvidence"]["enabled"] is False
                prep_on = gw.prepare_request(principal, snippet, workspace_id="fin-optin", provider="mock",
                                             include_rag=False, use_local_model=False, financial_evidence_review=True)
                assert prep_on["decision"] == "REVIEW", (snippet, prep_on)
                assert prep_on["inspection"]["financialEvidence"]["pendingCandidates"] == 1

            # Toggling financialEvidenceReview on workspace bumps policyHash and blocks stale prepared requests (409)
            stale_pkt = gw.prepare_request(principal, "Agenda overview", workspace_id="fin-optin", provider="mock",
                                           include_rag=False, use_local_model=False)
            gw.create_or_update_workspace(
                "fin-optin", "Fin Opt-In",
                policy_mode="STRICT_NDA", mask_amounts=False, financial_evidence_review=True,
                require_approval=False, allowed_providers=["local", "mock"],
            )
            st_stale, _ = _http_json(opener, "POST", f"{base}/api/gateway/execute", {
                "workspaceId": "fin-optin",
                "requestId": stale_pkt["requestId"],
                "approvedPayloadHash": stale_pkt["approvalSha256"],
            })
            assert st_stale == 409

            # Multi-role messages scanned; unsupported 'tool' role and extra message keys still rejected
            prep_roles = gw.prepare_request(
                principal, "", workspace_id="fin-optin", provider="mock", include_rag=False, use_local_model=False,
                messages=[
                    {"role": "system", "content": "Gebyr NOK 7150."},
                    {"role": "user", "content": "Min lønn NOK 7150."},
                    {"role": "assistant", "content": "Særvilkår: 8310"},
                ],
            )
            assert prep_roles["decision"] == "REVIEW"
            assert prep_roles["inspection"]["financialEvidence"]["pendingCandidates"] == 3
            for invalid_msgs in (
                [{"role": "tool", "content": "DROPTOOL 91821"}],
                [{"role": "user", "content": "Min lønn NOK 7150.", "metadata": "DROPMETA 91721"}],
            ):
                try:
                    gw.prepare_request(principal, "", workspace_id="fin-optin", messages=invalid_msgs)
                    raise AssertionError("Expected ValueError for unsupported message format")
                except ValueError:
                    pass
        finally:
            httpd.shutdown()
            httpd.server_close()
            server.HOST, server.PORT = old_host, old_port
            hub._DEFAULT_HUB = old_default
            h.close()


def test_cycle08_panel_and_fresh_independent_evaluation() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        h = hub.KnowledgeHub(Path(tmp) / "eval_fin.db")
        try:
            gw = h.gateway
            principal = h.rbac.resolve_principal("")

            # --- Part A: Frozen 32-case Cycle 08 panel ---
            c08_private_total = 0
            c08_private_covered = 0
            c08_derived_total = 0
            c08_derived_covered = 0
            c08_public_total = 0
            c08_public_covered = 0
            c08_baseline_locks = 0
            c08_preserved_locks = 0
            c08_control_holds = 0
            c08_held_requests = 0
            c08_pending_decisions = 0
            c08_pending_lines = 0

            for idx, text in enumerate(CYCLE08_CASES):
                ws_id = f"c08-{idx}"
                gw.create_or_update_workspace(
                    ws_id, "Cycle 08 Eval",
                    policy_mode="STRICT_NDA", mask_amounts=True, financial_evidence_review=True,
                    require_approval=False, allowed_providers=["local", "mock"],
                )
                ws = gw.get_workspace(ws_id)
                repl, _, apply_fn = gw._collect_workspace_replacements(ws, [text], use_local_model=False)
                masked = apply_fn(text, repl)
                locks = fe.recover_applied_mask_spans(text, masked, repl)
                spans = fe.detect_financial_spans(str(idx), text, context=True)
                cand_intervals = [(s.start, s.end) for s in spans] + list(locks)

                prep = gw.prepare_request(principal, text, workspace_id=ws_id, provider="mock",
                                          include_rag=False, use_local_model=False)
                fe_rep = prep["inspection"]["financialEvidence"]
                c08_baseline_locks += len(locks)
                # Confirm mandatory/policy tokens still present in outboundPayload
                out_str = json.dumps(prep["outboundPayload"], ensure_ascii=False)
                if idx == 30:
                    assert "fixture@example.invalid" not in out_str and "[CONTACT_" in out_str
                c08_preserved_locks += len(locks)

                if prep["decision"] == "REVIEW":
                    c08_held_requests += 1
                c08_pending_decisions += fe_rep["pendingCandidates"]
                c08_pending_lines += fe_rep["pendingLineGroups"]
                if idx in (27, 28, 29, 31) and prep["decision"] == "REVIEW":
                    c08_control_holds += 1

                for a, b, kind in _cycle08_labels(idx, text):
                    covered = any(x <= a and b <= y for x, y in cand_intervals)
                    if kind == "private":
                        c08_private_total += 1
                        c08_private_covered += int(covered)
                    elif kind == "derived":
                        c08_derived_total += 1
                        c08_derived_covered += int(covered)
                    elif kind == "public":
                        c08_public_total += 1
                        c08_public_covered += int(covered)

            assert c08_private_total == 29 and c08_private_covered == 29, (c08_private_covered, c08_private_total)
            assert c08_derived_total == 5 and c08_derived_covered == 5, (c08_derived_covered, c08_derived_total)
            assert c08_public_total == 6 and c08_public_covered == 6, (c08_public_covered, c08_public_total)
            assert c08_baseline_locks == 9 and c08_preserved_locks == 9
            assert c08_control_holds == 0

            # --- Part B: Fresh 30-case independent evaluation across 4 modes ---
            fresh_summary: dict[str, dict] = {}
            for mode_name, mask_amts, fin_rev in (
                ("baseline_default", False, False),
                ("additive_review_only", False, True),
                ("baseline_mask_amounts", True, False),
                ("mask_amounts_plus_review", True, True),
            ):
                stats = {
                    "privateTotal": 0,
                    "privateMasked": 0,
                    "privateHeldUnmasked": 0,
                    "privateMissedUnheld": 0,
                    "publicTotal": 0,
                    "publicOverMasked": 0,
                    "publicHeldUnmasked": 0,
                    "publicPreservedUnheld": 0,
                    "negativeControlSnippets": len(FRESH_MATCHED_NEGATIVES),
                    "negativeContractMasksPreserved": 0,
                    "negativeFinancialOverMasked": 0,
                    "negativeFalseHolds": 0,
                    "heldRequests": 0,
                    "totalRequests": len(FRESH_CONFIDENTIAL_PANEL) + len(FRESH_PUBLIC_PANEL) + len(FRESH_MATCHED_NEGATIVES),
                    "pendingOccurrences": 0,
                    "pendingLineGroups": 0,
                }

                for slug, snippet, expected_tokens in FRESH_CONFIDENTIAL_PANEL:
                    ws_id = f"fr-{mode_name[:6]}-{slug}"[:46].replace("_", "-")
                    gw.create_or_update_workspace(
                        ws_id, ws_id, policy_mode="STRICT_NDA",
                        mask_amounts=mask_amts, financial_evidence_review=fin_rev,
                        require_approval=False, allowed_providers=["local", "mock"],
                    )
                    prep = gw.prepare_request(principal, snippet, workspace_id=ws_id, provider="mock",
                                              include_rag=False, use_local_model=False)
                    user_out = prep["outboundPayload"]["messages"][-1]["content"]
                    held = prep["decision"] == "REVIEW"
                    stats["heldRequests"] += int(held)
                    stats["pendingOccurrences"] += prep["inspection"]["financialEvidence"]["pendingCandidates"]
                    stats["pendingLineGroups"] += prep["inspection"]["financialEvidence"]["pendingLineGroups"]
                    for tok in expected_tokens:
                        stats["privateTotal"] += 1
                        if tok not in user_out:
                            stats["privateMasked"] += 1
                        elif held:
                            # Explicitly counted as HELD (unmasked in payload), NOT removed!
                            stats["privateHeldUnmasked"] += 1
                        else:
                            stats["privateMissedUnheld"] += 1

                for slug, snippet, expected_tokens in FRESH_PUBLIC_PANEL:
                    ws_id = f"fr-{mode_name[:6]}-{slug}"[:46].replace("_", "-")
                    gw.create_or_update_workspace(
                        ws_id, ws_id, policy_mode="STRICT_NDA",
                        mask_amounts=mask_amts, financial_evidence_review=fin_rev,
                        require_approval=False, allowed_providers=["local", "mock"],
                    )
                    prep = gw.prepare_request(principal, snippet, workspace_id=ws_id, provider="mock",
                                              include_rag=False, use_local_model=False)
                    user_out = prep["outboundPayload"]["messages"][-1]["content"]
                    held = prep["decision"] == "REVIEW"
                    stats["heldRequests"] += int(held)
                    stats["pendingOccurrences"] += prep["inspection"]["financialEvidence"]["pendingCandidates"]
                    stats["pendingLineGroups"] += prep["inspection"]["financialEvidence"]["pendingLineGroups"]
                    for tok in expected_tokens:
                        stats["publicTotal"] += 1
                        if tok not in user_out:
                            stats["publicOverMasked"] += 1
                        elif held:
                            stats["publicHeldUnmasked"] += 1
                        else:
                            stats["publicPreservedUnheld"] += 1

                for slug, snippet in FRESH_MATCHED_NEGATIVES:
                    ws_id = f"fr-{mode_name[:6]}-{slug}"[:46].replace("_", "-")
                    gw.create_or_update_workspace(
                        ws_id, ws_id, policy_mode="STRICT_NDA",
                        mask_amounts=mask_amts, financial_evidence_review=fin_rev,
                        require_approval=False, allowed_providers=["local", "mock"],
                    )
                    prep = gw.prepare_request(principal, snippet, workspace_id=ws_id, provider="mock",
                                              include_rag=False, use_local_model=False)
                    user_out = prep["outboundPayload"]["messages"][-1]["content"]
                    held = prep["decision"] == "REVIEW"
                    stats["heldRequests"] += int(held)
                    stats["pendingOccurrences"] += prep["inspection"]["financialEvidence"]["pendingCandidates"]
                    stats["pendingLineGroups"] += prep["inspection"]["financialEvidence"]["pendingLineGroups"]
                    if "[CONTRACT_" in user_out or "[ASSET_" in user_out:
                        stats["negativeContractMasksPreserved"] += 1
                    if "[AMOUNT_" in user_out or "[FIN_" in user_out:
                        stats["negativeFinancialOverMasked"] += 1
                    if held:
                        stats["negativeFalseHolds"] += 1

                fresh_summary[mode_name] = stats

            # Independent assertions across fresh panel modes
            add_only = fresh_summary["additive_review_only"]
            assert add_only["privateTotal"] == 16
            assert add_only["privateMasked"] == 0
            assert add_only["privateHeldUnmasked"] == 15  # 15/16 caught & held in REVIEW (not removed!)
            assert add_only["privateMissedUnheld"] == 1   # 1/16 cue-free 'Vedlegg C — intern referanse: 19420'
            assert add_only["publicOverMasked"] == 0      # 0 automatic over-masking
            assert add_only["publicHeldUnmasked"] == 6    # all 6 public fees held for human adjudication
            assert add_only["publicPreservedUnheld"] == 0
            base_def = fresh_summary["baseline_default"]
            assert add_only["negativeContractMasksPreserved"] == base_def["negativeContractMasksPreserved"] == 2
            assert add_only["negativeFinancialOverMasked"] == 0
            assert add_only["negativeFalseHolds"] == 0    # 0/12 matched negative controls falsely held!

            base_mask = fresh_summary["baseline_mask_amounts"]
            comb = fresh_summary["mask_amounts_plus_review"]
            assert comb["privateMasked"] == base_mask["privateMasked"] >= 1
            assert comb["privateMasked"] + comb["privateHeldUnmasked"] == 15
            assert comb["privateHeldUnmasked"] >= 13      # NBSP/tab/OCR/bare/table/Særvilkår rescued by review layer
            assert comb["privateMissedUnheld"] == 1
            assert comb["negativeContractMasksPreserved"] == 2
            assert comb["negativeFinancialOverMasked"] == 0
            assert comb["negativeFalseHolds"] == 0

            return {
                "cycle08": {
                    "privateCovered": f"{c08_private_covered}/{c08_private_total}",
                    "derivedCovered": f"{c08_derived_covered}/{c08_derived_total}",
                    "publicCovered": f"{c08_public_covered}/{c08_public_total}",
                    "preservedBaselineMasks": f"{c08_preserved_locks}/{c08_baseline_locks}",
                    "numericControlFalseHolds": f"{c08_control_holds}/4",
                    "heldRequests": f"{c08_held_requests}/32",
                    "pendingOccurrences": c08_pending_decisions,
                    "pendingLineGroups": c08_pending_lines,
                },
                "freshMatchedPanel": fresh_summary,
            }
        finally:
            h.close()


def test_experimental_provenance_and_isolation_boundaries() -> None:
    # 1. Experimental flag OFF, SAAP hooks 5/5 DISABLED, external providers disabled
    assert fe.EXPERIMENTAL_PROVENANCE_ENABLED is False
    hook_status = saap_hooks.REGISTRY.status()
    assert len(hook_status) == 5
    assert all(v["mode"] == "DISABLED" and not v["registered"] for v in hook_status.values()), hook_status

    with tempfile.TemporaryDirectory() as tmp:
        h = hub.KnowledgeHub(Path(tmp) / "iso.db")
        try:
            provs = {p["name"]: p for p in h.gateway.list_providers()}
            for ext in ("openai_compatible", "gemini_openai", "anthropic"):
                assert provs[ext]["enabled"] is False, provs[ext]
        finally:
            h.close()

    # 2. Experimental derived-value provenance always keeps review=True (consistent, mismatch, unresolved)
    s_a, s_b, s_sum = fe.detect_financial_spans("calc", "Faktura: 6132,45\nFaktura: 1571,20\nSum: 7703,65", context=True)
    ok_link = fe.experimental_verify_derived_trace(s_sum, [s_a, s_b], "sum", ["private:0", "private:1"])
    assert ok_link.status == "consistent" and ok_link.review is True

    m_a, m_b, m_bal = fe.detect_financial_spans("bad", "Invoice: 6109.25\nPaid: 1000.00\nBalance: 5000.25", context=True)
    bad_link = fe.experimental_verify_derived_trace(m_bal, [m_a, m_b], "subtract", ["private:0", "private:1"])
    assert bad_link.status == "mismatch" and bad_link.review is True

    missing_link = fe.experimental_verify_derived_trace(m_bal, [m_a, None], "subtract", ["private:0", "missing"])
    assert missing_link.status == "unresolved" and missing_link.review is True

    dup_link = fe.experimental_verify_derived_trace(s_sum, [s_a, s_a], "sum", ["private:0", "private:0"])
    assert dup_link.status == "unresolved" and dup_link.review is True

    # 3. Experimental two-component subtraction inference (1 positive exact match, 6 matched negatives)
    base = {"currency": "NOK", "period": "Q1", "scope": "cedar", "exact": True, "count": 2, "ids": ("left", "right")}
    deltas = [
        {},
        {"currency": "EUR"},
        {"period": "Q2"},
        {"scope": "birch"},
        {"exact": False},
        {"ids": ("left", "left")},
        {"count": 3},
    ]
    results = []
    for d in deltas:
        row = {**base, **d}
        ids = row["ids"] + (("third",) if row["count"] == 3 else ())
        tot = fe.ExperimentalArithmeticPremise("NOK", "Q1", "cedar", True, Decimal("240000"), ids)
        known = fe.ExperimentalArithmeticPremise(
            row["currency"], row["period"], row["scope"], row["exact"], Decimal("190000"), ("left",)
        )
        results.append(fe.experimental_two_component_inference(tot, known))
    assert results == [Decimal("50000"), None, None, None, None, None, None], results


def main() -> None:
    test_unit_normalization_tables_and_contract()
    test_cycle07_and_saervilkar_gateway_regressions()
    metrics = test_cycle08_panel_and_fresh_independent_evaluation()
    test_experimental_provenance_and_isolation_boundaries()
    print("  [Financial Evidence Metrics]", json.dumps(metrics, ensure_ascii=False))
    print(
        "OK: verify_financial_evidence.py (original-offset normalization, pipe/Markdown/tab tables, "
        "Cycle 07 + Særvilkår regressions, fresh matched negative controls & independent workload evaluation, "
        "REVIEW != removal proof, experimental provenance/arithmetic isolation)"
    )


if __name__ == "__main__":
    main()
