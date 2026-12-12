"""End-to-end verification for multi-source ingestion, checksum PII rules, FTS5 search, and HTTP API."""

from email.message import EmailMessage
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener
import zipfile

import pymupdf

import hub
import server


HERE = Path(__file__).resolve().parent


def make_docx_bytes(client_email, client_phone, iban, card):
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '</Types>'
    )
    core_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<dc:title>Сервисный договор CH-204</dc:title>'
        '<dc:creator>Service Ops</dc:creator>'
        '</cp:coreProperties>'
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        '<w:p><w:r><w:t>Оборудование: Насосная станция CH-204</w:t></w:r></w:p>'
        f'<w:p><w:r><w:t>Контакт заказчика: {client_email}, тел. {client_phone}</w:t></w:r></w:p>'
        '<w:tbl><w:tr>'
        '<w:tc><w:p><w:r><w:t>IBAN</w:t></w:r></w:p></w:tc>'
        f'<w:tc><w:p><w:r><w:t>{iban}</w:t></w:r></w:p></w:tc>'
        '</w:tr></w:tbl>'
        '</w:body></w:document>'
    )
    comments_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:comment w:id="0" w:author="Auditor"><w:p><w:r><w:t>Карта оплаты: {card}</w:t></w:r></w:p></w:comment>'
        '</w:comments>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("docProps/core.xml", core_xml)
        zf.writestr("word/document.xml", doc_xml)
        zf.writestr("word/comments.xml", comments_xml)
    return buf.getvalue()


def make_xlsx_bytes(client_phone, ru_phone):
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Заявки" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>'
    )
    shared_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<si><t>Узел</t></si><si><t>Телефон</t></si><si><t>Дежурный</t></si>'
        f'<si><t>Насос CH-204</t></si><si><t>{client_phone}</t></si><si><t>{ru_phone}</t></si>'
        '</sst>'
    )
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2" t="s"><v>4</v></c><c r="C2" t="s"><v>5</v></c></row>'
        '</sheetData></worksheet>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/sharedStrings.xml", shared_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def make_pdf_bytes(client_email, soft_phone):
    with pymupdf.open() as doc:
        page = doc.new_page(width=460, height=280)
        page.insert_text((36, 54), "Inspection card CH-204 (2026-12-11)", fontsize=14)
        page.insert_text((36, 92), f"Email: {client_email}", fontsize=12)
        page.insert_text((36, 124), f"Phone: {soft_phone}", fontsize=12)
        page.insert_text((36, 160), "Status: vibrations detected on pump bearing", fontsize=12)
        return doc.tobytes(deflate=True)


def make_eml_bytes(client_email, api_token):
    msg = EmailMessage()
    msg["Subject"] = "Инцидент по насосу CH-204"
    msg["From"] = client_email
    msg["To"] = "support@contractor.invalid"
    msg.set_content("Добрый день! Прикладываю веб-карточку диагностики вибрации подшипника.")
    html_attachment = (
        "<!doctype html><html><head><title>Диагностика CH-204</title><script>var secret='ignore';</script></head>"
        f"<body><h1>Стенд CH-204</h1><p>Ключ телеметрии: {api_token}</p><p>Статус: требует замены</p></body></html>"
    ).encode("utf-8")
    msg.add_attachment(html_attachment, maintype="text", subtype="html", filename="diag.html")
    return msg.as_bytes()


def make_zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("notes.md", "# Регламент CH-204\nИнтервал проверки: 14 дней\n")
        zf.writestr("telemetry.json", json.dumps({"unit": "CH-204", "rpm": 1480, "owner_email": "ops.lead@example.test"}))
        zf.writestr("metrics.csv", "unit;vibration_mm_s;contact\nCH-204;7.4;ops.lead@example.test\n")
    return buf.getvalue()


def check():
    # 1. Verify checksum validators (positive & negative controls).
    valid_iban = "NO93 8601 1117 947"
    bad_iban = "NO00 8601 1117 947"
    valid_card = "4532 0151 1283 0366"
    bad_card = "4532 0151 1283 0367"
    assert server.valid_iban(valid_iban) and not server.valid_iban(bad_iban)
    assert server.valid_luhn(valid_card) and not server.valid_luhn(bad_card)

    email_addr = "marina.client@example.test"
    phone_us = "+1 (202) 555-0148"
    phone_us_alt = "202-555-0148"
    phone_ru = "8 (916) 555-34-12"
    token = "sk-live-AbCdEf1234567890XyZ"

    with TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "vault.db"
        vault = hub.KnowledgeHub(db_path)
        try:
            pdf_bytes = make_pdf_bytes(email_addr, phone_us)
            r_pdf = vault.ingest_bytes("report.pdf", pdf_bytes)
            assert not r_pdf["deduplicated"] and r_pdf["kind"] == "pdf"
            r_pdf_dup = vault.ingest_bytes("report-copy.pdf", pdf_bytes)
            assert r_pdf_dup["deduplicated"] and r_pdf_dup["id"] == r_pdf["id"]

            r_docx = vault.ingest_bytes("contract.docx", make_docx_bytes(email_addr, phone_us_alt, valid_iban, valid_card))
            assert r_docx["kind"] == "docx" and r_docx["title"] == "Сервисный договор CH-204"

            r_xlsx = vault.ingest_bytes("schedule.xlsx", make_xlsx_bytes(phone_us, phone_ru))
            assert r_xlsx["kind"] == "xlsx"

            r_eml = vault.ingest_bytes("ticket.eml", make_eml_bytes(email_addr, token))
            assert r_eml["kind"] == "eml" and len(r_eml.get("children", [])) == 1
            assert r_eml["children"][0]["kind"] == "html"

            r_zip = vault.ingest_bytes("packet.zip", make_zip_bytes())
            assert r_zip["kind"] == "zip" and len(r_zip.get("children", [])) == 3

            pilot_photo = HERE / "pilot/Cases/A/photo.png"
            if pilot_photo.is_file():
                r_photo = vault.ingest_bytes("photo.png", pilot_photo.read_bytes())
                assert r_photo["kind"] == "photo" and r_photo["entityCount"] >= 2

            st = vault.stats()
            assert st["sources"] >= 9 and st["crossDocumentEntities"] >= 3, st

            # Verify cross-document canonical linking for email and phone (+1 202 555 0148 == 202-555-0148).
            linked = vault.entities(min_sources=2, sanitized=False)
            linked_values = {item["value"] for item in linked}
            assert email_addr in linked_values, linked_values
            assert any("555" in val and "0148" in val for val in linked_values), linked_values

            # Verify sanitized FTS5 search hides raw PII while keeping pseudonyms and equipment codes searchable.
            hits_safe = vault.search("CH-204", sanitized=True, limit=20)
            assert len(hits_safe) >= 5
            joined_safe = "\n".join(h["text"] for h in hits_safe)
            assert email_addr not in joined_safe
            assert valid_iban not in joined_safe
            assert valid_card not in joined_safe
            assert token not in joined_safe
            assert "[CONTACT_" in joined_safe or "[FINANCIAL_" in joined_safe or "[SECRET_" in joined_safe

            hits_raw = vault.search("marina.client", sanitized=False, limit=10)
            assert len(hits_raw) >= 2 and any(email_addr in h["text"] for h in hits_raw)
        finally:
            vault.close()

        # 2. Verify live HTTP API endpoints through server.LocalServer.
        test_vault = hub.KnowledgeHub(db_path)
        old_hub = hub._DEFAULT_HUB
        old_host, old_port = server.HOST, server.PORT
        httpd = server.LocalServer(("127.0.0.1", 0), server.Handler)
        port = httpd.server_address[1]
        server.HOST, server.PORT = "127.0.0.1", port
        hub._DEFAULT_HUB = test_vault
        worker = Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        client = build_opener(ProxyHandler({}))
        base = f"http://127.0.0.1:{port}"
        try:
            with client.open(f"{base}/api/hub/stats", timeout=5) as resp:
                api_stats = json.load(resp)
            assert api_stats["sources"] == st["sources"]

            md_bytes = "Проект: Salmon Hub\nКлиент: marina.client@example.test\n".encode("utf-8")
            req = Request(
                f"{base}/api/hub/ingest",
                data=md_bytes,
                headers={"X-Redactor": "local", "X-Filename": quote("Заметка.md")},
                method="POST",
            )
            with client.open(req, timeout=5) as resp:
                ingested = json.load(resp)
            assert ingested["kind"] == "text" and ingested["name"] == "Заметка.md"

            sreq = Request(
                f"{base}/api/hub/search",
                data=json.dumps({"query": "Salmon", "sanitized": True}).encode("utf-8"),
                headers={"X-Redactor": "local", "Content-Type": "application/json"},
                method="POST",
            )
            with client.open(sreq, timeout=5) as resp:
                sres = json.load(resp)["results"]
            assert len(sres) == 1 and "marina.client@example.test" not in sres[0]["text"]
            assert "[CONTACT_" in sres[0]["text"]

            # 3. Verify Palantir Ontology: operational asset CH-204 stays readable in sanitized mode!
            with client.open(f"{base}/api/hub/entities?kind=asset&sanitized=1", timeout=5) as resp:
                assets = json.load(resp)["entities"]
            ch204 = next((a for a in assets if a["value"] == "CH-204"), None)
            assert ch204 is not None and not ch204["sensitive"] and ch204["sourceCount"] >= 5, assets

            # 4. Verify Gotham Link-Analysis Graph & 360° Dossier (JSON + Markdown).
            with client.open(f"{base}/api/hub/graph?sanitized=1&focus={ch204['id']}", timeout=5) as resp:
                graph = json.load(resp)
            relations = {e["relation"] for e in graph["edges"]}
            assert "MENTIONED_IN" in relations and "CO_OCCURS" in relations, relations

            with client.open(f"{base}/api/hub/dossier/{ch204['id']}?sanitized=1&format=md", timeout=5) as resp:
                dossier_md = resp.read().decode("utf-8")
            assert "CH-204" in dossier_md and email_addr not in dossier_md and "[CONTACT_" in dossier_md

            # 5. Verify Chronological Timeline & AIP Grounded Analyst.
            with client.open(f"{base}/api/hub/timeline?sanitized=1", timeout=5) as resp:
                events = json.load(resp)["events"]
            assert any(ev["date"] == "2026-12-11" for ev in events), events

            areq = Request(
                f"{base}/api/hub/ask",
                data=json.dumps({"question": "CH-204 вибрация", "sanitized": True, "model": False}).encode("utf-8"),
                headers={"X-Redactor": "local", "Content-Type": "application/json"},
                method="POST",
            )
            with client.open(areq, timeout=5) as resp:
                aip = json.load(resp)
            assert aip["clearance"] == "DECLASSIFIED" and "CH-204" in aip["answer"] and email_addr not in aip["answer"]

            # 6. Verify Foundry Folder Connector registration & sync + Entity Resolution merge.
            drop_dir = Path(tmp) / "watch_drop"
            drop_dir.mkdir()
            (drop_dir / "field-log.txt").write_text("Дата: 11.12.2026\nУзел: CH-204\nДежурный: alt.alias@example.test\n", encoding="utf-8")
            creq = Request(
                f"{base}/api/hub/connectors",
                data=json.dumps({"path": str(drop_dir), "label": "Field Drop"}).encode("utf-8"),
                headers={"X-Redactor": "local", "Content-Type": "application/json"},
                method="POST",
            )
            with client.open(creq, timeout=5) as resp:
                c_out = json.load(resp)
            assert c_out["sync"]["newSources"] == 1

            with client.open(f"{base}/api/hub/entities?kind=contact&sanitized=1", timeout=5) as resp:
                contacts = json.load(resp)["entities"]
            assert len(contacts) >= 2
            mreq = Request(
                f"{base}/api/hub/merge",
                data=json.dumps({"primaryId": contacts[0]["id"], "secondaryId": contacts[-1]["id"]}).encode("utf-8"),
                headers={"X-Redactor": "local", "Content-Type": "application/json"},
                method="POST",
            )
            with client.open(mreq, timeout=5) as resp:
                merged = json.load(resp)
            assert merged["id"] == contacts[0]["id"]

            # 7. Verify Declassified Case Packet (.zip) with sanitized editable DOCX, XLSX, and native-redacted PDF!
            with client.open(f"{base}/api/hub/packet?focus={ch204['id']}", timeout=10) as resp:
                packet_bytes = resp.read()
            with zipfile.ZipFile(io.BytesIO(packet_bytes)) as pkt:
                names = pkt.namelist()
                assert "DOSSIER.md" in names and "MANIFEST.json" in names, names
                manifest = json.loads(pkt.read("MANIFEST.json"))
                assert manifest["marking"] == "DECLASSIFIED_PSEUDONYMIZED" and len(manifest["files"]) >= 4
                docx_entry = next(n for n in names if n.endswith("-declassified.docx"))
                _, docx_meta, docx_secs = hub.parse_docx_bytes(pkt.read(docx_entry))
                docx_flat = "\n".join(line for _, lines in docx_secs for line in lines)
                assert "CH-204" in docx_flat and email_addr not in docx_flat and valid_iban not in docx_flat
                assert valid_card not in docx_flat and not docx_meta.get("author"), (docx_flat, docx_meta)

                xlsx_entry = next(n for n in names if n.endswith("-declassified.xlsx"))
                _, _, xlsx_secs = hub.parse_xlsx_bytes(pkt.read(xlsx_entry))
                xlsx_flat = "\n".join(line for _, lines in xlsx_secs for line in lines)
                assert "CH-204" in xlsx_flat and phone_ru not in xlsx_flat and "[CONTACT_" in xlsx_flat, xlsx_flat

                pdf_entry = next(n for n in names if n.endswith("-declassified.pdf"))
                with pymupdf.open(stream=pkt.read(pdf_entry), filetype="pdf") as clean_pdf:
                    pdf_text = clean_pdf[0].get_text()
                    assert "CH-204" in pdf_text and "vibrations detected" in pdf_text, pdf_text
                    assert email_addr not in pdf_text and "555-0148" not in pdf_text, pdf_text

            # 8. Verify Safe Cloud AIP Bridge (scrubs raw PII even from the user's question + local rehydration) & SSRF guard.
            cbreq = Request(
                f"{base}/api/hub/cloud-bridge",
                data=json.dumps({"question": f"Что сообщал {email_addr} про CH-204?"}).encode("utf-8"),
                headers={"X-Redactor": "local", "Content-Type": "application/json"},
                method="POST",
            )
            with client.open(cbreq, timeout=5) as resp:
                cb = json.load(resp)
            assert email_addr not in cb["safeQuestion"] and email_addr not in cb["safePrompt"]
            assert "[CONTACT_" in cb["safeQuestion"] and "CH-204" in cb["safePrompt"]

            rhreq = Request(
                f"{base}/api/hub/cloud-bridge",
                data=json.dumps({"rehydrate": f"Клиент {cb['safeQuestion']}"}).encode("utf-8"),
                headers={"X-Redactor": "local", "Content-Type": "application/json"},
                method="POST",
            )
            with client.open(rhreq, timeout=5) as resp:
                rh = json.load(resp)
            assert email_addr in rh["text"] or "alt.alias@example.test" in rh["text"], rh

            try:
                test_vault.ingest_url("http://127.0.0.1:8770/api/health")
                raise AssertionError("SSRF loopback guard failed to block 127.0.0.1")
            except ValueError:
                pass
        finally:
            httpd.shutdown()
            httpd.server_close()
            server.HOST, server.PORT = old_host, old_port
            hub._DEFAULT_HUB = old_hub
            test_vault.close()

    print("OK: multi-source connectors (PDF/DOCX/XLSX/CSV/EML/HTML/JSON/MD/ZIP/Photo), checksum PII, FTS5, entity graph, and HTTP API.")


if __name__ == "__main__":
    check()
