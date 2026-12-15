"""Offline end-to-end verification for the Norwegian Open Data Foundry connector (BRREG + TED) and RBAC enforcement."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import hub
import norway_open_data
import server


MOCK_ENTITY = {
    "organisasjonsnummer": "984512345",
    "navn": "FJORD AQUA NORD AS",
    "orgform": {"kode": "AS", "beskrivelse": "Aksjeselskap"},
    "naeringskode1": {"kode": "03.211", "beskrivelse": "Produksjon av matfisk i hav- og kystbasert akvakultur"},
    "forretningsadresse": {"adresse": ["Havneveien 12"], "postnummer": "9008", "poststed": "TROMSØ", "kommune": "TROMSØ"},
    "antallAnsatte": 48,
    "stiftelsesdato": "2018-04-12",
    "konkurs": False,
    "underAvvikling": False,
}

MOCK_ROLES = {
    "rollegrupper": [
        {
            "type": {"kode": "DAGL", "beskrivelse": "Daglig leder/ adm.direktør"},
            "roller": [
                {"type": {"beskrivelse": "Daglig leder"}, "person": {"navn": {"fornavn": "Henrik", "etternavn": "Solberg"}, "fodselsdato": "1981-05-14"}},
            ],
        },
        {
            "type": {"kode": "REVI", "beskrivelse": "Revisor"},
            "roller": [
                {"type": {"beskrivelse": "Revisor"}, "enhet": {"navn": ["NORDIC AUDIT AS"], "organisasjonsnummer": "912345678"}},
            ],
        },
    ]
}

MOCK_ACCOUNTS = [
    {
        "valuta": "NOK",
        "regnskapsperiode": {"fraDato": "2025-01-01", "tilDato": "2025-12-31"},
        "resultatregnskapResultat": {"driftsresultat": {"driftsinntekter": {"sumDriftsinntekter": 84500000}, "driftsresultat": -4200000}, "aarsresultat": -5100000},
        "egenkapitalGjeld": {"egenkapital": {"sumEgenkapital": -1250000}, "gjeldOversikt": {"sumGjeld": 61200000}},
    }
]

MOCK_TED_NOTICE = {
    "publication-number": "2026-104512",
    "notice-title": {"nob": "Rammeavtale for marin overvåking og drift — Tromsø kommune"},
    "buyer-name": {"nob": "Tromsø kommune"},
    "buyer-country": ["NOR"],
    "publication-date": "2026-11-20",
    "deadline-receipt-tender-date-lot": ["2026-12-20"],
    "classification-cpv": ["71354500"],
    "estimated-value-proc": 12500000,
    "estimated-value-cur-proc": "NOK",
}


def check():
    old_e = norway_open_data.fetch_brreg_entities
    old_r = norway_open_data.fetch_brreg_roles
    old_a = norway_open_data.fetch_brreg_accounts
    old_t = norway_open_data.fetch_ted_norway_tenders

    norway_open_data.fetch_brreg_entities = lambda **kw: [MOCK_ENTITY]
    norway_open_data.fetch_brreg_roles = lambda orgnr: MOCK_ROLES
    norway_open_data.fetch_brreg_accounts = lambda orgnr: MOCK_ACCOUNTS
    norway_open_data.fetch_ted_norway_tenders = lambda **kw: [MOCK_TED_NOTICE] if kw.get("notice_type") == "competition" else []

    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        vault = hub.KnowledgeHub(tmp_path / "no_test.db")
        old_work = server.media.WORK
        server.media.WORK = tmp_path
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
            # Verify CONTRACTOR cannot trigger Norway connector (HTTP 403).
            ctok = vault.rbac.create_token("Ext", "CONTRACTOR")["token"]
            try:
                req = Request(
                    f"{base}/api/hub/connectors/norway",
                    data=json.dumps({"query": "FJORD"}).encode("utf-8"),
                    headers={"X-Redactor": "local", "Content-Type": "application/json", "X-Redactor-Token": ctok},
                    method="POST",
                )
                client.open(req, timeout=5)
                raise AssertionError("CONTRACTOR should not be allowed to run Norway ingestion!")
            except HTTPError as err:
                assert err.code == 403

            # Run connector as ADMIN.
            req = Request(
                f"{base}/api/hub/connectors/norway",
                data=json.dumps({"query": "FJORD", "companyLimit": 1, "tenderLimit": 1}).encode("utf-8"),
                headers={"X-Redactor": "local", "Content-Type": "application/json"},
                method="POST",
            )
            with client.open(req, timeout=10) as resp:
                res = json.load(resp)
            assert res["companiesIngested"] == 1
            assert res["rolesLoaded"] == 1
            assert res["accountsLoaded"] == 1
            assert res["tendersIngested"] == 1
            assert len(res["negativeEquityDetected"]) == 1

            # Verify Foundry materialized Counterparty by 9-digit Org.nr and Contract by TED number!
            objs = vault.foundry.list_domain_objects(sanitized=True)
            obj_keys = {(o["objectType"], o["businessKey"]) for o in objs}
            assert ("Counterparty", "tax:984512345") in obj_keys, obj_keys
            assert ("Contract", "TED-2026-104512") in obj_keys, obj_keys
            check_registry_history(vault, client, base, objs)
        finally:
            httpd.shutdown()
            httpd.server_close()
            server.media.WORK = old_work
            server.HOST, server.PORT = old_host, old_port
            hub._DEFAULT_HUB = old_hub
            vault.close()
            norway_open_data.fetch_brreg_entities = old_e
            norway_open_data.fetch_brreg_roles = old_r
            norway_open_data.fetch_brreg_accounts = old_a
            norway_open_data.fetch_ted_norway_tenders = old_t

    print("OK: Norwegian Open Data Foundry connector (BRREG Enheter/Roller/Regnskap + TED Tenders + RBAC) passed!")


def check_registry_history(vault, client, base, objs):
    company = next(o for o in objs if o["businessKey"] == "tax:984512345")
    assert {link["relation"] for link in company["links"]} == {"MANAGER", "AUDITOR"}
    initial_id = company["links"][0]["sourceId"]
    person = next(o for o in objs if o["objectType"] == "Person")
    assert "Solberg" not in str(person) and "1981-05-14" not in str(person)

    def risks():
        return [a for a in vault.foundry.list_actions() if a["actionType"] == "NORWAY_REGISTRY_RISK"]

    def history():
        url = f"{base}/api/hub/objects/{company['uuid']}/history"
        with client.open(url, timeout=5) as resp:
            return json.load(resp)["links"]

    assert len(risks()) == 1 and risks()[0]["payload"]["year"] == 2025
    assert risks()[0]["payload"]["sourceId"] == initial_id
    assert len(history()) == 2 and all(item["current"] for item in history())
    notice = {**MOCK_TED_NOTICE, "publication-number": "998-2025",
              "buyer-name": "Fjord Aqua", "buyer-identifier": "984512345",
              "winner-name": {"nob": ["North, West AS", "South AS"]}}
    tender = norway_open_data.format_ted_notice_md(notice, "result").replace("Avtale nr. ", "Avtale nr.: ")
    src = vault.ingest_bytes("ted-nor-998-2025.md", tender.encode())
    assert vault.ingest_bytes("ted-nor-998-2025.md", tender.encode())["deduplicated"]
    tender_card = next(o for o in vault.foundry.list_domain_objects() if o["businessKey"] == "TED-998-2025")
    buyer, = [l for l in tender_card["links"] if l["relation"] == "BUYER"]
    assert buyer["uuid"] == company["uuid"] and buyer["title"] == company["title"]
    assert {l["title"] for l in tender_card["links"] if l["relation"] == "WINNER"} == {"North, West AS", "South AS"}
    assert any(item["sourceId"] == src["id"] and item["relation"] == "BUYER" for item in history())

    # A missing report must not replace the evidence for the last known negative equity.
    def snapshot(accounts):
        text = norway_open_data.format_company_dossier_md(MOCK_ENTITY, None, accounts)
        return vault.ingest_bytes("brreg-984512345.md", text.encode())

    snapshot([])
    assert risks()[0]["payload"]["sourceId"] == initial_id
    newer = {"regnskapsperiode": {"tilDato": "2026-12-31"},
             "egenkapitalGjeld": {"egenkapital": {"sumEgenkapital": 3000}}}
    latest = snapshot([*MOCK_ACCOUNTS, newer])
    assert not risks()
    assert {item["relation"] for item in history() if item["current"]} == {"BUYER"}
    assert {item["relation"] for item in history() if not item["current"]} == {"MANAGER", "AUDITOR"}
    assert vault.search("984512345")[0]["sourceId"] == latest["id"]
    vault.foundry.materialize_source(initial_id)
    updated = next(o for o in vault.foundry.list_domain_objects() if o["uuid"] == company["uuid"])
    assert {l["relation"] for l in updated["links"]} == {"BUYER"}
    assert set(updated["properties"]["equityHistory"]) == {"2025", "2026"}
    assert not risks() and len(history()) == 3
    assert not vault.conn.execute("PRAGMA foreign_key_check").fetchall()


if __name__ == "__main__":
    check()
