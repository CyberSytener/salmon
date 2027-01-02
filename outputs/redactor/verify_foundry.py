"""End-to-end verification for Palantir Foundry layer: Contracts/Invoices/Payments/MDM, Actions, Lineage, Virtual Tables, SQL Security, and LoRA QA loop."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

import hub
import server

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "training"))
import pipeline


def api_post(client, url, payload, headers=None):
    hdrs = {"X-Redactor": "local", "Content-Type": "application/json", **(headers or {})}
    body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(url, data=body, headers=hdrs, method="POST")
    with client.open(req, timeout=10) as resp:
        return json.load(resp)


def check():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        vault = hub.KnowledgeHub(tmp_path / "foundry_test.db")
        old_hub = hub._DEFAULT_HUB
        old_host, old_port = server.HOST, server.PORT
        httpd = server.LocalServer(("127.0.0.1", 0), server.Handler)
        port = httpd.server_address[1]
        server.HOST, server.PORT = "127.0.0.1", port
        hub._DEFAULT_HUB = vault
        Thread(target=httpd.serve_forever, daemon=True).start()
        client = build_opener(ProxyHandler({}))
        base = f"http://127.0.0.1:{port}"

        try:
            # 1. Ingest Contract with ООО "СеверМаш" (ИНН 7707083893), limit 500,000 RUB.
            contract_txt = (
                "Договор №ДГ-2026-55\n"
                "Дата: 2026-01-15\n"
                'Заказчик: ООО "СеверМаш", ИНН: 7707083893\n'
                "Контакт: fin.dir@severmash.test\n"
                "Оборудование: Насосный агрегат CH-204\n"
                "Сумма: 500000 RUB\n"
            ).encode("utf-8")
            c_src = api_post(
                client, f"{base}/api/hub/ingest", contract_txt,
                headers={"Content-Type": "application/octet-stream", "X-Filename": quote("contract-55.txt")},
            )
            assert c_src["build"]["status"] == "SUCCEEDED"

            # 2. Ingest CSV Invoice Register: two invoices (300k overdue + 250k = 550k > 500k contract limit!).
            from datetime import date, timedelta
            due_soon = (date.today() + timedelta(days=15)).isoformat()
            due_alt = (date.today() + timedelta(days=10)).isoformat()
            invoices_csv = (
                "счет;договор;контрагент;инн;сумма;валюта;срок;статус\n"
                "СЧ-901;ДГ-2026-55;СеверМаш;7707083893;300000;RUB;2026-05-01;не оплачен\n"
                f"СЧ-902;ДГ-2026-55;СеверМаш;7707083893;250000;RUB;{due_soon};не оплачен\n"
            ).encode("utf-8")
            api_post(
                client, f"{base}/api/hub/ingest", invoices_csv,
                headers={"Content-Type": "text/csv", "X-Filename": quote("invoices.csv")},
            )

            # 3. Ingest both an exact punctuation variant ("Север-Маш" -> auto-consolidated) and an OCR typo ("СеверМашъ" -> fuzzy MDM action).
            fuzzy_note = (
                'Письмо от контрагента: ООО "Север-Маш"\n'
                'Плательщик в скане: ООО "СеверМашъ"\n'
                'Тема: Запрос акта сверки по CH-204\n'
            ).encode("utf-8")
            api_post(
                client, f"{base}/api/hub/ingest", fuzzy_note,
                headers={"Content-Type": "text/plain", "X-Filename": quote("letter-fuzzy.txt")},
            )

            with client.open(f"{base}/api/hub/actions?status=OPEN&sanitized=1", timeout=5) as r:
                open_actions = json.load(r)["actions"]
            action_types = {a["actionType"] for a in open_actions}
            assert "SEND_PAYMENT_REMINDER" in action_types, open_actions
            assert "AUDIT_AMOUNT_MISMATCH" in action_types, open_actions
            assert "RESOLVE_MDM_DUPLICATE" in action_types, open_actions

            with client.open(f"{base}/api/hub/metrics", timeout=5) as r:
                metrics = json.load(r)
            assert metrics["businessOntology"]["unpaidInvoicesCount"] == 2
            assert metrics["businessOntology"]["overdueInvoicesCount"] == 1
            assert metrics["businessOntology"]["unpaidInvoicesTotalAmount"] == 550000.0

            # 4. Push real-time Inbound Webhook Payment settling СЧ-901 (300,000 RUB) -> auto-reconciles СЧ-901 to 'paid'!
            payment_event = {
                "платеж": "ПП-44",
                "счет": "СЧ-901",
                "инн": "7707083893",
                "сумма": "300000",
                "валюта": "RUB",
                "дата": "2026-12-11",
            }
            api_post(client, f"{base}/api/hub/webhook/1c_bank", payment_event)

            with client.open(f"{base}/api/hub/metrics", timeout=5) as r:
                metrics_after = json.load(r)
            assert metrics_after["businessOntology"]["unpaidInvoicesCount"] == 1, metrics_after
            assert metrics_after["businessOntology"]["unpaidInvoicesTotalAmount"] == 250000.0, metrics_after

            # 5. Execute MDM Duplicate Merge Action via Ontology Actions API.
            mdm_act = next(a for a in open_actions if a["actionType"] == "RESOLVE_MDM_DUPLICATE")
            exec_res = api_post(client, f"{base}/api/hub/actions/{mdm_act['id']}", {"decision": "EXECUTED"})
            assert exec_res["status"] == "EXECUTED"
            with client.open(f"{base}/api/hub/objects?type=Counterparty&sanitized=1", timeout=5) as r:
                cps = json.load(r)["objects"]
            assert len(cps) == 1, f"Expected 1 consolidated Master Counterparty after MDM merge, got {cps}"

            # 6. Test MMDP Zero-Copy Virtual Table + Federated SQL Join + C-Level Column Security!
            ext_csv = tmp_path / "erp_tariffs.csv"
            ext_csv.write_text("contract_key,sla_tier,region\nДГ-2026-55,PLATINUM,NORDIC\n", encoding="utf-8")
            vt = api_post(client, f"{base}/api/hub/vtabs", {"name": "erp", "path": str(ext_csv)})
            assert vt["columns"] == ["contract_key", "sla_tier", "region"]

            fed = api_post(client, f"{base}/api/hub/sql", {
                "sql": (
                    "SELECT d.business_key, d.amount, e.sla_tier, e.region "
                    "FROM domain_objects d JOIN vtab_erp e ON e.contract_key = d.business_key "
                    "WHERE d.object_type = 'Contract'"
                ),
                "sanitized": True,
            })
            assert fed["rows"] == [["ДГ-2026-55", 500000.0, "PLATINUM", "NORDIC"]], fed

            # C-level authorizer must return NULL for raw_text in DECLASSIFIED mode!
            sec_check = api_post(client, f"{base}/api/hub/sql", {
                "sql": "SELECT raw_text, sanitized_text FROM sources WHERE id = 1",
                "sanitized": True,
            })
            assert sec_check["rows"][0][0] is None, "C-level authorizer failed to mask raw_text!"
            assert "fin.dir@severmash.test" not in sec_check["rows"][0][1]
            assert "[CONTACT_" in sec_check["rows"][0][1]

            # Mutation SQL must be rejected with HTTP 400.
            try:
                api_post(client, f"{base}/api/hub/sql", {"sql": "DELETE FROM sources"})
                raise AssertionError("Mutation SQL was not blocked!")
            except HTTPError as err:
                assert err.code == 400

            # 7. Test Lineage DAG, Open CSV Dataset export, and Human-Verified LoRA Training JSONL export!
            with client.open(f"{base}/api/hub/lineage", timeout=5) as r:
                lin = json.load(r)
            assert len(lin["builds"]) >= 4 and len(lin["edges"]) >= 6 and len(lin["auditLog"]) >= 5

            with client.open(f"{base}/api/hub/dataset/invoices?fmt=csv&sanitized=1", timeout=5) as r:
                csv_export = r.read().decode("utf-8-sig")
            assert "СЧ-901" in csv_export and "paid" in csv_export and "СЧ-902" in csv_export

            api_post(client, f"{base}/api/hub/verify", {
                "targetKind": "source", "targetId": c_src["id"], "status": "VERIFIED", "note": "Проверено аналитиком",
            })
            with client.open(f"{base}/api/hub/dataset/training", timeout=5) as r:
                train_bytes = r.read()
            train_file = tmp_path / "verified-training.jsonl"
            train_file.write_bytes(train_bytes)
            examples, _ = pipeline.read_examples(train_file)
            assert len(examples) == 1 and any(m["quote"] == "fin.dir@severmash.test" for m in examples[0]["matches"])

            # 8. Test HyperAuto Pipeline Builder on external Virtual Table!
            ext_inv = tmp_path / "crm_feed.csv"
            ext_inv.write_text(
                "invoice_no,customer_name,total_amount,currency,due_date\n"
                f"INV-777,Nordic Pump AS,180000,RUB,{due_alt}\n",
                encoding="utf-8",
            )
            api_post(client, f"{base}/api/hub/vtabs", {"name": "crm_feed", "path": str(ext_inv)})
            hyper = api_post(client, f"{base}/api/hub/hyperauto", {"vtab": "crm_feed", "autoRun": True})
            assert hyper["pipeline"]["targetObjectType"] == "Invoice"
            assert hyper["run"]["objectsUpserted"] == 1

            # 9. Test Declarative Custom SQL Business Rule!
            rule_res = api_post(client, f"{base}/api/hub/rules", {
                "name": "Крупные открытые счета",
                "actionType": "LARGE_EXPOSURE_ALERT",
                "severity": "HIGH",
                "sql": "SELECT uuid, 'Крупный долг: ' || title FROM domain_objects WHERE object_type='Invoice' AND status!='paid' AND amount >= 200000",
            })
            assert rule_res["matchesNow"] >= 1

            # 10. Test In-Memory Ontology Branching & What-If Scenario Simulator (zero mutation of live DB!).
            with client.open(f"{base}/api/hub/metrics", timeout=5) as r:
                before_sim = json.load(r)["businessOntology"]

            sim_future = api_post(client, f"{base}/api/hub/simulate", {
                "dateShiftDays": 45,
                "contractLimitDeltaPct": -20,
                "sanitized": True,
            })
            assert sim_future["delta"]["overdueCount"] >= 2, sim_future

            sim_pay = api_post(client, f"{base}/api/hub/simulate", {
                "dateShiftDays": 0,
                "hypotheticalPayments": [{"invoice": "СЧ-902", "amount": 250000, "currency": "RUB"}],
                "sanitized": True,
            })
            assert sim_pay["delta"]["unpaidCount"] == -1 and sim_pay["delta"]["unpaidAmount"] == -250000.0, sim_pay

            with client.open(f"{base}/api/hub/metrics", timeout=5) as r:
                after_sim = json.load(r)["businessOntology"]
            assert before_sim == after_sim, "What-If simulation mutated production Ontology!"
        finally:
            httpd.shutdown()
            httpd.server_close()
            server.HOST, server.PORT = old_host, old_port
            hub._DEFAULT_HUB = old_hub
            vault.close()

    print("OK: Foundry Domain Ontology (Contracts/Invoices/Payments/MDM), Auto-Reconciliation, Actions, Lineage, Virtual Tables, Sandboxed SQL, and Verified LoRA Loop passed!")


if __name__ == "__main__":
    check()
