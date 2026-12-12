"""End-to-end verification for Zero-Trust RBAC, DPAPI/PBKDF2 key wrapping, and zero-leak AES-256-GCM SQLite & blob encryption."""

import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener
import zipfile
import io

import hub
import security
import server
import verify_hub


def http_call(client, method, url, payload=None, token=None, extra_headers=None):
    headers = {"X-Redactor": "local", **(extra_headers or {})}
    if token:
        headers["X-Redactor-Token"] = token
    body = None
    if payload is not None:
        if isinstance(payload, bytes):
            body = payload
            headers.setdefault("Content-Type", "application/octet-stream")
        else:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
    req = Request(url, data=body, headers=headers, method=method)
    with client.open(req, timeout=10) as resp:
        raw = resp.read()
        ctype = resp.headers.get("Content-Type", "")
        return (json.loads(raw) if "application/json" in ctype else raw), resp.status


def expect_http_error(client, method, url, expected_code, payload=None, token=None):
    try:
        http_call(client, method, url, payload=payload, token=token)
        raise AssertionError(f"Expected HTTP {expected_code} on {method} {url}, but succeeded!")
    except HTTPError as err:
        assert err.code == expected_code, f"Expected HTTP {expected_code} on {url}, got {err.code}"


def check():
    # 1. Cross-backend NIST AES-256-GCM interoperability (OpenSSL cryptography <-> Windows CNG bcrypt.dll) + tamper test.
    key = secrets.token_bytes(32)
    sample = "Секретный контракт СеверМаш · NO93 8601 1117 947".encode("utf-8")
    aad = b"salmon:test:v1"
    nonce, tag, ct = security.aes_gcm_encrypt(key, sample, aad, force_cng=False)
    if sys.platform == "win32":
        dec_cng = security.aes_gcm_decrypt(key, nonce, tag, ct, aad, force_cng=True)
        assert dec_cng == sample
        n2, t2, ct2 = security.aes_gcm_encrypt(key, sample, aad, force_cng=True)
        assert security.aes_gcm_decrypt(key, n2, t2, ct2, aad, force_cng=False) == sample
        sealed = security.dpapi_protect(key)
        assert sealed != key and security.dpapi_unprotect(sealed) == key

    flipped_ct = bytes([ct[0] ^ 0x01]) + ct[1:]
    for use_cng in ([False, True] if sys.platform == "win32" else [False]):
        try:
            security.aes_gcm_decrypt(key, nonce, tag, flipped_ct, aad, force_cng=use_cng)
            raise AssertionError("Tampered AES-256-GCM ciphertext must fail authentication!")
        except security.CipherTamperError:
            pass

    # 2. Zero-Plaintext-PII on Disk + Vault Lock/Unlock + Passphrase Key Wrap + RBAC enforcement.
    pii_email = "k.sorokin.vip@nordic-salmon.test"
    pii_phone = "+1 (202) 555-0199"
    pii_iban = "NO93 8601 1117 947"
    pii_card = "4532 0151 1283 0366"
    pii_token = "sk-live-TopSecretToken987654321"

    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        db_path = tmp_path / "vault_sec.db"
        vault = hub.KnowledgeHub(db_path)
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
            docx_bytes = verify_hub.make_docx_bytes(pii_email, pii_phone, pii_iban, pii_card)
            eml_bytes = verify_hub.make_eml_bytes(pii_email, pii_token)
            r1, _ = http_call(
                client, "POST", f"{base}/api/hub/ingest", docx_bytes,
                extra_headers={"X-Filename": quote("classified-contract.docx")},
            )
            http_call(
                client, "POST", f"{base}/api/hub/ingest", eml_bytes,
                extra_headers={"X-Filename": quote("incident-secret.eml")},
            )

            # Force SQLite WAL checkpoint and inspect raw database bytes on disk!
            with vault.lock:
                vault.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            disk_bytes = db_path.read_bytes()
            wal_path = Path(f"{db_path}-wal")
            if wal_path.is_file():
                disk_bytes += wal_path.read_bytes()

            for forbidden in (
                pii_email.encode("utf-8"),
                b"555-0199",
                b"8601 1117 947",
                b"86011117947",
                b"1283 0366",
                b"TopSecretToken987654321",
            ):
                assert forbidden not in disk_bytes, f"Plaintext PII leaked onto SQLite disk image: {forbidden!r}"
            assert security.BLOB_MAGIC in disk_bytes, "Expected encrypted SLMB1 blob header on disk"
            assert b"SLM1$" in disk_bytes, "Expected encrypted SLM1$ text column envelopes on disk"

            # Verify zero FTS5 oracle leak in DECLASSIFIED search, while CLASSIFIED search succeeds!
            declass_hits = vault.search("sorokin", sanitized=True)
            assert declass_hits == [], f"FTS5 oracle leaked sensitive match in DECLASSIFIED mode: {declass_hits}"
            class_hits = vault.search("sorokin", sanitized=False)
            assert len(class_hits) >= 2 and any(pii_email in h["text"] for h in class_hits)

            # 3. Mint RBAC Tokens (ADMIN, ANALYST, AUDITOR, CONTRACTOR) and switch to Strict Zero-Trust Mode (NONE).
            admin_tok, _ = http_call(client, "POST", f"{base}/api/hub/security/tokens",
                                     {"label": "SecAdmin", "role": "ADMIN", "actor": "sec-admin"})
            analyst_tok, _ = http_call(client, "POST", f"{base}/api/hub/security/tokens",
                                       {"label": "LeadAnalyst", "role": "ANALYST", "actor": "lead-analyst"})
            auditor_tok, _ = http_call(client, "POST", f"{base}/api/hub/security/tokens",
                                       {"label": "Compliance", "role": "AUDITOR", "actor": "compliance-auditor"})
            contractor_tok, _ = http_call(client, "POST", f"{base}/api/hub/security/tokens",
                                          {"label": "ExtContractor", "role": "CONTRACTOR", "actor": "ext-contractor"})

            # Raw token string must NEVER appear in SQLite on disk (only SHA-256 hash).
            with vault.lock:
                vault.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            assert contractor_tok["token"].encode("utf-8") not in db_path.read_bytes()

            http_call(client, "POST", f"{base}/api/hub/security/policy",
                      {"anonymousRole": "NONE"}, token=admin_tok["token"])

            # Missing token in NONE mode -> HTTP 401 Unauthorized.
            expect_http_error(client, "GET", f"{base}/api/hub/stats", 401)
            expect_http_error(client, "GET", f"{base}/api/hub/stats", 401, token="slmn_invalid_forged_token")

            # CONTRACTOR allowed DECLASSIFIED views, SQL, and declassified .zip export:
            g_safe, _ = http_call(client, "GET", f"{base}/api/hub/graph?sanitized=1", token=contractor_tok["token"])
            assert len(g_safe["nodes"]) >= 3
            assert pii_email not in json.dumps(g_safe)

            sql_safe, _ = http_call(
                client, "POST", f"{base}/api/hub/sql",
                {"sql": "SELECT raw_text, sanitized_text FROM sources WHERE id = 1", "sanitized": True},
                token=contractor_tok["token"],
            )
            assert sql_safe["rows"][0][0] is None and "[CONTACT_" in sql_safe["rows"][0][1]

            pkt_bytes, _ = http_call(client, "GET", f"{base}/api/hub/packet", token=contractor_tok["token"])
            with zipfile.ZipFile(io.BytesIO(pkt_bytes)) as zf:
                for member in zf.namelist():
                    assert pii_email.encode("utf-8") not in zf.read(member)

            # CONTRACTOR strictly blocked (HTTP 403) from CLASSIFIED endpoints, rehydration, training export, mutations, and lineage:
            expect_http_error(client, "GET", f"{base}/api/hub/source/{r1['id']}?sanitized=0", 403, token=contractor_tok["token"])
            expect_http_error(client, "GET", f"{base}/api/hub/entities?sanitized=0", 403, token=contractor_tok["token"])
            expect_http_error(client, "POST", f"{base}/api/hub/sql", 403,
                              payload={"sql": "SELECT raw_text FROM sources", "sanitized": False}, token=contractor_tok["token"])
            expect_http_error(client, "POST", f"{base}/api/hub/cloud-bridge", 403,
                              payload={"rehydrate": "Ответ для [CONTACT_0001]"}, token=contractor_tok["token"])
            expect_http_error(client, "GET", f"{base}/api/hub/dataset/training", 403, token=contractor_tok["token"])
            expect_http_error(client, "POST", f"{base}/api/hub/ingest", 403,
                              payload=b"unauthorized", token=contractor_tok["token"])
            expect_http_error(client, "GET", f"{base}/api/hub/lineage", 403, token=contractor_tok["token"])

            # ANALYST can access CLASSIFIED data & verify QA, but CANNOT mint RBAC tokens or lock vault:
            raw_src, _ = http_call(client, "GET", f"{base}/api/hub/source/{r1['id']}?sanitized=0", token=analyst_tok["token"])
            assert pii_email in raw_src["text"]
            sql_raw, _ = http_call(
                client, "POST", f"{base}/api/hub/sql",
                {"sql": f"SELECT raw_text FROM sources WHERE id = {r1['id']}", "sanitized": False},
                token=analyst_tok["token"],
            )
            assert pii_email in sql_raw["rows"][0][0]
            expect_http_error(client, "POST", f"{base}/api/hub/security/tokens", 403,
                              payload={"label": "Escalate", "role": "ADMIN"}, token=analyst_tok["token"])

            # AUDITOR can read Lineage & Audit Log (verifying RBAC_DENIED violations were recorded!), but cannot read CLASSIFIED:
            lin, _ = http_call(client, "GET", f"{base}/api/hub/lineage", token=auditor_tok["token"])
            denied_ops = [a for a in lin["auditLog"] if a["operation"] == "RBAC_DENIED"]
            assert len(denied_ops) >= 5, f"Expected RBAC_DENIED audit records, got {lin['auditLog']}"
            expect_http_error(client, "GET", f"{base}/api/hub/source/{r1['id']}?sanitized=0", 403, token=auditor_tok["token"])

            # 4. Test PBKDF2-HMAC-SHA256 Passphrase Key Rewrap + RAM Lock (HTTP 423) while DECLASSIFIED stays live!
            http_call(client, "POST", f"{base}/api/hub/security/mode",
                      {"mode": "passphrase", "passphrase": "CorrectHorseBattery2026!"}, token=admin_tok["token"])
            http_call(client, "POST", f"{base}/api/hub/security/lock", {}, token=admin_tok["token"])

            # While VAULT LOCKED, DECLASSIFIED graph & metrics still work, but CLASSIFIED returns HTTP 423 Locked!
            st_locked, _ = http_call(client, "GET", f"{base}/api/hub/stats", token=contractor_tok["token"])
            assert st_locked["sources"] >= 2
            expect_http_error(client, "GET", f"{base}/api/hub/source/{r1['id']}?sanitized=0", 423, token=admin_tok["token"])
            expect_http_error(client, "POST", f"{base}/api/hub/security/unlock", 401,
                              payload={"passphrase": "WrongPassphrase999"}, token=admin_tok["token"])

            http_call(client, "POST", f"{base}/api/hub/security/unlock",
                      {"passphrase": "CorrectHorseBattery2026!"}, token=admin_tok["token"])
            unlocked_src, _ = http_call(client, "GET", f"{base}/api/hub/source/{r1['id']}?sanitized=0", token=admin_tok["token"])
            assert pii_email in unlocked_src["text"]

            # 5. Revoke CONTRACTOR token -> HTTP 401 Unauthorized.
            http_call(client, "POST", f"{base}/api/hub/security/revoke",
                      {"id": contractor_tok["id"]}, token=admin_tok["token"])
            expect_http_error(client, "GET", f"{base}/api/hub/stats", 401, token=contractor_tok["token"])
        finally:
            httpd.shutdown()
            httpd.server_close()
            server.HOST, server.PORT = old_host, old_port
            hub._DEFAULT_HUB = old_hub
            vault.close()

    print("OK: Zero-Trust RBAC (ADMIN/ANALYST/AUDITOR/CONTRACTOR), DPAPI+PBKDF2 key wrap, RAM lock (423), and Zero-Plaintext-PII AES-256-GCM SQLite/blobs passed!")


if __name__ == "__main__":
    check()
