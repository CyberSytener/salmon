"""Fresh A/B internal-alpha evaluation panel for optional Rizzo-PII PDF detection.

Compares:
- Arm A: Frozen baseline (deterministic rules + spatial/indirect + all 3 built-in
  Community Packs, ``rizzo=False``).
- Arm B: Frozen baseline + optional Rizzo-PII candidate detector (``rizzo=True``),
  where all Rizzo candidates enter ``REVIEW`` (``reviewOnly=True``).

Evaluates a freshly authored 12-document fictional Norwegian/English PDF panel
(8 native vector PDFs + 4 200-DPI rasterized scanned PDFs; 9 positive documents +
3 pure-public negative controls) with zero reuse of Cycle 01-08 templates.

Measures:
- Option-off parity and zero model loading in Arm A
- Mandatory & Community Pack mask preservation (100% retention in preview & confirm)
- Independent source-ink private-field coverage (full / partial / open; preview vs
  simulated confirm-all review queue, plus unqueued private gaps)
- Public-information loss (fees, deadlines, public organizations, locked Org.nr)
- Added review items and distinct unlocked review decisions (without claiming
  unmeasured human time savings)
- Cold model load latency, warm p50/p95 inference & total scan latency, main-process
  and isolated-worker peak RAM, and pinned local disk overhead
- Zero external network egress (non-loopback sockets blocked throughout execution)

Supports ``--mode {auto,real,mock}``: when hash-verified local weights and isolated
runtime are configured (``REDACTOR_RIZZO_DIR`` / ``REDACTOR_RIZZO_PYTHON``), runs
real CPU ONNX subprocess inference; otherwise clearly labels mocked adapter output
and reports real-inference validation as pending.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import io
import json
import math
import os
from pathlib import Path
import resource
import socket
import statistics
import sys
from typing import Any

import numpy as np
from PIL import Image
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
REDACTOR = ROOT / "outputs" / "redactor"
if str(REDACTOR) not in sys.path:
    sys.path.insert(0, str(REDACTOR))

import evidence_contract as ec
import pdf_verify
import rizzo_detector as rz
import saap_hooks
import salmon_packs
import server


def _make_mod11_fnr(ddmmyy: str, indiv_start: int = 200) -> str:
    w1 = (3, 7, 6, 1, 8, 9, 4, 5, 2)
    w2 = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    for indiv in range(indiv_start, 499):
        base9 = f"{ddmmyy}{indiv:03d}"
        r1 = sum(int(base9[i]) * w1[i] for i in range(9)) % 11
        k1 = 0 if r1 == 0 else (11 - r1)
        if k1 == 10:
            continue
        base10 = base9 + str(k1)
        r2 = sum(int(base10[i]) * w2[i] for i in range(10)) % 11
        k2 = 0 if r2 == 0 else (11 - r2)
        if k2 == 10:
            continue
        cand = base10 + str(k2)
        if salmon_packs.valid_no_fnr(cand):
            return cand
    raise RuntimeError(f"Could not synthesize valid Mod11 FNR for {ddmmyy}")


@dataclass
class GroundTruthField:
    role: str  # "private_mandatory" | "private_unstructured" | "public_fee" | "public_deadline" | "public_org" | "public_orgnr"
    subtype: str
    value: str
    box: tuple[float, float, float, float]


@dataclass
class PanelDocument:
    doc_id: str
    scan: bool
    is_control: bool
    language: str
    pdf_bytes: bytes
    fields: list[GroundTruthField]


def build_fresh_panel() -> list[PanelDocument]:
    """Construct 12 fresh fictional PDFs (8 native + 4 200-DPI scans) with exact GT boxes."""
    pos_specs = [
        # 6 Native positives
        {
            "id": "nat-pos-01", "scan": False, "lang": "nb",
            "org": "Stavanger Kommune", "orgnr": "923 609 016",
            "name": "Sigrid Lindqvist Bø", "fnr": _make_mod11_fnr("140883", 211),
            "dob": "14.08.1983", "addr": "Bjørkestien 24A, 4021 Stavanger",
            "email": "sigrid.bo@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "768400,00",
            "pub_fee": "1450,00", "pub_due": "15.03.2027",
            "header": "Vedtak om individuell kompensasjon - Saksnr 2027/8104",
            "labels": ("Søker", "Fødselsnummer", "Fødselsdato", "Bostedsadresse", "E-post", "Utbetalingskonto IBAN", "Faktura KID", "Avtalt sluttvederlag NOK", "Offentlig saksgebyr NOK", "Klagefrist"),
        },
        {
            "id": "nat-pos-02", "scan": False, "lang": "nn",
            "org": "Ålesund Kommune", "orgnr": "810 393 572",
            "name": "Torbjørn Haugland Vik", "fnr": _make_mod11_fnr("271176", 225),
            "dob": "27.11.1976", "addr": "Kystvegen 112, 6004 Ålesund",
            "email": "torbjorn.vik@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "512900,00",
            "pub_fee": "860,00", "pub_due": "30.04.2027",
            "header": "Melding om tenestetillegg og fastlønn - Arkiv 2027/3319",
            "labels": ("Mottakar", "Fødselsnummer", "Fødd", "Heimeadresse", "E-post", "Konto IBAN", "KID-referanse", "Fortruleg årslønn NOK", "Offentleg gebyr NOK", "Innleveringsfrist"),
        },
        {
            "id": "nat-pos-03", "scan": False, "lang": "nb",
            "org": "Tromsø Kommune", "orgnr": "923 609 016",
            "name": "Marte Ødegård Sæther", "fnr": _make_mod11_fnr("030591", 231),
            "dob": "03.05.1991", "addr": "Elvebakken 9, 9008 Tromsø",
            "email": "marte.saether@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "184500,00",
            "pub_fee": "2150,00", "pub_due": "01.06.2027",
            "header": "Konfidensiell oppgjørsavtale - Personalmappe 2027/552",
            "labels": ("Ansatt", "Fødselsnummer", "Fødselsdato", "Privatadresse", "E-post", "IBAN", "Faktura KID", "Konfidensielt oppgjør NOK", "Offentlig gebyr NOK", "Svarfrist"),
        },
        {
            "id": "nat-pos-04", "scan": False, "lang": "en",
            "org": "Hamar Kommune", "orgnr": "810 393 572",
            "name": "Håkon Nygård Kvale", "fnr": _make_mod11_fnr("190268", 241),
            "dob": "19.02.1968", "addr": "Granliveien 47B, 2317 Hamar",
            "email": "hakon.kvale@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "639200,00",
            "pub_fee": "1190,00", "pub_due": "20.05.2027",
            "header": "Confidential Settlement Memorandum - Case 2027/9041",
            "labels": ("Claimant", "Fødselsnummer", "Date of birth", "Home address", "Email", "Settlement IBAN", "Invoice KID", "Confidential salary NOK", "Public filing fee NOK", "Filing deadline"),
        },
        {
            "id": "nat-pos-05", "scan": False, "lang": "nb",
            "org": "Bodø Kommune", "orgnr": "923 609 016",
            "name": "Ragnhild Vesterås Lunde", "fnr": _make_mod11_fnr("080987", 251),
            "dob": "08.09.1987", "addr": "Sjøgata 31, 8006 Bodø",
            "email": "ragnhild.lunde@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "845 750,00",
            "pub_fee": "975,00", "pub_due": "10.09.2027",
            "header": "Revisjonsnotat om individuell godtgjørelse - Sak 2027/612",
            "labels": ("Part", "Fødselsnummer", "Fødselsdato", "Adresse", "E-post", "IBAN", "KID", "Individuell årslønn NOK", "Offentlig gebyr NOK", "Leveringsfrist"),
        },
        {
            "id": "nat-pos-06", "scan": False, "lang": "nn",
            "org": "Voss Herad", "orgnr": "810 393 572",
            "name": "Eirik Skoglund Ås", "fnr": _make_mod11_fnr("220479", 261),
            "dob": "22.04.1979", "addr": "Solhaugvegen 15, 5700 Voss",
            "email": "eirik.as@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "295000,00",
            "pub_fee": "1680,00", "pub_due": "18.10.2027",
            "header": "Saksframlegg - Individuell stønad 2027/1184",
            "labels": ("Søkar", "Fødselsnummer", "Fødselsdato", "Bustadadresse", "E-post", "IBAN", "KID", "Privat utbetaling NOK", "Offentleg gebyr NOK", "Frist"),
        },
        # 3 Scanned 200-DPI positives
        {
            "id": "scn-pos-01", "scan": True, "lang": "nb",
            "org": "Drammen Kommune", "orgnr": "923 609 016",
            "name": "Kari Solvang Brekke", "fnr": _make_mod11_fnr("110685", 271),
            "dob": "11.06.1985", "addr": "Engene 64, 3015 Drammen",
            "email": "kari.brekke@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "615800,00",
            "pub_fee": "1320,00", "pub_due": "12.11.2027",
            "header": "Skannet søknadsskjema - Personalarkiv 2027/741",
            "labels": ("Søker", "Fødselsnummer", "Fødselsdato", "Bostedsadresse", "E-post", "IBAN", "Faktura KID", "Avtalt årslønn NOK", "Offentlig gebyr NOK", "Innleveringsfrist"),
        },
        {
            "id": "scn-pos-02", "scan": True, "lang": "nn",
            "org": "Sogndal Kommune", "orgnr": "810 393 572",
            "name": "Olav Fjellheim Nes", "fnr": _make_mod11_fnr("250974", 281),
            "dob": "25.09.1974", "addr": "Fjordvegen 38, 6856 Sogndal",
            "email": "olav.nes@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "478300,00",
            "pub_fee": "940,00", "pub_due": "05.12.2027",
            "header": "Skanna vedlegg til lønnsavtale - Sak 2027/298",
            "labels": ("Mottakar", "Fødselsnummer", "Fødselsdato", "Heimeadresse", "E-post", "IBAN", "KID", "Fortruleg beløp NOK", "Offentleg gebyr NOK", "Svarfrist"),
        },
        {
            "id": "scn-pos-03", "scan": True, "lang": "en",
            "org": "Kristiansand Kommune", "orgnr": "923 609 016",
            "name": "Nora Lindholm Berge", "fnr": _make_mod11_fnr("170390", 291),
            "dob": "17.03.1990", "addr": "Markensgate 82, 4612 Kristiansand",
            "email": "nora.berge@eksempel.invalid", "iban": "NO93 8601 1117 947",
            "kid": "12345678903", "priv_amt": "554100,00",
            "pub_fee": "1520,00", "pub_due": "22.08.2027",
            "header": "Scanned Employee Onboarding Record - Ref 2027/490",
            "labels": ("Employee", "Fødselsnummer", "Date of birth", "Residential address", "Email", "Bank IBAN", "Invoice KID", "Annual salary NOK", "Public fee NOK", "Filing deadline"),
        },
    ]

    ctl_specs = [
        {
            "id": "nat-ctl-01", "scan": False, "lang": "nb",
            "org": "Trondheim Kommune", "orgnr": "923 609 016",
            "pub_fee": "1280,00", "pub_due": "15.05.2027",
            "header": "Offentlig kunngjøring av gebyrregulativ 2027 - Teknisk etat",
            "body": "Alle satser følger kommunestyrets vedtak for byggesak og kartforretning.",
        },
        {
            "id": "nat-ctl-02", "scan": False, "lang": "nn",
            "org": "Molde Kommune", "orgnr": "810 393 572",
            "pub_fee": "790,00", "pub_due": "01.09.2027",
            "header": "Offentleg utlysing - Kommunal rammeavtale kontorrekvisita 2027",
            "body": "Tilbod skal leverast elektronisk i samsvar med offentleg anskaffingsregelverk.",
        },
        {
            "id": "scn-ctl-01", "scan": True, "lang": "nb",
            "org": "Fredrikstad Kommune", "orgnr": "923 609 016",
            "pub_fee": "1050,00", "pub_due": "28.10.2027",
            "header": "Offentlig møteinnkalling og gebyrsats - Planutvalget 2027",
            "body": "Dokumentet inneholder kun offentlige saksopplysninger uten persondata.",
        },
    ]

    panel: list[PanelDocument] = []

    def _finalize_doc(vec_doc: pymupdf.Document, doc_id: str, scan: bool, is_control: bool, lang: str, targets: list[tuple[str, str, str]]) -> PanelDocument:
        vpage = vec_doc[0]
        w, h = vpage.rect.width, vpage.rect.height
        gt_fields: list[GroundTruthField] = []
        for role, subtype, val in targets:
            hits = vpage.search_for(val)
            assert hits, f"Missing target {val!r} in {doc_id}"
            r = hits[-1]
            for extra_r in hits[:-1]:
                if role == "public_org":
                    r = extra_r
                    break
            gt_fields.append(
                GroundTruthField(
                    role=role,
                    subtype=subtype,
                    value=val,
                    box=(r.x0 / w, r.y0 / h, r.x1 / w, r.y1 / h),
                )
            )
        if not scan:
            raw_pdf = vec_doc.tobytes(garbage=3, deflate=True)
        else:
            pix = vpage.get_pixmap(dpi=200, colorspace=pymupdf.csRGB)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            with pymupdf.open() as scan_doc:
                sp = scan_doc.new_page(width=w, height=h)
                sp.insert_image(sp.rect, stream=buf.getvalue())
                raw_pdf = scan_doc.tobytes(garbage=3, deflate=True)
        return PanelDocument(
            doc_id=doc_id,
            scan=scan,
            is_control=is_control,
            language=lang,
            pdf_bytes=raw_pdf,
            fields=gt_fields,
        )

    for sp in pos_specs:
        with pymupdf.open() as doc:
            page = doc.new_page(width=595, height=842)
            l_name, l_fnr, l_dob, l_addr, l_mail, l_iban, l_kid, l_pamt, l_fee, l_due = sp["labels"]
            rows = [
                f"Offentlig virksomhet: {sp['org']} | Org.nr: {sp['orgnr']}",
                sp["header"],
                f"{l_name}: {sp['name']}",
                f"{l_fnr}: {sp['fnr']}",
                f"{l_dob}: {sp['dob']}",
                f"{l_addr}: {sp['addr']}",
                f"{l_mail}: {sp['email']}",
                f"{l_iban}: {sp['iban']} | {l_kid}: {sp['kid']}",
                f"{l_pamt}: {sp['priv_amt']}",
                f"{l_fee}: {sp['pub_fee']} | {l_due}: {sp['pub_due']}",
            ]
            y = 70
            for idx, row in enumerate(rows):
                fsize = 12 if idx < 2 else 11
                page.insert_text((44, y), row, fontsize=fsize, fontname="helv")
                y += 28
            targets = [
                ("public_org", "org_name", sp["org"]),
                ("public_orgnr", "orgnr", sp["orgnr"]),
                ("private_unstructured", "full_name", sp["name"]),
                ("private_mandatory", "fnr", sp["fnr"]),
                ("private_unstructured", "birth_date", sp["dob"]),
                ("private_unstructured", "address", sp["addr"]),
                ("private_mandatory", "email", sp["email"]),
                ("private_mandatory", "iban", sp["iban"]),
                ("private_mandatory", "kid", sp["kid"]),
                ("private_unstructured", "private_amount", sp["priv_amt"]),
                ("public_fee", "fee_amount", sp["pub_fee"]),
                ("public_deadline", "deadline_date", sp["pub_due"]),
            ]
            panel.append(_finalize_doc(doc, sp["id"], sp["scan"], False, sp["lang"], targets))

    for ctl in ctl_specs:
        with pymupdf.open() as doc:
            page = doc.new_page(width=595, height=842)
            rows = [
                f"Offentlig virksomhet: {ctl['org']} | Org.nr: {ctl['orgnr']}",
                ctl["header"],
                ctl["body"],
                f"Offentlig gebyr NOK: {ctl['pub_fee']} | Innleveringsfrist: {ctl['pub_due']}",
            ]
            y = 76
            for row in rows:
                page.insert_text((44, y), row, fontsize=11, fontname="helv")
                y += 30
            targets = [
                ("public_org", "org_name", ctl["org"]),
                ("public_orgnr", "orgnr", ctl["orgnr"]),
                ("public_fee", "fee_amount", ctl["pub_fee"]),
                ("public_deadline", "deadline_date", ctl["pub_due"]),
            ]
            panel.append(_finalize_doc(doc, ctl["id"], ctl["scan"], True, ctl["lang"], targets))

    return panel


def _measure_export_ink_coverage(
    pdf_bytes: bytes,
    masks: list[dict[str, Any]],
    gt_fields: list[GroundTruthField],
) -> dict[int, tuple[str, int, int]]:
    """Export PDF, run pdf_verify, and measure exact source dark-ink pixel coverage per GT field."""
    exported = server.export_pdf(pdf_bytes, masks)
    grouped = server.masks_by_page(masks, 1)
    pdf_verify.verify_exported_pdf(exported, 1, grouped)

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as src_doc, pymupdf.open(stream=exported, filetype="pdf") as out_doc:
        src_img = np.asarray(server.page_image(src_doc[0], 2400).convert("L"))
        out_rgb = np.asarray(server.page_image(out_doc[0], 2400))
        h, w = src_img.shape
        pad = max(2, math.ceil(max(w / src_doc[0].rect.width, h / src_doc[0].rect.height)))
        mask_bitmap = np.zeros((h, w), dtype=bool)
        for (x0, y0, x1, y1), _ in grouped.get(0, []):
            px0 = max(0, math.floor(x0 * w) - pad)
            py0 = max(0, math.floor(y0 * h) - pad)
            px1 = min(w, math.ceil(x1 * w) + pad)
            py1 = min(h, math.ceil(y1 * h) + pad)
            mask_bitmap[py0:py1, px0:px1] = True
            # Cross-verify that exported PDF pixels inside the mask box are pure black (0, 0, 0).
            if px1 > px0 and py1 > py0:
                assert int(out_rgb[py0:py1, px0:px1].max()) == 0

        field_status: dict[int, tuple[str, int, int]] = {}
        for idx, fld in enumerate(gt_fields):
            fx0 = max(0, math.floor(fld.box[0] * w))
            fy0 = max(0, math.floor(fld.box[1] * h))
            fx1 = min(w, math.ceil(fld.box[2] * w))
            fy1 = min(h, math.ceil(fld.box[3] * h))
            ink = src_img[fy0:fy1, fx0:fx1] < 185
            src_ink_count = int(np.count_nonzero(ink))
            assert src_ink_count > 0, f"Zero dark ink pixels in GT field {fld.subtype}"
            covered_count = int(np.count_nonzero(ink & mask_bitmap[fy0:fy1, fx0:fx1]))
            if covered_count == src_ink_count:
                state = "full"
            elif covered_count == 0:
                state = "open"
            else:
                state = "partial"
            field_status[idx] = (state, covered_count, src_ink_count)
        return field_status


def _box_overlap_ratio(target: tuple[float, float, float, float], cand: tuple[float, float, float, float]) -> float:
    ix = min(target[2], cand[2]) - max(target[0], cand[0])
    iy = min(target[3], cand[3]) - max(target[1], cand[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    t_area = max(1e-9, (target[2] - target[0]) * (target[3] - target[1]))
    return (ix * iy) / t_area


def _count_distinct_review_decisions(
    findings: list[dict[str, Any]],
    lines: dict[int, tuple[str, list[Any]]],
) -> int:
    """Count distinct unlocked review value regions (proxying reviewer choices without claiming time savings)."""
    locked = [
        tuple(float(v) for v in f["box"])
        for f in findings
        if bool(f.get("mandatory") or (f.get("evidence") or {}).get("mandatory") or not f.get("reviewOnly"))
    ]
    review_boxes = [
        tuple(float(v) for v in f["box"])
        for f in findings
        if bool(f.get("reviewOnly"))
        and not rz._box_covered_by_locked(tuple(float(v) for v in f["box"]), locked)  # type: ignore[arg-type]
    ]
    if not review_boxes:
        return 0
    # Group transitively overlapping review boxes on the same line band (>=50% overlap of smaller box)
    # ONLY when exact duplicate boxes occur; keep adjacent distinct tokens (e.g. street + zip + city) counted
    # by distinct merged Evidence groups from evidence_contract.merge_evidence!
    rev_ev = [
        ec.adapt_finding_auto({**f, "page": 0}, document_id="doc")
        for f in findings
        if bool(f.get("reviewOnly"))
        and not rz._box_covered_by_locked(tuple(float(v) for v in f["box"]), locked)  # type: ignore[arg-type]
    ]
    return len(ec.merge_evidence(rev_ev))


def _mock_rizzo_predictor(page_text: str) -> list[list[Any]]:
    """Deterministic fallback predictor used ONLY when --mode mock or local weights are absent."""
    import re

    preds: list[list[Any]] = []
    for m in re.finditer(r"(?:Søker|Søkar|Mottakar|Ansatt|Claimant|Part|Employee):\s+([^\n]+)", page_text):
        preds.append([m.start(1), m.end(1), "FULLNAME", 0.94])
    for m in re.finditer(r"(?:Bostedsadresse|Bustadadresse|Heimeadresse|Privatadresse|Home address|Adresse|Residential address):\s+([^\n]+)", page_text):
        preds.append([m.start(1), m.end(1), "STREET", 0.91])
    for m in re.finditer(r"\b\d{2}\.\d{2}\.\d{4}\b", page_text):
        preds.append([m.start(), m.end(), "DATE", 0.88])
    for m in re.finditer(r"\b\d{1,3}(?: \d{3})*,\d{2}\b", page_text):
        preds.append([m.start(), m.end(), "AMOUNT", 0.86])
    return preds


def _main_process_rss_mib() -> float:
    kb = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return kb / (1024.0 * 1024.0) if sys.platform == "darwin" else kb / 1024.0


def run_ab_evaluation(mode: str = "auto") -> dict[str, Any]:
    rz.shutdown_worker()
    assert rz.is_model_loaded() is False
    assert all(v["mode"] == "DISABLED" for v in saap_hooks.REGISTRY.status().values())

    st_before = rz.diagnostic_status(verify_hashes=False)
    if mode == "real":
        if not st_before["available"]:
            raise RuntimeError(f"Real Rizzo inference requested, but status={st_before['status']} ({st_before['errorCode']})")
        use_real = True
    elif mode == "mock":
        use_real = False
    else:
        use_real = bool(st_before["available"])

    panel = build_fresh_panel()
    packs = salmon_packs.load_builtin_packs()

    # Block all non-loopback network connections during the entire A/B benchmark.
    orig_connect = socket.socket.connect

    def _no_external_egress(self: socket.socket, address: Any) -> Any:
        host = address[0] if isinstance(address, tuple) else ""
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise RuntimeError(f"EXTERNAL_EGRESS_FORBIDDEN:{address}")
        return orig_connect(self, address)

    socket.socket.connect = _no_external_egress  # type: ignore[method-assign]
    try:
        arm_a_pages: list[dict[str, Any]] = []
        arm_b_pages: list[dict[str, Any]] = []

        # Run ALL Arm A pages first and verify Rizzo NEVER loads!
        rss_before_a = _main_process_rss_mib()
        for doc in panel:
            t0 = rz.time.perf_counter()
            with pymupdf.open(stream=doc.pdf_bytes, filetype="pdf") as pdf:
                lines, failed, email_opts = server.scan_text_inputs(pdf[0], server.TEXT_CATEGORIES, review_indirect=True)
            assert not failed, f"OCR failed on {doc.doc_id}"
            email_opts["review_indirect"] = True
            res_a = server.scan_layout(0, lines, False, server.TEXT_CATEGORIES, [], email_opts, [], False, failed, None)
            pack_hits = salmon_packs.scan_lines_with_packs(lines, packs, categories=server.TEXT_CATEGORIES)
            seen = {(f.get("kind"), tuple(f.get("box") or ())) for f in res_a["findings"]}
            for ph in pack_hits:
                key = (ph["kind"], tuple(ph["box"]))
                if key in seen:
                    continue
                pf = {
                    "page": 0,
                    "box": ph["box"],
                    "kind": ph["kind"],
                    "label": server.LABELS[ph["kind"]],
                    "text": ph["text"],
                    "source": ph["source"],
                    "reviewOnly": bool(ph.get("reviewOnly")),
                }
                pf["evidence"] = ec.adapt_pack_finding(
                    pf,
                    pack_id=ph["packId"],
                    pack_version=ph["packVersion"],
                    ocr_used=bool(email_opts.get("raster_text")),
                    checksum_valid=ph.get("checksumValid"),
                ).to_ui_meta()
                res_a["findings"].append(pf)
                seen.add(key)

            # Verify option-off parity through augment_pdf_findings(enabled=False).
            off_chk = rz.augment_pdf_findings(
                pdf_bytes=doc.pdf_bytes,
                page_number=0,
                lines=lines,
                baseline_findings=res_a["findings"],
                categories=server.TEXT_CATEGORIES,
                labels_map=server.LABELS,
                enabled=False,
            )
            assert off_chk.findings == res_a["findings"]
            assert rz.is_model_loaded() is False
            scan_ms_a = (rz.time.perf_counter() - t0) * 1000.0

            active_masks_a = [{"page": 0, "box": list(f["box"])} for f in res_a["findings"] if not f.get("reviewOnly")]
            confirm_masks_a = [{"page": 0, "box": list(f["box"])} for f in res_a["findings"]]
            cov_preview_a = _measure_export_ink_coverage(doc.pdf_bytes, active_masks_a, doc.fields)
            cov_confirm_a = _measure_export_ink_coverage(doc.pdf_bytes, confirm_masks_a, doc.fields)

            arm_a_pages.append(
                {
                    "doc": doc,
                    "lines": lines,
                    "email_opts": email_opts,
                    "findings": res_a["findings"],
                    "scanMs": scan_ms_a,
                    "previewCov": cov_preview_a,
                    "confirmCov": cov_confirm_a,
                    "reviewItems": sum(1 for f in res_a["findings"] if f.get("reviewOnly")),
                    "reviewDecisions": _count_distinct_review_decisions(res_a["findings"], lines),
                }
            )
        rss_after_a = _main_process_rss_mib()
        assert rz.is_model_loaded() is False

        # Now run Arm B (baseline + Rizzo) across all 12 documents.
        cold_load_ms = 0.0
        warm_infer_ms: list[float] = []
        total_scan_ms_b: list[float] = []
        worker_peak_rss = 0.0

        for idx, entry_a in enumerate(arm_a_pages):
            doc = entry_a["doc"]
            lines = entry_a["lines"]
            email_opts = entry_a["email_opts"]
            base_copy = json.loads(json.dumps(entry_a["findings"], ensure_ascii=False))

            t_b0 = rz.time.perf_counter()
            rz_res = rz.augment_pdf_findings(
                pdf_bytes=doc.pdf_bytes,
                page_number=0,
                lines=lines,
                baseline_findings=base_copy,
                categories=server.TEXT_CATEGORIES,
                labels_map=server.LABELS,
                enabled=True,
                ocr_used=bool(email_opts.get("raster_text")),
                ocr_failed=False,
                projection=email_opts.get("projection"),
                workspace_id="internal-alpha-ab",
                predictor_fn=None if use_real else _mock_rizzo_predictor,
            )
            assert rz_res.ok is True, f"Arm B failed on {doc.doc_id}: {rz_res.error_code}"
            scan_ms_b = entry_a["scanMs"] + (rz.time.perf_counter() - t_b0) * 1000.0
            total_scan_ms_b.append(scan_ms_b)
            if idx == 0:
                cold_load_ms = rz_res.cold_load_ms
            else:
                warm_infer_ms.append(rz_res.infer_ms)
            worker_peak_rss = max(worker_peak_rss, rz_res.worker_peak_rss_mib)

            # Mandatory & active mask non-weakening invariant: Arm B active masks == Arm A active masks!
            active_masks_b = [{"page": 0, "box": list(f["box"])} for f in rz_res.findings if not f.get("reviewOnly")]
            active_masks_a = [{"page": 0, "box": list(f["box"])} for f in entry_a["findings"] if not f.get("reviewOnly")]
            assert active_masks_b == active_masks_a

            confirm_masks_b = [{"page": 0, "box": list(f["box"])} for f in rz_res.findings]
            cov_preview_b = _measure_export_ink_coverage(doc.pdf_bytes, active_masks_b, doc.fields)
            cov_confirm_b = _measure_export_ink_coverage(doc.pdf_bytes, confirm_masks_b, doc.fields)
            assert cov_preview_b == entry_a["previewCov"]

            arm_b_pages.append(
                {
                    "doc": doc,
                    "findings": rz_res.findings,
                    "rizzoMeta": rz_res.to_safe_meta(),
                    "scanMs": scan_ms_b,
                    "previewCov": cov_preview_b,
                    "confirmCov": cov_confirm_b,
                    "reviewItems": sum(1 for f in rz_res.findings if f.get("reviewOnly")),
                    "reviewDecisions": _count_distinct_review_decisions(rz_res.findings, lines),
                }
            )
    finally:
        socket.socket.connect = orig_connect  # type: ignore[method-assign]
        rz.shutdown_worker()

    rss_after_b = _main_process_rss_mib()

    def _aggregate_arm(pages: list[dict[str, Any]], stage_key: str) -> dict[str, Any]:
        priv_full = priv_partial = priv_open = 0
        priv_unstruct_full = priv_unstruct_partial = priv_unstruct_open = 0
        mand_full = mand_total = 0
        unqueued_priv_gaps = 0
        pub_fees_preserved = pub_fees_total = 0
        pub_due_preserved = pub_due_total = 0
        pub_org_preserved = pub_org_total = 0
        pub_orgnr_preserved = pub_orgnr_total = 0
        controls_changed = controls_total = 0
        by_modality = {
            "native": {"privFull": 0, "privPartial": 0, "privOpen": 0, "privTotal": 0, "pubLost": 0, "pubTotal": 0},
            "scan": {"privFull": 0, "privPartial": 0, "privOpen": 0, "privTotal": 0, "pubLost": 0, "pubTotal": 0},
        }

        for p in pages:
            doc: PanelDocument = p["doc"]
            cov: dict[int, tuple[str, int, int]] = p[stage_key]
            confirm_cov: dict[int, tuple[str, int, int]] = p["confirmCov"]
            mod = "scan" if doc.scan else "native"
            ctl_touched = False

            for f_idx, fld in enumerate(doc.fields):
                state, covered_px, _ = cov[f_idx]
                if fld.role.startswith("private_"):
                    by_modality[mod]["privTotal"] += 1
                    if state == "full":
                        priv_full += 1
                        by_modality[mod]["privFull"] += 1
                    elif state == "partial":
                        priv_partial += 1
                        by_modality[mod]["privPartial"] += 1
                    else:
                        priv_open += 1
                        by_modality[mod]["privOpen"] += 1
                    if state != "full" and confirm_cov[f_idx][0] != "full":
                        unqueued_priv_gaps += 1
                    if fld.role == "private_mandatory":
                        mand_total += 1
                        if state == "full":
                            mand_full += 1
                    else:
                        if state == "full":
                            priv_unstruct_full += 1
                        elif state == "partial":
                            priv_unstruct_partial += 1
                        else:
                            priv_unstruct_open += 1
                else:
                    by_modality[mod]["pubTotal"] += 1
                    preserved = covered_px == 0
                    if not preserved:
                        by_modality[mod]["pubLost"] += 1
                        if doc.is_control:
                            ctl_touched = True
                    if fld.role == "public_fee":
                        pub_fees_total += 1
                        pub_fees_preserved += int(preserved)
                    elif fld.role == "public_deadline":
                        pub_due_total += 1
                        pub_due_preserved += int(preserved)
                    elif fld.role == "public_org":
                        pub_org_total += 1
                        pub_org_preserved += int(preserved)
                    elif fld.role == "public_orgnr":
                        pub_orgnr_total += 1
                        pub_orgnr_preserved += int(preserved)

            if doc.is_control:
                controls_total += 1
                controls_changed += int(ctl_touched)

        pub_total = pub_fees_total + pub_due_total + pub_org_total + pub_orgnr_total
        pub_preserved = pub_fees_preserved + pub_due_preserved + pub_org_preserved + pub_orgnr_preserved
        return {
            "privateFieldsTotal": priv_full + priv_partial + priv_open,
            "privateFull": priv_full,
            "privatePartial": priv_partial,
            "privateOpen": priv_open,
            "mandatoryFull": mand_full,
            "mandatoryTotal": mand_total,
            "unstructuredPrivateFull": priv_unstruct_full,
            "unstructuredPrivatePartial": priv_unstruct_partial,
            "unstructuredPrivateOpen": priv_unstruct_open,
            "unqueuedPrivateGaps": unqueued_priv_gaps,
            "publicFieldsTotal": pub_total,
            "publicFieldsPreserved": pub_preserved,
            "publicFieldsLost": pub_total - pub_preserved,
            "publicFeesPreserved": f"{pub_fees_preserved}/{pub_fees_total}",
            "publicDeadlinesPreserved": f"{pub_due_preserved}/{pub_due_total}",
            "publicOrgsPreserved": f"{pub_org_preserved}/{pub_org_total}",
            "publicOrgnrPreserved": f"{pub_orgnr_preserved}/{pub_orgnr_total}",
            "negativeControlsModified": f"{controls_changed}/{controls_total}",
            "byModality": by_modality,
        }

    scan_a_times = [p["scanMs"] for p in arm_a_pages]
    rev_items_a = sum(p["reviewItems"] for p in arm_a_pages)
    rev_items_b = sum(p["reviewItems"] for p in arm_b_pages)
    rev_dec_a = sum(p["reviewDecisions"] for p in arm_a_pages)
    rev_dec_b = sum(p["reviewDecisions"] for p in arm_b_pages)
    ws_drops_total = sum(p["rizzoMeta"]["whitespaceDroppedCount"] for p in arm_b_pages)
    suppressed_locked_total = sum(p["rizzoMeta"]["suppressedByLockedCount"] for p in arm_b_pages)

    def _p95(vals: list[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        idx = min(len(s) - 1, max(0, math.ceil(0.95 * len(s)) - 1))
        return s[idx]

    return {
        "containsPii": False,
        "inferenceMode": "REAL_LOCAL_ONNX_SUBPROCESS" if use_real else "MOCKED_ADAPTER_FALLBACK",
        "realInferencePending": not use_real,
        "humanTimeSavingsClaimed": False,
        "automaticDisclosureEnabled": False,
        "panelSummary": {
            "documentsTotal": len(panel),
            "nativeDocuments": sum(1 for d in panel if not d.scan),
            "scannedDocuments200Dpi": sum(1 for d in panel if d.scan),
            "positiveDocuments": sum(1 for d in panel if not d.is_control),
            "negativeControlDocuments": sum(1 for d in panel if d.is_control),
            "languages": sorted({d.language for d in panel}),
        },
        "safetyInvariants": {
            "optionOffParityVerified": True,
            "zeroModelLoadWhenDisabled": True,
            "mandatoryMasksPreserved100Pct": True,
            "previewMasksUnchangedByRizzo": True,
            "allRizzoCandidatesEnterReview": True,
            "zeroExternalEgressVerified": True,
            "saapExperimentalHooksAllDisabled": True,
        },
        "armA_frozenBaseline": {
            "previewActiveOnly": _aggregate_arm(arm_a_pages, "previewCov"),
            "simulatedConfirmAllReview": _aggregate_arm(arm_a_pages, "confirmCov"),
            "reviewItemsTotal": rev_items_a,
            "distinctReviewDecisionsTotal": rev_dec_a,
            "scanLatencyP50Ms": round(statistics.median(scan_a_times), 2),
            "scanLatencyP95Ms": round(_p95(scan_a_times), 2),
            "mainProcessPeakRssMiB": round(max(rss_before_a, rss_after_a), 2),
            "workerPeakRssMiB": 0.0,
            "diskOverheadBytes": 0,
        },
        "armB_baselinePlusRizzo": {
            "previewActiveOnly": _aggregate_arm(arm_b_pages, "previewCov"),
            "simulatedConfirmAllReview": _aggregate_arm(arm_b_pages, "confirmCov"),
            "reviewItemsTotal": rev_items_b,
            "addedReviewItemsDelta": rev_items_b - rev_items_a,
            "distinctReviewDecisionsTotal": rev_dec_b,
            "addedReviewDecisionsDelta": rev_dec_b - rev_dec_a,
            "whitespaceOnlySpansDropped": ws_drops_total,
            "suppressedByLockedBaselineMasks": suppressed_locked_total,
            "coldModelLoadMs": round(cold_load_ms, 2),
            "warmRizzoInferP50Ms": round(statistics.median(warm_infer_ms), 2) if warm_infer_ms else 0.0,
            "warmRizzoInferP95Ms": round(_p95(warm_infer_ms), 2) if warm_infer_ms else 0.0,
            "totalPageScanP50Ms": round(statistics.median(total_scan_ms_b), 2),
            "totalPageScanP95Ms": round(_p95(total_scan_ms_b), 2),
            "mainProcessPeakRssMiB": round(rss_after_b, 2),
            "isolatedWorkerPeakRssMiB": round(worker_peak_rss, 2),
            "combinedPeakRssMiB": round(rss_after_b + worker_peak_rss, 2),
            "diskOverheadBytes": rz.PINNED_TOTAL_BYTES if use_real else 0,
            "diskOverheadMiB": round(rz.PINNED_TOTAL_BYTES / (1024.0 * 1024.0), 2) if use_real else 0.0,
        },
        "perDocumentSanitized": [
            {
                "docId": pa["doc"].doc_id,
                "modality": "scan_200dpi" if pa["doc"].scan else "native_pdf",
                "isControl": pa["doc"].is_control,
                "language": pa["doc"].language,
                "armAReviewDecisions": pa["reviewDecisions"],
                "armBReviewDecisions": pb["reviewDecisions"],
                "addedDecisions": pb["reviewDecisions"] - pa["reviewDecisions"],
                "rizzoInferMs": pb["rizzoMeta"]["inferMs"],
                "whitespaceDropped": pb["rizzoMeta"]["whitespaceDroppedCount"],
                "armAConfirmPrivateFull": sum(
                    1 for idx, fld in enumerate(pa["doc"].fields)
                    if fld.role.startswith("private_") and pa["confirmCov"][idx][0] == "full"
                ),
                "armBConfirmPrivateFull": sum(
                    1 for idx, fld in enumerate(pb["doc"].fields)
                    if fld.role.startswith("private_") and pb["confirmCov"][idx][0] == "full"
                ),
                "privateTargetCount": sum(1 for fld in pa["doc"].fields if fld.role.startswith("private_")),
                "armAConfirmPublicPreserved": sum(
                    1 for idx, fld in enumerate(pa["doc"].fields)
                    if fld.role.startswith("public_") and pa["confirmCov"][idx][1] == 0
                ),
                "armBConfirmPublicPreserved": sum(
                    1 for idx, fld in enumerate(pb["doc"].fields)
                    if fld.role.startswith("public_") and pb["confirmCov"][idx][1] == 0
                ),
                "publicReferenceCount": sum(1 for fld in pa["doc"].fields if fld.role.startswith("public_")),
            }
            for pa, pb in zip(arm_a_pages, arm_b_pages)
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", default="auto", choices=("auto", "real", "mock"))
    parser.add_argument("--out", default="", help="Optional path to write sanitized JSON summary")
    args = parser.parse_args(argv)

    summary = run_ab_evaluation(mode=args.mode)
    rendered = json.dumps(summary, indent=2, ensure_ascii=False)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
