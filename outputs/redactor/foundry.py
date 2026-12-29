"""Palantir Foundry layer: Domain Ontology, MDM, Build/Lineage, Actions, Virtual Tables, Read-Only SQL, and Audit."""

import csv
from datetime import date, timedelta
from difflib import SequenceMatcher
import hashlib
import io
import ipaddress
import json
from pathlib import Path
import re
import socket
import sqlite3
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import uuid

import norway_graph


NAMESPACE_SALMON = uuid.UUID("7d444840-9dc0-11d1-b245-5ffdce74fad2")
SAFE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,48}$")

# Multilingual extraction patterns (RU / EN / NO) for Contracts, Invoices, Payments, Counterparties.
RE_INN = re.compile(r"(?i)\b(?:ИНН|INN)\s*[:№=#-]?\s*(\d{10}|\d{12})\b")
RE_ORGNR = re.compile(r"(?i)\b(?:org\.?\s*nr\.?|organisasjonsnummer)\s*[:=#-]?\s*(\d{3}\s?\d{3}\s?\d{3})\b")
RE_VAT = re.compile(r"(?i)\b(?:VAT|TIN|Tax\s*ID)\s*[:=#-]?\s*([A-Z]{2}\d{8,12})\b")

RE_CONTRACT = re.compile(
    r"(?i)\b(?:договор(?:а|у|ом|е)?|контракт(?:а|у)?|contract|agreement|avtale)\s*(?:№|#|no\.?|nr\.?|:)\s*([A-Za-zА-Яа-я0-9/_-]{2,32})"
)
RE_INVOICE = re.compile(
    r"(?i)\b(?:сч[её]т(?:а|у)?(?:\s+на\s+оплату)?|invoice|faktura)\s*(?:№|#|no\.?|nr\.?|:)\s*([A-Za-zА-Яа-я0-9/_-]{2,32})"
)
RE_PAYMENT = re.compile(
    r"(?i)\b(?:плат[её]ж(?:ное\s+поручение)?|оплата\s+№|payment|betaling)\s*(?:№|#|no\.?|nr\.?|:)\s*([A-Za-zА-Яа-я0-9/_-]{2,32})"
)
RE_LEGAL_ORG = re.compile(
    r'(?:\b(?:ООО|АО|ПАО|ЗАО|ИП)\s+[«"\']?([A-Za-zА-Яа-яЁё0-9 _-]{2,48})[»"\']?'
    r'|\b([A-ZА-ЯЁ][A-Za-zА-Яа-яЁё0-9 &-]{2,42})\s+(?:LLC|Inc\.?|Ltd\.?|Corp\.?|GmbH|AS|ASA)\b)'
)
RE_AMOUNT = re.compile(
    r"(?i)(?:сумм[аы]|стоимость|итого|к\s*оплате|amount|total|beløp|sum)\s*[:=—-]?\s*"
    r"([\$€₽]?\s*\d[\d\s.,]{0,16}\d|\d+)\s*(руб\.?|RUB|₽|USD|\$|EUR|€|NOK|kr)?"
)
RE_DUE_DATE = re.compile(
    r"(?i)(?:срок\s+оплаты|оплатить\s+до|due\s*date|payment\s*due|forfallsdato)\s*[:=—-]?\s*"
    r"(20\d{2}-\d{2}-\d{2}|\d{2}\.\d{2}\.20\d{2})"
)
RE_ANY_DATE = re.compile(r"\b(20\d{2}-\d{2}-\d{2}|\d{2}\.\d{2}\.20\d{2})\b")
RE_CRITICAL = re.compile(
    r"(?i)\b(аварийн\w+|требует\s+замены|критическ\w+|разрушени\w+|неисправност\w+|emergency|critical\s+failure|bearing\s+failure)\b"
)

SENSITIVE_SQL_COLUMNS = {
    ("sources", "raw_text"),
    ("sources", "uri"),
    ("chunks", "raw_text"),
    ("chunks_fts", "raw_text"),
    ("canonical_entities", "display_value"),
    ("canonical_entities", "canonical_key"),
    ("entity_mentions", "surface"),
    ("timeline_events", "raw_summary"),
    ("domain_objects", "raw_props_json"),
    ("ontology_actions", "raw_title"),
    ("source_blobs", "payload"),
    ("rbac_tokens", "token_hash"),
    ("nda_workspaces", "workspace_secret"),
    ("nda_custom_terms", "encrypted_term"),
    ("nda_custom_terms", "term_hmac"),
    ("gateway_alias_map", "encrypted_value"),
    ("gateway_alias_map", "value_hmac"),
    ("gateway_providers", "encrypted_api_key"),
}


def deterministic_uuid(object_type, business_key):
    return str(uuid.uuid5(NAMESPACE_SALMON, f"{object_type}:{business_key.casefold()}"))


def norm_date(raw):
    if not raw:
        return None
    raw = raw.strip()
    if re.fullmatch(r"\d{2}\.\d{2}\.20\d{2}", raw):
        d, m, y = raw.split(".")
        return f"{y}-{m}-{d}"
    if re.fullmatch(r"20\d{2}-\d{2}-\d{2}", raw):
        return raw
    return None


def parse_money(raw_num, raw_cur=""):
    if not raw_num:
        return None, ""
    cur = (raw_cur or "").strip()
    if "$" in raw_num:
        cur = cur or "USD"
    elif "€" in raw_num:
        cur = cur or "EUR"
    elif "₽" in raw_num:
        cur = cur or "RUB"
    cleaned = re.sub(r"[^\d.,]", "", raw_num)
    if not cleaned:
        return None, cur
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        cleaned = "".join(parts) if len(parts[-1]) == 3 and len(parts) > 1 else cleaned.replace(",", ".")
    try:
        val = round(float(cleaned), 2)
    except ValueError:
        return None, cur
    cur_norm = {"руб": "RUB", "руб.": "RUB", "₽": "RUB", "$": "USD", "€": "EUR", "kr": "NOK"}.get(cur.lower(), cur.upper() or "RUB")
    return val, cur_norm


def clean_org_key(name):
    low = re.sub(r'(?i)\b(ооо|ао|пао|зао|ип|llc|inc|ltd|corp|gmbh|as|asa)\b', " ", name)
    return re.sub(r"[^a-zа-яё0-9]+", "", low.casefold())


def init_foundry_schema(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS domain_objects (
            uuid TEXT PRIMARY KEY,
            object_type TEXT NOT NULL,
            business_key TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL,
            amount REAL,
            currency TEXT NOT NULL DEFAULT '',
            ref_date TEXT,
            due_date TEXT,
            raw_props_json TEXT NOT NULL,
            sanitized_props_json TEXT NOT NULL,
            quality_status TEXT NOT NULL DEFAULT 'AUTO',
            quality_note TEXT NOT NULL DEFAULT '',
            build_id INTEGER,
            updated_at REAL NOT NULL,
            UNIQUE(object_type, business_key)
        );

        CREATE TABLE IF NOT EXISTS domain_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_uuid TEXT NOT NULL REFERENCES domain_objects(uuid) ON DELETE CASCADE,
            to_uuid TEXT NOT NULL REFERENCES domain_objects(uuid) ON DELETE CASCADE,
            relation TEXT NOT NULL,
            source_id INTEGER REFERENCES sources(id) ON DELETE CASCADE,
            UNIQUE(from_uuid, to_uuid, relation)
        );

        CREATE TABLE IF NOT EXISTS domain_object_sources (
            object_uuid TEXT NOT NULL REFERENCES domain_objects(uuid) ON DELETE CASCADE,
            source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            PRIMARY KEY(object_uuid, source_id)
        );

        CREATE TABLE IF NOT EXISTS ontology_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action_key TEXT NOT NULL UNIQUE,
            action_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'OPEN',
            target_uuid TEXT,
            raw_title TEXT NOT NULL,
            sanitized_title TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at REAL NOT NULL,
            executed_at REAL,
            executed_by TEXT
        );

        CREATE TABLE IF NOT EXISTS builds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            build_kind TEXT NOT NULL,
            trigger_ref TEXT NOT NULL,
            status TEXT NOT NULL,
            health_json TEXT NOT NULL,
            metrics_json TEXT NOT NULL,
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS lineage_edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            build_id INTEGER NOT NULL REFERENCES builds(id) ON DELETE CASCADE,
            upstream_ref TEXT NOT NULL,
            downstream_ref TEXT NOT NULL,
            transform TEXT NOT NULL,
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS virtual_tables (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            format TEXT NOT NULL,
            path TEXT NOT NULL,
            subtable TEXT NOT NULL DEFAULT '',
            columns_json TEXT NOT NULL,
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS webhooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT NOT NULL,
            url TEXT NOT NULL UNIQUE,
            event_filter TEXT NOT NULL DEFAULT '*',
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            actor TEXT NOT NULL,
            operation TEXT NOT NULL,
            clearance TEXT NOT NULL,
            target TEXT NOT NULL,
            details_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS pipelines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            sql_query TEXT NOT NULL,
            target_object_type TEXT NOT NULL,
            key_col TEXT NOT NULL,
            title_col TEXT NOT NULL DEFAULT '',
            amount_col TEXT NOT NULL DEFAULT '',
            currency_col TEXT NOT NULL DEFAULT '',
            due_date_col TEXT NOT NULL DEFAULT '',
            status_col TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL,
            last_run_at REAL,
            last_rows INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS custom_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            action_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            sql_query TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_domain_type ON domain_objects(object_type);
        CREATE INDEX IF NOT EXISTS idx_actions_status ON ontology_actions(status);
        CREATE INDEX IF NOT EXISTS idx_lineage_down ON lineage_edges(downstream_ref);
        CREATE INDEX IF NOT EXISTS idx_lineage_up ON lineage_edges(upstream_ref);
        CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts DESC);
        """
    )
    src_cols = {row["name"] for row in conn.execute("PRAGMA table_info(sources)")}
    if "quality_status" not in src_cols:
        conn.execute("ALTER TABLE sources ADD COLUMN quality_status TEXT NOT NULL DEFAULT 'AUTO'")
    if "quality_note" not in src_cols:
        conn.execute("ALTER TABLE sources ADD COLUMN quality_note TEXT NOT NULL DEFAULT ''")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS domain_object_provenance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id TEXT NOT NULL DEFAULT 'default',
            object_uuid TEXT NOT NULL REFERENCES domain_objects(uuid) ON DELETE CASCADE,
            source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            section TEXT NOT NULL DEFAULT 'document',
            field_name TEXT NOT NULL,
            field_value TEXT NOT NULL,
            is_current INTEGER NOT NULL DEFAULT 1,
            origin TEXT NOT NULL DEFAULT 'EXTRACTED',
            actor TEXT NOT NULL DEFAULT 'system',
            observed_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_prov_obj ON domain_object_provenance(object_uuid, field_name, is_current);
        CREATE INDEX IF NOT EXISTS idx_prov_src ON domain_object_provenance(source_id);
        """
    )
    conn.commit()


def _parse_kv_row(line):
    """Parse 'col1: val1 | col2: val2' structured table lines produced by hub.py CSV/XLSX/JSON parsers."""
    if " | " not in line and ":" not in line:
        return {}
    out = {}
    for part in line.split(" | "):
        if ":" in part:
            k, v = part.split(":", 1)
            k_clean = " ".join(k.split()).strip().casefold()
            v_clean = " ".join(v.split()).strip()
            if k_clean and v_clean:
                out[k_clean] = v_clean
    return out


class FoundryEngine:
    """Palantir Foundry operational layer attached to a KnowledgeHub instance."""

    def __init__(self, hub_instance):
        self.hub = hub_instance
        with self.hub.lock:
            init_foundry_schema(self.hub.conn)
            norway_graph.init_schema(self.hub.conn)
        self.upgrade_norway_records()

    def upgrade_norway_records(self):
        """Backfill only connector sources that predate structured materialization."""
        if self.hub.vault.is_locked:
            return
        db = self.hub.conn
        with self.hub.lock, db:
            pending = db.execute("""
                SELECT s.* FROM sources s LEFT JOIN norway_records n ON n.source_id=s.id
                WHERE n.source_id IS NULL AND (s.name LIKE 'brreg-%.md' OR s.name LIKE 'ted-nor-%.md')
                ORDER BY s.id
            """).fetchall()
            touched = set()
            for src in pending:
                text = self.hub.vault.decrypt_text(src["raw_text"])
                record = norway_graph.parse_record(src["name"], text)
                if not record:
                    continue
                sid = src["id"]
                # The old free-text parser assigned the first organization to the whole tender.
                db.execute("""DELETE FROM domain_links WHERE source_id=?
                              AND relation IN ('PARTY_TO_CONTRACT','HAS_OBLIGATION')
                              AND NOT EXISTS (SELECT 1 FROM domain_objects o
                                  WHERE o.uuid IN (from_uuid, to_uuid) AND o.quality_status!='AUTO')""", (sid,))
                build_id = db.execute(
                    "INSERT INTO builds(build_kind,trigger_ref,status,health_json,metrics_json,created_at) "
                    "VALUES ('NORWAY_UPGRADE',?,'SUCCEEDED','[]','{}',?)",
                    (f"source:{sid}:{src['name']}", time.time()),
                ).lastrowid
                ids = norway_graph.materialize(self, src, text, record, self.hub._source_replacements(sid), build_id)
                touched.update(ids)
                db.execute("UPDATE builds SET metrics_json=? WHERE id=?",
                           (json.dumps({"sourceId": sid, "objectsTouched": len(set(ids))}), build_id))
            if touched:
                norway_graph.retire_legacy_objects(db)
                self._evaluate_rules_locked()

    def log_audit(self, operation, target, *, actor="local-operator", clearance="DECLASSIFIED", details=None, _batch=False):
        with self.hub.lock:
            self.hub.conn.execute(
                "INSERT INTO audit_log (ts, actor, operation, clearance, target, details_json) VALUES (?, ?, ?, ?, ?, ?)",
                (time.time(), actor, operation, clearance, str(target), json.dumps(details or {}, ensure_ascii=False)),
            )
            if not _batch:
                self.hub.conn.commit()

    def _upsert_domain_object(self, object_type, business_key, title, *, status="active", amount=None,
                              currency="", ref_date=None, due_date=None, props=None, replacements=None,
                              source_id=None, build_id=None, workspace_id=None):
        from hub import apply_pseudonyms

        ws_id = workspace_id or getattr(self, "_active_workspace_id", "default") or "default"
        scoped_key = business_key if ws_id == "default" else f"{ws_id}::{business_key}"
        obj_uuid = deterministic_uuid(object_type, scoped_key)
        now = time.time()
        props = dict(props or {})
        existing = self.hub.conn.execute(
            "SELECT title, raw_props_json, amount, currency, ref_date, due_date, status FROM domain_objects WHERE uuid = ?",
            (obj_uuid,),
        ).fetchone()
        if existing:
            merged_props = json.loads(self.hub.vault.decrypt_text(existing["raw_props_json"]) or "{}")
            for k, v in props.items():
                if k == "equityHistory":
                    merged_props[k] = {**merged_props.get(k, {}), **v}
                elif k == "taxIds" and "equityHistory" in props:
                    # The old parser also attached the auditor's number to the registry subject.
                    merged_props[k] = v
                elif v not in (None, "", []):
                    if isinstance(v, list) and isinstance(merged_props.get(k), list):
                        merged_props[k] = sorted(set(merged_props[k]) | set(v))
                    else:
                        merged_props[k] = v
            props = merged_props
            if title.startswith("Контрагент ") and not existing["title"].startswith("Контрагент "):
                title = existing["title"]
            amount = amount if amount is not None else existing["amount"]
            currency = currency or existing["currency"]
            ref_date = ref_date or existing["ref_date"]
            due_date = due_date or existing["due_date"]
            if existing["status"] == "paid" and status in ("unpaid", "active"):
                status = "paid"

        merged_replacements = dict(replacements or {})
        if existing and not self.hub.vault.is_locked:
            prior_sens = self.hub.conn.execute(
                """
                SELECT DISTINCT m.surface, e.display_value, e.pseudonym
                FROM domain_object_sources ds
                JOIN entity_mentions m ON m.source_id = ds.source_id
                JOIN canonical_entities e ON e.id = m.entity_id
                WHERE ds.object_uuid = ? AND e.is_sensitive = 1
                """,
                (obj_uuid,),
            ).fetchall()
            for ps in prior_sens:
                if ps["surface"]:
                    merged_replacements[self.hub.vault.decrypt_text(ps["surface"])] = ps["pseudonym"]
                if ps["display_value"]:
                    merged_replacements[self.hub.vault.decrypt_text(ps["display_value"])] = ps["pseudonym"]

        raw_json = json.dumps(props, ensure_ascii=False)
        san_json = apply_pseudonyms(raw_json, merged_replacements)
        enc_raw_json = self.hub.vault.encrypt_text(raw_json) if not self.hub.vault.is_locked else san_json
        safe_title = apply_pseudonyms(title, merged_replacements)
        self.hub.conn.execute(
            """
            INSERT INTO domain_objects (
                uuid, object_type, business_key, title, status, amount, currency,
                ref_date, due_date, raw_props_json, sanitized_props_json, build_id, updated_at, workspace_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(object_type, business_key) DO UPDATE SET
                title = excluded.title,
                status = excluded.status,
                amount = COALESCE(excluded.amount, domain_objects.amount),
                currency = CASE WHEN excluded.currency != '' THEN excluded.currency ELSE domain_objects.currency END,
                ref_date = COALESCE(excluded.ref_date, domain_objects.ref_date),
                due_date = COALESCE(excluded.due_date, domain_objects.due_date),
                raw_props_json = excluded.raw_props_json,
                sanitized_props_json = excluded.sanitized_props_json,
                quality_status = CASE WHEN domain_objects.quality_status='SUPERSEDED'
                                      THEN 'AUTO' ELSE domain_objects.quality_status END,
                build_id = excluded.build_id,
                updated_at = excluded.updated_at,
                workspace_id = excluded.workspace_id
            """,
            (obj_uuid, object_type, scoped_key, safe_title, status, amount, currency,
             ref_date, due_date, enc_raw_json, san_json, build_id, now, ws_id),
        )
        self._record_object_source(obj_uuid, source_id, build_id)
        if source_id is not None and object_type in ("Contract", "Invoice", "Payment"):
            for f_name, f_val in (("amount", amount), ("currency", currency), ("due_date", due_date)):
                if f_val not in (None, ""):
                    self.hub.conn.execute(
                        """
                        INSERT INTO domain_object_provenance (
                            workspace_id, object_uuid, source_id, section, field_name, field_value, is_current, origin, actor, observed_at
                        ) VALUES (?, ?, ?, 'document', ?, ?, 1, 'EXTRACTED', 'system', ?)
                        """,
                        (ws_id, obj_uuid, int(source_id), f_name, str(f_val), now),
                    )
        return obj_uuid

    def _record_object_source(self, obj_uuid, source_id, build_id):
        if source_id is not None:
            self.hub.conn.execute(
                "INSERT OR IGNORE INTO domain_object_sources (object_uuid, source_id) VALUES (?, ?)",
                (obj_uuid, int(source_id)),
            )
            if build_id is not None:
                self.hub.conn.execute(
                    "INSERT INTO lineage_edges (build_id, upstream_ref, downstream_ref, transform, created_at) "
                    "VALUES (?, ?, ?, 'ontology_materialize', ?)",
                    (int(build_id), f"source:{source_id}", f"object:{obj_uuid}", time.time()),
                )

    def _link_objects(self, from_uuid, to_uuid, relation, source_id=None):
        if not from_uuid or not to_uuid or from_uuid == to_uuid:
            return
        self.hub.conn.execute(
            "INSERT OR IGNORE INTO domain_links (from_uuid, to_uuid, relation, source_id) VALUES (?, ?, ?, ?)",
            (from_uuid, to_uuid, relation, source_id),
        )

    def materialize_source(self, source_id, *, trigger="INGEST", _batch=False):
        """Run an incremental Foundry Build for an ingested source: Health Checks -> Domain Objects -> Rules."""
        t0 = time.perf_counter()
        now = time.time()
        from contextlib import nullcontext
        with self.hub.lock, (nullcontext() if _batch else self.hub.conn):
            src = self.hub.conn.execute("SELECT * FROM sources WHERE id = ?", (int(source_id),)).fetchone()
            if not src:
                raise ValueError("Источник не найден для сборки Foundry.")
            replacements = self.hub._source_replacements(src["id"])
            raw_text = self.hub.vault.decrypt_text(src["raw_text"] or "")

            # 1. Pipeline Health Checks (Release Management).
            checks = [
                {"check": "non_empty_content", "passed": bool(raw_text.strip() or src["kind"] in ("zip", "video", "photo"))},
                {"check": "ocr_integrity", "passed": not bool(src["ocr_failed"])},
                {"check": "model_scan_clean", "passed": src["model_status"] != "partial"},
            ]
            all_healthy = all(c["passed"] for c in checks)
            build_status = "SUCCEEDED" if all_healthy else "QUARANTINED"
            if not checks[0]["passed"] or src["ocr_failed"]:
                self.hub.conn.execute(
                    "UPDATE sources SET quality_status = 'NEEDS_REVIEW', quality_note = ? WHERE id = ? AND quality_status = 'AUTO'",
                    ("Требуется проверка качества распознавания/извлечения", src["id"]),
                )

            cur = self.hub.conn.execute(
                "INSERT INTO builds (build_kind, trigger_ref, status, health_json, metrics_json, created_at) "
                "VALUES (?, ?, ?, ?, '{}', ?)",
                (trigger, f"source:{src['id']}:{src['name']}", build_status, json.dumps(checks, ensure_ascii=False), now),
            )
            build_id = cur.lastrowid

            record = norway_graph.parse_record(src["name"], raw_text)
            prev_ws = getattr(self, "_active_workspace_id", "default")
            src_ws = src["workspace_id"] if "workspace_id" in src.keys() and src["workspace_id"] else "default"
            self._active_workspace_id = src_ws
            try:
                if record:
                    created_uuids = norway_graph.materialize(self, src, raw_text, record, replacements, build_id)
                else:
                    created_uuids = self._materialize_generic(src, raw_text, replacements, build_id)
            finally:
                self._active_workspace_id = prev_ws

            actions_triggered = self._evaluate_rules_locked(build_id=build_id, workspace_id=src_ws)
            metrics = {
                "sourceId": src["id"],
                "objectsTouched": len(set(created_uuids)),
                "actionsOpen": actions_triggered,
                "durationMs": round((time.perf_counter() - t0) * 1000, 2),
            }
            self.hub.conn.execute(
                "UPDATE builds SET metrics_json = ? WHERE id = ?",
                (json.dumps(metrics, ensure_ascii=False), build_id),
            )
        self.log_audit("FOUNDRY_BUILD", f"build:{build_id}", details=metrics, _batch=_batch)
        return {"buildId": build_id, "status": build_status, **metrics}

    def _materialize_generic(self, src, raw_text, replacements, build_id):
        created_uuids = []
        # 1. Exact structured EHF 3.0 / Peppol UBL / Factur-X CII materialization (xml:einvoice provenance)
        try:
            src_meta = json.loads(src["metadata_json"] or "{}") if "metadata_json" in src.keys() else {}
        except Exception:
            src_meta = {}
        for inv in (src_meta.get("einvoices") or []):
            if not isinstance(inv, dict) or not inv.get("invoiceId"):
                continue
            sup = inv.get("supplier") or {}
            sup_org = re.sub(r"\s+", "", str(sup.get("orgNumber") or ""))
            sup_name = str(sup.get("name") or "").strip()
            cp_uuid = None
            if sup_org or sup_name:
                bkey = f"tax:{sup_org}" if sup_org else f"name:{clean_org_key(sup_name)}"
                cp_props = {
                    "name": sup_name or sup_org,
                    "orgNumber": sup_org,
                    "provenance": "xml:einvoice",
                    "standard": inv.get("standard", ""),
                }
                cp_uuid = self._upsert_domain_object(
                    "Counterparty",
                    bkey,
                    sup_name or sup_org,
                    props=cp_props,
                    replacements=replacements,
                    source_id=src["id"],
                    build_id=build_id,
                )
                created_uuids.append(cp_uuid)
            gross_str = str(inv["grossAmount"]) if inv.get("grossAmount") is not None else None
            inv_props = {
                "invoiceId": str(inv["invoiceId"]),
                "issueDate": str(inv.get("issueDate") or ""),
                "dueDate": str(inv.get("dueDate") or ""),
                "currency": str(inv.get("currency") or "NOK"),
                "netAmount": str(inv["netAmount"]) if inv.get("netAmount") is not None else None,
                "taxAmount": str(inv["taxAmount"]) if inv.get("taxAmount") is not None else None,
                "grossAmount": gross_str,
                "kid": str(inv.get("kid") or ""),
                "bankAccount": str(inv.get("bankAccount") or ""),
                "standard": str(inv.get("standard") or ""),
                "provenance": "xml:einvoice",
            }
            amt_num = None
            if gross_str is not None:
                try:
                    amt_num = float(gross_str)
                except ValueError:
                    amt_num = None
            inv_uuid = self._upsert_domain_object(
                "Invoice",
                f"einvoice:{inv['invoiceId']}",
                f"Invoice {inv['invoiceId']}",
                amount=amt_num,
                currency=str(inv.get("currency") or "NOK"),
                ref_date=str(inv.get("issueDate") or "") or None,
                due_date=str(inv.get("dueDate") or "") or None,
                props=inv_props,
                replacements=replacements,
                source_id=src["id"],
                build_id=build_id,
            )
            created_uuids.append(inv_uuid)
            if cp_uuid:
                self._link_objects(cp_uuid, inv_uuid, "ISSUED_INVOICE", src["id"])

        # 2. Extract MDM Counterparty (Контрагент) by Tax ID (ИНН / Org.nr / VAT) or Legal Entity Name.
        inns = RE_INN.findall(raw_text)
        orgnrs = [re.sub(r"\s+", "", x) for x in RE_ORGNR.findall(raw_text)]
        vats = RE_VAT.findall(raw_text)
        tax_ids = inns + orgnrs + vats

        legal_names = []
        for m in RE_LEGAL_ORG.finditer(raw_text):
            nm = (m.group(1) or m.group(2) or "").strip()
            if nm and len(nm) >= 2:
                legal_names.append(m.group(0).strip())

        # Also check structured facts for counterparty names.
        fact_rows = self.hub.conn.execute(
            "SELECT fact_key, fact_value FROM facts WHERE source_id = ?", (src["id"],)
        ).fetchall()
        for fr in fact_rows:
            fk = fr["fact_key"].casefold()
            if any(w in fk for w in ("контрагент", "поставщик", "заказчик", "клиент", "плательщик", "counterparty", "vendor", "customer", "kunde")):
                cleaned_cp = re.split(r"(?i)[,;(\s]+(?:ИНН|INN|org\.?\s*nr|VAT)\b", fr["fact_value"])[0].strip()
                if cleaned_cp and clean_org_key(cleaned_cp) not in {clean_org_key(x) for x in legal_names}:
                    legal_names.append(cleaned_cp)

        fin_mentions = [
            self.hub.vault.decrypt_text(r["display_value"])
            for r in self.hub.conn.execute(
                "SELECT DISTINCT e.display_value FROM entity_mentions m "
                "JOIN canonical_entities e ON e.id = m.entity_id WHERE m.source_id = ? AND e.kind = 'financial'",
                (src["id"],),
            ).fetchall()
        ]
        contact_mentions = [
            self.hub.vault.decrypt_text(r["display_value"])
            for r in self.hub.conn.execute(
                "SELECT DISTINCT e.display_value FROM entity_mentions m "
                "JOIN canonical_entities e ON e.id = m.entity_id WHERE m.source_id = ? AND e.kind = 'contact'",
                (src["id"],),
            ).fetchall()
        ]

        primary_cp_uuid = None
        for cp_name in (legal_names or ([f"Контрагент {tax_ids[0]}"] if tax_ids else [])):
            if tax_ids and cp_name == (legal_names[0] if legal_names else f"Контрагент {tax_ids[0]}"):
                cp_key = f"tax:{tax_ids[0]}"
            else:
                norm_target = clean_org_key(cp_name)
                matched_key = None
                for row in self.hub.conn.execute(
                "SELECT business_key, title FROM domain_objects WHERE object_type = 'Counterparty' "
                "AND quality_status!='SUPERSEDED'"
                ).fetchall():
                    if norm_target and clean_org_key(row["title"]) == norm_target:
                        matched_key = row["business_key"]
                        break
                cp_key = matched_key or f"name:{norm_target or cp_name.casefold()}"
            cp_uuid = self._upsert_domain_object(
                "Counterparty", cp_key, cp_name, status="active",
                props={"name": cp_name, "taxIds": tax_ids if cp_key.startswith("tax:") else [], "accounts": fin_mentions, "contacts": contact_mentions},
                replacements=replacements, source_id=src["id"], build_id=build_id,
            )
            if primary_cp_uuid is None:
                primary_cp_uuid = cp_uuid
            created_uuids.append(cp_uuid)

        # 3. Parse Structured Rows (XLSX / CSV / JSON tables) for bulk Contracts, Invoices, Payments.
        row_handled = 0
        for line in raw_text.splitlines():
            kv = _parse_kv_row(line)
            if len(kv) < 2:
                continue
            keys_joined = " ".join(kv.keys())
            row_cp_uuid = primary_cp_uuid
            row_cp_name = next((v for k, v in kv.items() if any(w in k for w in ("контрагент", "поставщик", "заказчик", "vendor", "customer", "counterparty", "client"))), None)
            row_inn = next((v for k, v in kv.items() if k in ("инн", "inn", "orgnr", "vat")), None)
            if row_cp_name or row_inn:
                rk = f"tax:{re.sub(r'\\s+', '', row_inn)}" if row_inn else f"name:{clean_org_key(row_cp_name) or row_cp_name.casefold()}"
                row_cp_uuid = self._upsert_domain_object(
                    "Counterparty", rk, row_cp_name or f"Контрагент {row_inn}",
                    props={"name": row_cp_name or "", "taxIds": [row_inn] if row_inn else []},
                    replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                created_uuids.append(row_cp_uuid)

            amt_str = next((v for k, v in kv.items() if any(w in k for w in ("сумм", "amount", "total", "стоимост", "beløp"))), "")
            cur_str = next((v for k, v in kv.items() if k in ("валюта", "currency", "valuta")), "")
            amt_val, amt_cur = parse_money(amt_str, cur_str)
            dt_val = norm_date(next((v for k, v in kv.items() if k in ("дата", "date", "dato")), ""))
            due_val = norm_date(next((v for k, v in kv.items() if any(w in k for w in ("срок", "due", "forfall"))), ""))
            st_raw = next((v for k, v in kv.items() if any(w in k for w in ("статус", "status"))), "").casefold()

            inv_no = next((v for k, v in kv.items() if any(w in k for w in ("счет", "счёт", "invoice", "faktura"))), None)
            pay_no = next((v for k, v in kv.items() if any(w in k for w in ("платеж", "платёж", "оплата", "payment"))), None)
            con_no = next((v for k, v in kv.items() if any(w in k for w in ("договор", "контракт", "contract", "avtale"))), None)

            con_uuid = None
            if con_no and not inv_no and not pay_no:
                con_uuid = self._upsert_domain_object(
                    "Contract", con_no, f"Договор №{con_no}", status="active",
                    amount=amt_val, currency=amt_cur, ref_date=dt_val, due_date=due_val,
                    props=kv, replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                created_uuids.append(con_uuid)
                if row_cp_uuid:
                    self._link_objects(con_uuid, row_cp_uuid, "PARTY_TO_CONTRACT", src["id"])
                ob_uuid = self._upsert_domain_object(
                    "Obligation", f"contract:{con_no}", f"Обязательство по договору №{con_no}",
                    status="active", amount=amt_val, currency=amt_cur, due_date=due_val,
                    props={"contract": con_no}, replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                self._link_objects(con_uuid, ob_uuid, "HAS_OBLIGATION", src["id"])
                row_handled += 1
            elif pay_no:
                p_uuid = self._upsert_domain_object(
                    "Payment", pay_no, f"Платёж №{pay_no}", status="completed",
                    amount=amt_val, currency=amt_cur, ref_date=dt_val,
                    props=kv, replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                created_uuids.append(p_uuid)
                if inv_no:
                    ws_id = getattr(self, "_active_workspace_id", "default") or "default"
                    scoped_inv = inv_no if ws_id == "default" else f"{ws_id}::{inv_no}"
                    target_inv = deterministic_uuid("Invoice", scoped_inv)
                    inv_exists = self.hub.conn.execute("SELECT 1 FROM domain_objects WHERE uuid = ?", (target_inv,)).fetchone()
                    if inv_exists:
                        self._link_objects(p_uuid, target_inv, "SETTLES_INVOICE", src["id"])
                if row_cp_uuid:
                    self._link_objects(p_uuid, row_cp_uuid, "PAID_BY", src["id"])
                row_handled += 1
            elif inv_no:
                inv_status = "paid" if any(w in st_raw for w in ("оплачен", "paid", "betalt")) and "не" not in st_raw and "unpaid" not in st_raw else "unpaid"
                i_uuid = self._upsert_domain_object(
                    "Invoice", inv_no, f"Счёт №{inv_no}", status=inv_status,
                    amount=amt_val, currency=amt_cur, ref_date=dt_val, due_date=due_val,
                    props=kv, replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                created_uuids.append(i_uuid)
                if row_cp_uuid:
                    self._link_objects(i_uuid, row_cp_uuid, "BILLED_TO", src["id"])
                if con_no:
                    c_uuid = self._upsert_domain_object(
                        "Contract", con_no, f"Договор №{con_no}", status="active",
                        props={"contract_no": con_no}, replacements=replacements, source_id=src["id"], build_id=build_id,
                    )
                    self._link_objects(i_uuid, c_uuid, "BILLED_UNDER", src["id"])
                row_handled += 1

        # 4. Unstructured Prose Document Extraction (PDF / DOCX / EML / HTML / TXT).
        if row_handled == 0 and raw_text:
            amt_m = RE_AMOUNT.search(raw_text)
            doc_amt, doc_cur = parse_money(amt_m.group(1), amt_m.group(2)) if amt_m else (None, "")
            due_m = RE_DUE_DATE.search(raw_text)
            doc_due = norm_date(due_m.group(1)) if due_m else None
            any_d = RE_ANY_DATE.search(raw_text)
            doc_date = norm_date(any_d.group(1)) if any_d else None

            contracts_found = list(dict.fromkeys(RE_CONTRACT.findall(raw_text)))
            invoices_found = list(dict.fromkeys(RE_INVOICE.findall(raw_text)))
            payments_found = list(dict.fromkeys(RE_PAYMENT.findall(raw_text)))

            con_uuids = []
            for c_no in contracts_found[:5]:
                c_amt = doc_amt if not invoices_found and not payments_found else None
                c_uuid = self._upsert_domain_object(
                    "Contract", c_no, f"Договор №{c_no}", status="active",
                    amount=c_amt, currency=doc_cur if c_amt else "", ref_date=doc_date,
                    props={"source": src["name"], "contractNo": c_no},
                    replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                con_uuids.append(c_uuid)
                created_uuids.append(c_uuid)
                if primary_cp_uuid:
                    self._link_objects(c_uuid, primary_cp_uuid, "PARTY_TO_CONTRACT", src["id"])
                ob_uuid = self._upsert_domain_object(
                    "Obligation", f"contract:{c_no}", f"Обязательство по договору №{c_no}",
                    status="active", amount=c_amt, currency=doc_cur if c_amt else "", due_date=doc_due,
                    props={"contractNo": c_no}, replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                self._link_objects(c_uuid, ob_uuid, "HAS_OBLIGATION", src["id"])

            inv_uuids = []
            for i_no in invoices_found[:5]:
                i_amt = doc_amt if not payments_found else None
                is_paid = bool(re.search(r"(?i)\b(?:статус\s*[:—-]\s*оплачен|status\s*[:—-]\s*paid)\b", raw_text))
                i_uuid = self._upsert_domain_object(
                    "Invoice", i_no, f"Счёт №{i_no}", status="paid" if is_paid else "unpaid",
                    amount=i_amt, currency=doc_cur if i_amt else "", ref_date=doc_date, due_date=doc_due,
                    props={"source": src["name"], "invoiceNo": i_no, "contracts": contracts_found},
                    replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                inv_uuids.append(i_uuid)
                created_uuids.append(i_uuid)
                if primary_cp_uuid:
                    self._link_objects(i_uuid, primary_cp_uuid, "BILLED_TO", src["id"])
                for c_uuid in con_uuids:
                    self._link_objects(i_uuid, c_uuid, "BILLED_UNDER", src["id"])

            for p_no in payments_found[:5]:
                p_uuid = self._upsert_domain_object(
                    "Payment", p_no, f"Платёж №{p_no}", status="completed",
                    amount=doc_amt, currency=doc_cur, ref_date=doc_date,
                    props={"source": src["name"], "paymentNo": p_no, "invoices": invoices_found},
                    replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                created_uuids.append(p_uuid)
                if primary_cp_uuid:
                    self._link_objects(p_uuid, primary_cp_uuid, "PAID_BY", src["id"])
                for i_uuid in inv_uuids:
                    self._link_objects(p_uuid, i_uuid, "SETTLES_INVOICE", src["id"])

        # 5. Operational Asset Incident Detection.
        if RE_CRITICAL.search(raw_text):
            assets = [
                r["display_value"]
                for r in self.hub.conn.execute(
                    "SELECT DISTINCT e.display_value FROM entity_mentions m "
                    "JOIN canonical_entities e ON e.id = m.entity_id WHERE m.source_id = ? AND e.kind = 'asset'",
                    (src["id"],),
                ).fetchall()
            ]
            for asset_code in assets[:5]:
                inc_uuid = self._upsert_domain_object(
                    "Incident", f"{asset_code}:{src['id']}", f"Технический инцидент {asset_code}",
                    status="critical", ref_date=norm_date((RE_ANY_DATE.search(raw_text) or [None, ""])[1]),
                    props={"asset": asset_code, "source": src["name"]},
                    replacements=replacements, source_id=src["id"], build_id=build_id,
                )
                created_uuids.append(inc_uuid)

        return created_uuids

    def _upsert_action_on_conn(self, conn, action_key, action_type, severity, target_uuid,
                               raw_title, san_title, payload, build_id=None, workspace_id=None):
        now = time.time()
        ws_id = workspace_id
        if not ws_id and target_uuid:
            trow = conn.execute("SELECT workspace_id FROM domain_objects WHERE uuid = ?", (target_uuid,)).fetchone()
            ws_id = trow["workspace_id"] if trow and trow["workspace_id"] else "default"
        ws_id = ws_id or getattr(self, "_active_workspace_id", "default") or "default"
        scoped_action_key = action_key if ws_id == "default" else f"{ws_id}::{action_key}"
        payload_s = json.dumps(payload, ensure_ascii=False)
        existing = conn.execute(
            "SELECT id, severity, sanitized_title, payload_json, workspace_id FROM ontology_actions WHERE action_key = ?",
            (scoped_action_key,),
        ).fetchone()
        if (
            existing
            and existing["severity"] == severity
            and existing["sanitized_title"] == san_title
            and existing["payload_json"] == payload_s
            and existing["workspace_id"] == ws_id
        ):
            return
        enc_raw_title = self.hub.vault.encrypt_text(raw_title) if not self.hub.vault.is_locked else san_title
        conn.execute(
            """
            INSERT INTO ontology_actions (
                action_key, action_type, severity, status, target_uuid, raw_title, sanitized_title, payload_json, created_at, workspace_id
            ) VALUES (?, ?, ?, 'OPEN', ?, ?, ?, ?, ?, ?)
            ON CONFLICT(action_key) DO UPDATE SET
                severity = excluded.severity,
                raw_title = excluded.raw_title,
                sanitized_title = excluded.sanitized_title,
                payload_json = excluded.payload_json,
                workspace_id = excluded.workspace_id
            """,
            (scoped_action_key, action_type, severity, target_uuid, enc_raw_title, san_title,
             payload_s, now, ws_id),
        )
        act_row = conn.execute(
            "SELECT id, status FROM ontology_actions WHERE action_key = ?", (scoped_action_key,)
        ).fetchone()
        if build_id and target_uuid and act_row:
            conn.execute(
                "INSERT INTO lineage_edges (build_id, upstream_ref, downstream_ref, transform, created_at) "
                "VALUES (?, ?, ?, 'rule_contradiction', ?)",
                (int(build_id), f"object:{target_uuid}", f"action:{act_row['id']}", now),
            )

    def _evaluate_rules_locked(self, build_id=None, conn=None, reference_date=None, workspace_id=None):
        """Reconcile Invoices vs Payments, Contract ceilings, Critical Asset Incidents, MDM duplicates, and Custom Rules."""
        from hub import apply_pseudonyms

        db = conn or self.hub.conn
        today_iso = reference_date or date.today().isoformat()
        ws_and = " AND workspace_id = ?" if workspace_id is not None else ""
        ws_p = (workspace_id,) if workspace_id is not None else ()
        all_sensitive = {}
        if not self.hub.vault.is_locked:
            if workspace_id is not None:
                sens_rows = db.execute(
                    "SELECT DISTINCT m.surface, e.pseudonym FROM entity_mentions m "
                    "JOIN sources s ON s.id = m.source_id "
                    "JOIN canonical_entities e ON e.id = m.entity_id "
                    "WHERE e.is_sensitive = 1 AND s.workspace_id = ?",
                    ws_p,
                ).fetchall()
            else:
                sens_rows = db.execute(
                    "SELECT DISTINCT m.surface, e.pseudonym FROM entity_mentions m "
                    "JOIN canonical_entities e ON e.id = m.entity_id WHERE e.is_sensitive = 1"
                ).fetchall()
            all_sensitive = {
                self.hub.vault.decrypt_text(r["surface"]): r["pseudonym"]
                for r in sens_rows if r["surface"]
            }

        # Rule 1: Reconcile Invoices against linked Payments.
        invoices = db.execute(
            f"SELECT * FROM domain_objects WHERE object_type = 'Invoice' AND quality_status != 'SUPERSEDED'{ws_and}",
            ws_p,
        ).fetchall()
        for inv in invoices:
            paid_sum = db.execute(
                """
                SELECT COALESCE(SUM(p.amount), 0) AS total, COUNT(p.uuid) AS cnt
                FROM domain_links l
                JOIN domain_objects p ON p.uuid = l.from_uuid
                WHERE l.to_uuid = ? AND l.relation = 'SETTLES_INVOICE' AND p.object_type = 'Payment'
                """,
                (inv["uuid"],),
            ).fetchone()
            inv_amt = inv["amount"] or 0.0
            paid_amt = paid_sum["total"] or 0.0
            has_payment = paid_sum["cnt"] > 0

            if has_payment and (inv_amt <= 0 or paid_amt >= inv_amt - 0.01):
                db.execute("UPDATE domain_objects SET status = 'paid' WHERE uuid = ?", (inv["uuid"],))
                db.execute(
                    "UPDATE ontology_actions SET status = 'EXECUTED', executed_by = 'auto-reconcile', executed_at = ? "
                    "WHERE target_uuid = ? AND status = 'OPEN'",
                    (time.time(), inv["uuid"]),
                )
            elif has_payment and 0 < paid_amt < inv_amt - 0.01:
                db.execute("UPDATE domain_objects SET status = 'partial' WHERE uuid = ?", (inv["uuid"],))
                msg = (
                    f"Расхождение оплаты по {inv['title']}: выставлено {inv_amt:g} {inv['currency']}, "
                    f"получено {paid_amt:g} {inv['currency']} (долг {inv_amt - paid_amt:g} {inv['currency']})"
                )
                self._upsert_action_on_conn(
                    db, f"mismatch:{inv['uuid']}", "AUDIT_AMOUNT_MISMATCH", "HIGH", inv["uuid"],
                    msg, apply_pseudonyms(msg, all_sensitive),
                    {"invoice": inv["business_key"], "billed": inv_amt, "paid": paid_amt}, build_id=build_id,
                )
            elif inv["status"] != "paid":
                overdue = bool(inv["due_date"] and inv["due_date"] < today_iso)
                new_status = "overdue" if overdue else "unpaid"
                db.execute("UPDATE domain_objects SET status = ? WHERE uuid = ?", (new_status, inv["uuid"]))
                amt_part = f" на сумму {inv_amt:g} {inv['currency']}" if inv_amt > 0 else ""
                due_part = f" (срок {inv['due_date']})" if inv["due_date"] else ""
                prefix = "Просрочен платёж:" if overdue else "Ожидает оплаты:"
                msg = f"{prefix} {inv['title']}{amt_part}{due_part} — отправить напоминание контрагенту"
                self._upsert_action_on_conn(
                    db, f"unpaid:{inv['uuid']}", "SEND_PAYMENT_REMINDER",
                    "HIGH" if overdue else "MEDIUM", inv["uuid"],
                    msg, apply_pseudonyms(msg, all_sensitive),
                    {"invoice": inv["business_key"], "amount": inv_amt, "dueDate": inv["due_date"], "overdue": overdue},
                    build_id=build_id,
                )

        # Rule 2: Contract ceiling overbilling check.
        contracts = db.execute(
            f"SELECT * FROM domain_objects WHERE object_type = 'Contract' AND amount IS NOT NULL AND amount > 0{ws_and}",
            ws_p,
        ).fetchall()
        for con in contracts:
            billed = db.execute(
                """
                SELECT COALESCE(SUM(i.amount), 0) AS total
                FROM domain_links l
                JOIN domain_objects i ON i.uuid = l.from_uuid
                WHERE l.to_uuid = ? AND l.relation = 'BILLED_UNDER' AND i.object_type = 'Invoice'
                      AND i.quality_status != 'SUPERSEDED'
                """,
                (con["uuid"],),
            ).fetchone()["total"]
            if billed > con["amount"] * 1.001:
                msg = (
                    f"Превышение лимита {con['title']}: сумма счетов {billed:g} {con['currency']} "
                    f"> сумма договора {con['amount']:g} {con['currency']}"
                )
                self._upsert_action_on_conn(
                    db, f"overbill:{con['uuid']}", "AUDIT_AMOUNT_MISMATCH", "HIGH", con["uuid"],
                    msg, apply_pseudonyms(msg, all_sensitive),
                    {"contract": con["business_key"], "limit": con["amount"], "billed": billed},
                    build_id=build_id,
                )
            else:
                db.execute(
                    "UPDATE ontology_actions SET status = 'DISMISSED' WHERE action_key = ? AND status = 'OPEN'",
                    (f"overbill:{con['uuid']}",),
                )

        # Rule 3: Critical Asset Incident SLA escalation.
        incidents = db.execute(
            f"SELECT * FROM domain_objects WHERE object_type = 'Incident' AND status = 'critical'{ws_and}",
            ws_p,
        ).fetchall()
        for inc in incidents:
            msg = f"Критическое событие: {inc['title']} — назначить аварийный выезд по SLA"
            self._upsert_action_on_conn(
                db, f"incident:{inc['uuid']}", "ESCALATE_SLA_INCIDENT", "HIGH", inc["uuid"],
                msg, apply_pseudonyms(msg, all_sensitive),
                {"incident": inc["business_key"]}, build_id=build_id,
            )

        # Rule 4: MDM Counterparty Fuzzy Deduplication Candidates.
        cps = db.execute(
            f"SELECT uuid, business_key, title, build_id FROM domain_objects WHERE object_type = 'Counterparty' "
            f"AND quality_status!='SUPERSEDED'{ws_and} ORDER BY updated_at ASC",
            ws_p,
        ).fetchall()
        registry_ids = {r[0] for r in db.execute(
            "SELECT object_uuid FROM norway_records UNION SELECT to_uuid FROM norway_link_history")}
        keys = [clean_org_key(cp["title"]) for cp in cps]
        for i, cp in enumerate(cps):
            if cp["uuid"] in registry_ids or (build_id and cp["build_id"] != build_id):
                continue
            k1 = keys[i]
            if len(k1) < 3:
                continue
            for j, other in enumerate(cps):
                if j <= i and (not build_id or other["build_id"] == build_id):
                    continue
                # The generic merge deletes the secondary UUID, which would orphan registry history.
                if cp["uuid"] in registry_ids or other["uuid"] in registry_ids:
                    continue
                if cp["business_key"].startswith("tax:") and other["business_key"].startswith("tax:"):
                    continue
                k2 = keys[j]
                if len(k2) < 3:
                    continue
                ratio = SequenceMatcher(None, k1, k2).ratio()
                if ratio >= 0.80:
                    pair_key = ":".join(sorted((cps[i]["uuid"], cps[j]["uuid"])))
                    msg = f"Кандидат MDM на слияние контрагентов ({ratio:.0%}): «{cps[i]['title']}» ↔ «{cps[j]['title']}»"
                    self._upsert_action_on_conn(
                        db, f"mdm:{pair_key}", "RESOLVE_MDM_DUPLICATE", "MEDIUM", cps[i]["uuid"],
                        msg, apply_pseudonyms(msg, all_sensitive),
                        {"primaryUuid": cps[i]["uuid"], "secondaryUuid": cps[j]["uuid"], "similarity": round(ratio, 3)},
                        build_id=build_id,
                    )

        # Rule 5: Declarative Custom SQL Ontology Rules.
        custom = db.execute("SELECT * FROM custom_rules WHERE enabled = 1").fetchall()
        for rule in custom:
            try:
                if rule["sql_query"] == norway_graph.RULE_SQL:
                    hits = db.execute(norway_graph.RULE_SQL).fetchall()
                    db.execute(
                        "UPDATE ontology_actions SET status='DISMISSED' WHERE status='OPEN' "
                        "AND action_key LIKE ? AND target_uuid NOT IN (SELECT uuid FROM ("
                        + norway_graph.RULE_SQL + "))", (f"custom:{rule['id']}:%",))
                else:
                    hits = db.execute(f"SELECT * FROM ({rule['sql_query']}) LIMIT 100").fetchall()
            except sqlite3.Error:
                continue
            for idx, h in enumerate(hits):
                if len(h) < 2:
                    continue
                t_ref, raw_msg = str(h[0] or idx), str(h[1] or rule["name"])
                payload = {"rule": rule["name"], "target": t_ref}
                action_key = f"custom:{rule['id']}:{t_ref}"
                if rule["sql_query"] == norway_graph.RULE_SQL:
                    payload.update(sourceId=h["source_id"], year=h["year"])
                    existing = db.execute("SELECT payload_json, status FROM ontology_actions WHERE action_key=?",
                                          (action_key,)).fetchone()
                    if existing and json.loads(existing["payload_json"]) == payload:
                        continue
                    if existing and existing["status"] == "DISMISSED":
                        db.execute("UPDATE ontology_actions SET status='OPEN', executed_at=NULL, executed_by=NULL "
                                   "WHERE action_key=? AND executed_at IS NULL", (action_key,))
                self._upsert_action_on_conn(
                    db, action_key, rule["action_type"], rule["severity"],
                    t_ref if len(t_ref) == 36 else None,
                    raw_msg, apply_pseudonyms(raw_msg, all_sensitive), payload, build_id=build_id,
                )

        return db.execute(
            "SELECT COUNT(*) AS n FROM ontology_actions WHERE status = 'OPEN'"
        ).fetchone()["n"]

    def list_domain_objects(self, *, object_type=None, sanitized=True, limit=100, workspace_id=None):
        params = []
        where = "WHERE o.quality_status!='SUPERSEDED'"
        if workspace_id is not None:
            where += " AND o.workspace_id = ?"
            params.append(workspace_id)
        if object_type:
            where += " AND o.object_type = ?"
            params.append(object_type)
        params.append(max(1, min(500, int(limit))))
        props_col = "sanitized_props_json" if sanitized else "raw_props_json"
        with self.hub.lock:
            rows = self.hub.conn.execute(
                f"""
                SELECT o.uuid, o.object_type, o.business_key, o.title, o.status, o.amount, o.currency,
                       o.ref_date, o.due_date, o.{props_col} AS props_json, o.quality_status, o.quality_note,
                       (SELECT COUNT(*) FROM domain_object_sources ds WHERE ds.object_uuid = o.uuid) AS source_count
                FROM domain_objects o
                {where}
                ORDER BY o.updated_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            out = []
            for r in rows:
                links = self.hub.conn.execute(
                    """
                    SELECT l.relation, d.uuid, d.object_type, d.title, d.status, l.source_id AS sourceId,
                           s.name AS sourceName, l.from_uuid AS fromUuid
                    FROM domain_links l
                    JOIN domain_objects d ON d.uuid = CASE WHEN l.from_uuid = ? THEN l.to_uuid ELSE l.from_uuid END
                    LEFT JOIN sources s ON s.id = l.source_id
                    WHERE l.from_uuid = ? OR l.to_uuid = ?
                    """,
                    (r["uuid"], r["uuid"], r["uuid"]),
                ).fetchall()
                out.append({
                    "uuid": r["uuid"],
                    "objectType": r["object_type"],
                    "businessKey": r["business_key"],
                    "title": r["title"],
                    "status": r["status"],
                    "amount": r["amount"],
                    "currency": r["currency"],
                    "refDate": r["ref_date"],
                    "dueDate": r["due_date"],
                    "properties": json.loads(
                        r["props_json"] if sanitized else (self.hub.vault.decrypt_text(r["props_json"]) or "{}")
                    ),
                    "qualityStatus": r["quality_status"],
                    "qualityNote": r["quality_note"],
                    "sourceCount": r["source_count"],
                    "links": [dict(lnk) for lnk in links],
                })
            return out

    def norway_history(self, object_uuid):
        with self.hub.lock:
            rows = self.hub.conn.execute("""
                SELECT h.relation, h.from_uuid AS fromUuid, o.title, s.name AS sourceName,
                       s.id AS sourceId, s.ingested_at AS ingestedAt,
                       n.source_id = (SELECT MAX(r.source_id) FROM norway_records r
                                      WHERE r.public_id=n.public_id) AS current
                FROM norway_link_history h
                JOIN norway_records n ON h.source_id=n.source_id
                JOIN sources s ON s.id=n.source_id
                JOIN domain_objects o ON o.uuid=CASE WHEN h.from_uuid=? THEN h.to_uuid ELSE h.from_uuid END
                WHERE h.from_uuid=? OR h.to_uuid=?
                ORDER BY s.id DESC, h.relation, o.title
            """, (object_uuid, object_uuid, object_uuid)).fetchall()
            return [dict(row) for row in rows]

    def list_actions(self, *, status="OPEN", sanitized=True, limit=100, workspace_id=None):
        title_col = "sanitized_title" if sanitized else "raw_title"
        params = []
        clauses = []
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        if status and status != "ALL":
            clauses.append("status = ?")
            params.append(status)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(max(1, min(300, int(limit))))
        with self.hub.lock:
            rows = self.hub.conn.execute(
                f"""
                SELECT id, action_key, action_type, severity, status, target_uuid,
                       {title_col} AS title, payload_json, created_at, executed_at, executed_by
                FROM ontology_actions
                {where}
                ORDER BY CASE severity WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END, id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "actionKey": r["action_key"],
                    "actionType": r["action_type"],
                    "severity": r["severity"],
                    "status": r["status"],
                    "targetUuid": r["target_uuid"],
                    "title": r["title"] if sanitized else self.hub.vault.decrypt_text(r["title"]),
                    "payload": json.loads(r["payload_json"]),
                    "createdAt": r["created_at"],
                    "executedAt": r["executed_at"],
                    "executedBy": r["executed_by"],
                }
                for r in rows
            ]

    def execute_action(self, action_id, *, decision="EXECUTED", actor="local-operator"):
        """Execute or dismiss an Ontology Action, run MDM merge if applicable, and fire Ontology Webhooks."""
        if decision not in ("EXECUTED", "DISMISSED"):
            raise ValueError("Недопустимый статус действия.")
        now = time.time()
        with self.hub.lock:
            act = self.hub.conn.execute("SELECT * FROM ontology_actions WHERE id = ?", (int(action_id),)).fetchone()
            if not act:
                raise ValueError("Действие онтологии не найдено.")
            payload = json.loads(act["payload_json"])
            if decision == "EXECUTED" and act["action_type"] == "RESOLVE_MDM_DUPLICATE":
                p_uuid, s_uuid = payload.get("primaryUuid"), payload.get("secondaryUuid")
                if p_uuid and s_uuid and p_uuid != s_uuid:
                    if self.hub.conn.execute(
                        "SELECT 1 FROM norway_records WHERE object_uuid=? UNION ALL "
                        "SELECT 1 FROM norway_link_history WHERE to_uuid=? LIMIT 1", (s_uuid, s_uuid)
                    ).fetchone():
                        raise ValueError("Нельзя удалить участника из истории реестра при слиянии.")
                    self.hub.conn.execute(
                        "UPDATE OR IGNORE domain_links SET from_uuid = ? WHERE from_uuid = ?", (p_uuid, s_uuid)
                    )
                    self.hub.conn.execute(
                        "UPDATE OR IGNORE domain_links SET to_uuid = ? WHERE to_uuid = ?", (p_uuid, s_uuid)
                    )
                    self.hub.conn.execute(
                        "UPDATE OR IGNORE domain_object_sources SET object_uuid = ? WHERE object_uuid = ?", (p_uuid, s_uuid)
                    )
                    self.hub.conn.execute("DELETE FROM domain_objects WHERE uuid = ?", (s_uuid,))
            self.hub.conn.execute(
                "UPDATE ontology_actions SET status = ?, executed_at = ?, executed_by = ? WHERE id = ?",
                (decision, now, actor, act["id"]),
            )
            hooks = self.hub.conn.execute("SELECT * FROM webhooks").fetchall()
            self.hub.conn.commit()

        self.log_audit("ONTOLOGY_ACTION_" + decision, f"action:{action_id}", actor=actor, details={
            "actionType": act["action_type"], "targetUuid": act["target_uuid"],
        })
        dispatched = 0
        if decision == "EXECUTED" and hooks:
            event_body = json.dumps({
                "event": "ontology.action.executed",
                "actionId": act["id"],
                "actionType": act["action_type"],
                "severity": act["severity"],
                "title": act["sanitized_title"],
                "timestamp": now,
            }, ensure_ascii=False).encode("utf-8")
            for hook in hooks:
                if hook["event_filter"] not in ("*", act["action_type"]):
                    continue
                try:
                    self.hub.rbac.check_external_egress("webhook", hook["url"], actor=actor)
                    req = Request(hook["url"], data=event_body, headers={"Content-Type": "application/json"})
                    with urlopen(req, timeout=5):
                        dispatched += 1
                except Exception:
                    continue
        return {"id": act["id"], "status": decision, "webhooksDispatched": dispatched}

    def register_webhook(self, url, label="Webhook", event_filter="*", *, allow_local=False):
        self.hub.rbac.check_external_egress("webhook", url)
        parsed = urlsplit((url or "").strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Укажите корректный http(s) URL вебхука.")
        if not allow_local:
            infos = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_loopback or ip.is_private or ip.is_link_local:
                    raise ValueError("Внутренние адреса вебхуков запрещены политикой безопасности.")
        with self.hub.lock:
            self.hub.conn.execute(
                "INSERT INTO webhooks (label, url, event_filter, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(url) DO UPDATE SET label = excluded.label, event_filter = excluded.event_filter",
                (label[:80], url.strip(), event_filter, time.time()),
            )
            self.hub.conn.commit()
        self.log_audit("REGISTER_WEBHOOK", url.strip())
        return {"label": label, "url": url.strip(), "eventFilter": event_filter}

    def set_quality_verification(self, target_kind, target_id, status, note="", *, actor="reviewer"):
        """Human-in-the-loop QA dashboard action: VERIFIED, FLAGGED, or QUARANTINED."""
        if status not in ("VERIFIED", "FLAGGED", "QUARANTINED", "AUTO"):
            raise ValueError("Недопустимый статус качества.")
        with self.hub.lock:
            if target_kind == "source":
                self.hub.conn.execute(
                    "UPDATE sources SET quality_status = ?, quality_note = ? WHERE id = ?",
                    (status, note[:240], int(target_id)),
                )
            elif target_kind == "object":
                self.hub.conn.execute(
                    "UPDATE domain_objects SET quality_status = ?, quality_note = ? WHERE uuid = ?",
                    (status, note[:240], str(target_id)),
                )
            else:
                raise ValueError("Укажите target_kind: 'source' или 'object'.")
            self.hub.conn.commit()
        self.log_audit("QUALITY_VERIFY", f"{target_kind}:{target_id}", actor=actor, details={"status": status, "note": note})
        return {"targetKind": target_kind, "targetId": target_id, "qualityStatus": status, "note": note}

    def detect_conflicts(self, *, workspace_id=None):
        """Return field-level provenance conflicts across multiple current sources for the same domain object."""
        params = []
        ws_sql = ""
        if workspace_id is not None:
            ws_sql = "AND p.workspace_id = ?"
            params.append(workspace_id)
        with self.hub.lock:
            rows = self.hub.conn.execute(
                f"""
                SELECT p.object_uuid, p.field_name, p.field_value, p.source_id, p.origin, p.observed_at,
                       o.object_type, o.title, o.workspace_id
                FROM domain_object_provenance p
                JOIN domain_objects o ON o.uuid = p.object_uuid
                WHERE p.is_current = 1 {ws_sql}
                ORDER BY p.object_uuid, p.field_name, p.observed_at DESC
                """,
                params,
            ).fetchall()
        grouped = {}
        for r in rows:
            grouped.setdefault((r["object_uuid"], r["field_name"]), []).append(r)
        conflicts = []
        for (obj_uuid, field_name), entries in grouped.items():
            # A USER_CORRECTED override resolves prior extracted conflicts on that field.
            if any(e["origin"] == "USER_CORRECTED" for e in entries):
                continue
            vals = {}
            for e in entries:
                vals.setdefault(str(e["field_value"]).strip(), []).append(int(e["source_id"]))
            if len(vals) > 1:
                sample = entries[0]
                conflicts.append({
                    "objectUuid": obj_uuid,
                    "objectType": sample["object_type"],
                    "title": sample["title"],
                    "workspaceId": sample["workspace_id"],
                    "fieldName": field_name,
                    "values": [{"value": k, "sourceIds": sorted(set(v))} for k, v in vals.items()],
                })
        return conflicts

    def correct_domain_object(self, object_uuid, updates, *, actor="analyst", note="", workspace_id=None):
        """Human-in-the-loop field correction with provenance tracking and immediate rule re-evaluation."""
        if not isinstance(updates, dict) or not updates:
            raise ValueError("Укажите хотя бы одно поле для исправления.")
        allowed = {"amount", "currency", "dueDate", "status", "title"}
        bad = set(updates) - allowed
        if bad:
            raise ValueError(f"Недопустимые поля для исправления: {', '.join(sorted(bad))}.")
        now = time.time()
        with self.hub.lock, self.hub.conn:
            row = self.hub.conn.execute("SELECT * FROM domain_objects WHERE uuid = ?", (str(object_uuid),)).fetchone()
            if not row:
                raise ValueError("Объект онтологии не найден.")
            if workspace_id is not None and row["workspace_id"] != workspace_id:
                import security
                raise security.AccessDeniedError("Объект принадлежит другому NDA-пространству.")
            new_amount = float(updates["amount"]) if "amount" in updates and updates["amount"] not in (None, "") else row["amount"]
            new_currency = str(updates["currency"]).strip().upper() if "currency" in updates else row["currency"]
            new_due = norm_date(str(updates["dueDate"])) if "dueDate" in updates and updates["dueDate"] else (None if "dueDate" in updates else row["due_date"])
            new_status = str(updates["status"]).strip().lower() if "status" in updates else row["status"]
            new_title = str(updates["title"]).strip()[:120] if "title" in updates else row["title"]
            self.hub.conn.execute(
                """
                UPDATE domain_objects
                SET amount = ?, currency = ?, due_date = ?, status = ?, title = ?,
                    quality_status = 'VERIFIED', quality_note = ?, updated_at = ?
                WHERE uuid = ?
                """,
                (new_amount, new_currency, new_due, new_status, new_title, note[:240], now, row["uuid"]),
            )
            src_row = self.hub.conn.execute(
                "SELECT source_id FROM domain_object_sources WHERE object_uuid = ? ORDER BY source_id DESC LIMIT 1",
                (row["uuid"],),
            ).fetchone()
            if src_row:
                field_map = {"amount": ("amount", new_amount), "currency": ("currency", new_currency),
                             "dueDate": ("due_date", new_due), "status": ("status", new_status), "title": ("title", new_title)}
                for k in updates:
                    fn, fv = field_map[k]
                    self.hub.conn.execute(
                        "UPDATE domain_object_provenance SET is_current = 0 WHERE object_uuid = ? AND field_name = ?",
                        (row["uuid"], fn),
                    )
                    self.hub.conn.execute(
                        """
                        INSERT INTO domain_object_provenance (
                            workspace_id, object_uuid, source_id, section, field_name, field_value,
                            is_current, origin, actor, observed_at
                        ) VALUES (?, ?, ?, 'manual', ?, ?, 1, 'USER_CORRECTED', ?, ?)
                        """,
                        (row["workspace_id"], row["uuid"], src_row["source_id"], fn, str(fv or ""), actor, now),
                    )
            self._evaluate_rules_locked()
        self.log_audit("OBJECT_FIELD_CORRECTED", f"object:{row['uuid']}", actor=actor,
                       details={"updates": updates, "note": note[:160], "workspaceId": row["workspace_id"]})
        return {"uuid": row["uuid"], "workspaceId": row["workspace_id"], "qualityStatus": "VERIFIED",
                "amount": new_amount, "currency": new_currency, "dueDate": new_due, "status": new_status, "title": new_title}

    def ingest_webhook_event(self, source_tag, payload_bytes):
        """Inbound Foundry Event Listener: turns real-time JSON/text webhook payloads into incremental Ontology builds."""
        clean_tag = re.sub(r"[^A-Za-z0-9_-]+", "_", source_tag or "stream")[:40]
        stamp = int(time.time() * 1000)
        name = f"event-{clean_tag}-{stamp}.json"
        res = self.hub.ingest_bytes(name, payload_bytes, uri=f"webhook://{clean_tag}/{stamp}")
        self.log_audit("INBOUND_WEBHOOK", f"webhook://{clean_tag}", details={"sourceId": res["id"]})
        return res

    def lineage(self, *, limit=60):
        with self.hub.lock:
            builds = [
                {
                    "id": b["id"],
                    "kind": b["build_kind"],
                    "trigger": b["trigger_ref"],
                    "status": b["status"],
                    "health": json.loads(b["health_json"]),
                    "metrics": json.loads(b["metrics_json"]),
                    "createdAt": b["created_at"],
                }
                for b in self.hub.conn.execute(
                    "SELECT * FROM builds ORDER BY id DESC LIMIT ?", (max(1, min(100, int(limit))),)
                ).fetchall()
            ]
            edges = [
                dict(e)
                for e in self.hub.conn.execute(
                    "SELECT build_id, upstream_ref, downstream_ref, transform, created_at "
                    "FROM lineage_edges ORDER BY id DESC LIMIT ?",
                    (max(1, min(300, int(limit) * 3)),),
                ).fetchall()
            ]
            audits = [
                {
                    "id": a["id"], "ts": a["ts"], "actor": a["actor"], "operation": a["operation"],
                    "clearance": a["clearance"], "target": a["target"], "details": json.loads(a["details_json"]),
                }
                for a in self.hub.conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 40").fetchall()
            ]
            return {"builds": builds, "edges": edges, "auditLog": audits}

    def metrics(self, *, workspace_id=None):
        """Quality and Business Discrepancy KPIs ('разрывы', OCR/LLM quality, MDM health)."""
        ws_p = (workspace_id,) if workspace_id is not None else ()
        ws_and = "AND workspace_id = ?" if workspace_id is not None else ""
        ws_where = "WHERE workspace_id = ?" if workspace_id is not None else ""
        with self.hub.lock:
            src_total = self.hub.conn.execute(
                f"SELECT COUNT(*) AS n FROM sources WHERE is_current = 1 {ws_and}", ws_p
            ).fetchone()["n"]
            src_verified = self.hub.conn.execute(
                f"SELECT COUNT(*) AS n FROM sources WHERE is_current = 1 AND quality_status = 'VERIFIED' {ws_and}", ws_p
            ).fetchone()["n"]
            src_flagged = self.hub.conn.execute(
                f"SELECT COUNT(*) AS n FROM sources WHERE is_current = 1 AND quality_status IN ('FLAGGED', 'QUARANTINED', 'NEEDS_REVIEW') {ws_and}", ws_p
            ).fetchone()["n"]
            ocr_ok = self.hub.conn.execute(
                f"SELECT COUNT(*) AS n FROM sources WHERE is_current = 1 AND ocr_failed = 0 {ws_and}", ws_p
            ).fetchone()["n"]
            obj_counts = {
                r["object_type"]: r["n"]
                for r in self.hub.conn.execute(
                    f"SELECT object_type, COUNT(*) AS n FROM domain_objects WHERE quality_status!='SUPERSEDED' {ws_and} GROUP BY object_type",
                    ws_p,
                ).fetchall()
            }
            unpaid_row = self.hub.conn.execute(
                f"SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS total "
                f"FROM domain_objects WHERE object_type = 'Invoice' AND quality_status!='SUPERSEDED' "
                f"AND status IN ('unpaid', 'overdue', 'partial') {ws_and}",
                ws_p,
            ).fetchone()
            overdue_cnt = self.hub.conn.execute(
                f"SELECT COUNT(*) AS cnt FROM domain_objects WHERE object_type = 'Invoice' AND quality_status!='SUPERSEDED' "
                f"AND status = 'overdue' {ws_and}",
                ws_p,
            ).fetchone()["cnt"]
            open_actions = {
                r["action_type"]: r["n"]
                for r in self.hub.conn.execute(
                    f"SELECT action_type, COUNT(*) AS n FROM ontology_actions WHERE status = 'OPEN' {ws_and} GROUP BY action_type",
                    ws_p,
                ).fetchall()
            }
            return {
                "extractionQuality": {
                    "totalSources": src_total,
                    "verifiedSources": src_verified,
                    "flaggedOrReviewSources": src_flagged,
                    "ocrSuccessRate": round(ocr_ok / src_total, 4) if src_total else 1.0,
                },
                "businessOntology": {
                    "objectsByType": obj_counts,
                    "unpaidInvoicesCount": unpaid_row["cnt"],
                    "overdueInvoicesCount": overdue_cnt,
                    "unpaidInvoicesTotalAmount": round(unpaid_row["total"], 2),
                    "openActionsByType": open_actions,
                    "openDiscrepanciesTotal": sum(open_actions.values()),
                },
            }

    # --- Multimodal Data Plane (MMDP): Virtual Tables, Read-Only Sandboxed SQL & Open Datasets ---

    def register_virtual_table(self, name, file_path, *, subtable=""):
        """Zero-copy Data Virtualization: register an external CSV, TSV, JSONL, or SQLite table without copying data."""
        if not SAFE_IDENT.fullmatch(name or ""):
            raise ValueError("Имя виртуальной таблицы должно состоять из латинских букв, цифр и '_'.")
        target = Path(file_path).resolve()
        if not target.is_file():
            raise ValueError(f"Внешний файл не найден: {target}")
        ext = target.suffix.lower()
        fmt = {".csv": "csv", ".tsv": "tsv", ".jsonl": "jsonl", ".db": "sqlite", ".sqlite": "sqlite", ".sqlite3": "sqlite"}.get(ext)
        if not fmt:
            raise ValueError("Виртуальные таблицы поддерживают .csv, .tsv, .jsonl и .sqlite/.db.")

        columns = self._inspect_virtual_columns(fmt, target, subtable)
        with self.hub.lock:
            self.hub.conn.execute(
                """
                INSERT INTO virtual_tables (name, format, path, subtable, columns_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    format = excluded.format, path = excluded.path,
                    subtable = excluded.subtable, columns_json = excluded.columns_json
                """,
                (name, fmt, str(target), subtable, json.dumps(columns, ensure_ascii=False), time.time()),
            )
            self.hub.conn.commit()
        self.log_audit("REGISTER_VIRTUAL_TABLE", f"vtab:{name}", details={"format": fmt, "columns": columns})
        return {"name": name, "format": fmt, "path": str(target), "subtable": subtable, "columns": columns}

    def _inspect_virtual_columns(self, fmt, target, subtable):
        from hub import decode_text

        if fmt in ("csv", "tsv"):
            raw = decode_text(target.read_bytes()[:65536])
            delim = "\t" if fmt == "tsv" else (";" if raw.count(";") > raw.count(",") else ",")
            row = next(csv.reader(io.StringIO(raw), delimiter=delim), [])
            cols = [re.sub(r"\W+", "_", c.strip()) or f"col_{i}" for i, c in enumerate(row)]
            if not cols:
                raise ValueError("Внешний CSV/TSV не содержит заголовков.")
            return cols
        if fmt == "jsonl":
            for line in decode_text(target.read_bytes()[:65536]).splitlines():
                if line.strip():
                    obj = json.loads(line)
                    if isinstance(obj, dict) and obj:
                        return [re.sub(r"\W+", "_", str(k)) for k in obj.keys()]
            raise ValueError("Внешний JSONL не содержит JSON-объектов.")
        if fmt == "sqlite":
            if not SAFE_IDENT.fullmatch(subtable or ""):
                raise ValueError("Для внешней SQLite БД укажите корректное имя таблицы subtable.")
            with sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True) as ext_con:
                cols = [r[1] for r in ext_con.execute(f"PRAGMA table_info({subtable})").fetchall()]
            if not cols:
                raise ValueError(f"Таблица {subtable} не найдена во внешней БД.")
            return cols
        raise ValueError("Неизвестный формат виртуальной таблицы.")

    def list_virtual_tables(self):
        with self.hub.lock:
            return [
                {
                    "id": r["id"], "name": r["name"], "format": r["format"], "path": r["path"],
                    "subtable": r["subtable"], "columns": json.loads(r["columns_json"]),
                }
                for r in self.hub.conn.execute("SELECT * FROM virtual_tables ORDER BY name ASC").fetchall()
            ]

    def _populate_virtual_tables_in_temp(self, session_conn, sql_text):
        """Materialize ONLY the virtual tables referenced in sql_text into an ephemeral in-memory temp schema."""
        from hub import decode_text

        vtabs = self.list_virtual_tables()
        sql_low = sql_text.casefold()
        for vt in vtabs:
            vname = f"vtab_{vt['name']}"
            if vname.casefold() not in sql_low:
                continue
            target = Path(vt["path"])
            if not target.is_file():
                continue
            cols = vt["columns"]
            col_defs = ", ".join(f'"{c}" TEXT' for c in cols)
            session_conn.execute(f"CREATE TEMP TABLE {vname} ({col_defs})")
            placeholders = ", ".join("?" for _ in cols)
            if vt["format"] in ("csv", "tsv"):
                text = decode_text(target.read_bytes())
                delim = "\t" if vt["format"] == "tsv" else (";" if text[:4096].count(";") > text[:4096].count(",") else ",")
                reader = csv.reader(io.StringIO(text), delimiter=delim)
                next(reader, None)
                batch = []
                for idx, row in enumerate(reader):
                    if idx >= 25000:
                        break
                    padded = (row + [""] * len(cols))[:len(cols)]
                    batch.append(padded)
                session_conn.executemany(f"INSERT INTO temp.{vname} VALUES ({placeholders})", batch)
            elif vt["format"] == "jsonl":
                batch = []
                for idx, line in enumerate(decode_text(target.read_bytes()).splitlines()):
                    if idx >= 25000:
                        break
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        norm_obj = {re.sub(r"\W+", "_", str(k)): str(v) if v is not None else "" for k, v in obj.items()}
                        batch.append([norm_obj.get(c, "") for c in cols])
                session_conn.executemany(f"INSERT INTO temp.{vname} VALUES ({placeholders})", batch)
            elif vt["format"] == "sqlite":
                with sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True) as ext_con:
                    col_list = ", ".join(f'"{c}"' for c in cols)
                    rows = ext_con.execute(f"SELECT {col_list} FROM {vt['subtable']} LIMIT 25000").fetchall()
                session_conn.executemany(f"INSERT INTO temp.{vname} VALUES ({placeholders})", rows)

    def execute_readonly_sql(self, sql_query, *, sanitized=True, limit=200, workspace_id=None):
        """Execute a strictly read-only SQL SELECT query over the Ontology + Virtual Tables with C-level column & workspace security."""
        cleaned = (sql_query or "").strip().rstrip(";").strip()
        if not cleaned or not cleaned.casefold().startswith(("select", "with")):
            raise ValueError("Разрешены только аналитические запросы SELECT / WITH.")
        if ";" in cleaned:
            raise ValueError("Разрешён только один SQL-запрос за вызов.")

        limit = max(1, min(1000, int(limit)))
        if not sanitized:
            self.hub.vault._require_unlocked()
        clearance = "DECLASSIFIED" if sanitized else "CLASSIFIED"
        self.log_audit("MMDP_SQL_QUERY", cleaned[:120], clearance=clearance,
                       details={"workspaceId": workspace_id} if workspace_id else None)

        scoped_tables = {
            "sources", "domain_objects", "ontology_actions", "chunks",
            "facts", "timeline_events", "entity_mentions", "domain_links",
        }
        gateway_internal_tables = {
            "nda_workspaces", "nda_custom_terms", "gateway_alias_map",
            "gateway_providers", "gateway_requests", "rbac_workspace_grants",
            "nda_policy_history",
        }

        ro_conn = sqlite3.connect(str(self.hub.db_path))
        try:
            self._populate_virtual_tables_in_temp(ro_conn, cleaned)
            if workspace_id is not None:
                ws_lit = str(workspace_id).replace("'", "''")
                ro_conn.executescript(
                    f"""
                    CREATE TEMP VIEW sources AS SELECT * FROM main.sources WHERE workspace_id = '{ws_lit}';
                    CREATE TEMP VIEW domain_objects AS SELECT * FROM main.domain_objects WHERE workspace_id = '{ws_lit}';
                    CREATE TEMP VIEW ontology_actions AS SELECT * FROM main.ontology_actions WHERE workspace_id = '{ws_lit}';
                    CREATE TEMP VIEW chunks AS
                        SELECT c.* FROM main.chunks c JOIN main.sources s ON s.id = c.source_id WHERE s.workspace_id = '{ws_lit}';
                    CREATE TEMP VIEW facts AS
                        SELECT f.* FROM main.facts f JOIN main.sources s ON s.id = f.source_id WHERE s.workspace_id = '{ws_lit}';
                    CREATE TEMP VIEW timeline_events AS
                        SELECT t.* FROM main.timeline_events t JOIN main.sources s ON s.id = t.source_id WHERE s.workspace_id = '{ws_lit}';
                    CREATE TEMP VIEW entity_mentions AS
                        SELECT m.* FROM main.entity_mentions m JOIN main.sources s ON s.id = m.source_id WHERE s.workspace_id = '{ws_lit}';
                    CREATE TEMP VIEW domain_links AS
                        SELECT l.* FROM main.domain_links l
                        JOIN main.domain_objects d1 ON d1.uuid = l.from_uuid
                        JOIN main.domain_objects d2 ON d2.uuid = l.to_uuid
                        WHERE d1.workspace_id = '{ws_lit}' AND d2.workspace_id = '{ws_lit}';
                    """
                )
            ro_conn.execute("PRAGMA query_only = ON")

            allowed_actions = {
                sqlite3.SQLITE_SELECT,
                sqlite3.SQLITE_READ,
                sqlite3.SQLITE_FUNCTION,
            }

            def authorizer(action_code, arg1, arg2, dbname, source):
                if action_code not in allowed_actions:
                    return sqlite3.SQLITE_DENY
                if action_code == sqlite3.SQLITE_READ and (arg1, arg2) == ("rbac_tokens", "token_hash"):
                    return sqlite3.SQLITE_IGNORE
                if workspace_id is not None and action_code == sqlite3.SQLITE_READ:
                    if arg1 and arg1.startswith("chunks_fts"):
                        return sqlite3.SQLITE_DENY
                    if dbname == "main" and arg1 in scoped_tables and source not in scoped_tables:
                        return sqlite3.SQLITE_DENY
                    if sanitized and arg1 in gateway_internal_tables:
                        return sqlite3.SQLITE_DENY
                if sanitized and action_code == sqlite3.SQLITE_READ and (arg1, arg2) in SENSITIVE_SQL_COLUMNS:
                    return sqlite3.SQLITE_IGNORE
                return sqlite3.SQLITE_OK

            ro_conn.set_authorizer(authorizer)
            cur = ro_conn.execute(f"SELECT * FROM ({cleaned}) LIMIT ?", (limit,))
            columns = [desc[0] for desc in (cur.description or [])]
            raw_rows = cur.fetchall()
            if sanitized:
                rows = [list(r) for r in raw_rows]
            else:
                rows = [
                    [
                        self.hub.vault.decrypt_text(cell)
                        if isinstance(cell, str) and cell.startswith("SLM1$")
                        else (
                            self.hub.vault.decrypt_blob(cell)
                            if isinstance(cell, (bytes, memoryview)) and bytes(cell).startswith(b"SLMB1")
                            else cell
                        )
                        for cell in r
                    ]
                    for r in raw_rows
                ]
        except sqlite3.Error as err:
            raise ValueError(f"SQL отклонён: {err}") from None
        finally:
            ro_conn.close()
        return {"clearance": clearance, "columns": columns, "rows": rows, "count": len(rows)}

    def export_dataset(self, dataset_name, *, fmt="csv", sanitized=True, workspace_id=None):
        """Export open MMDP datasets (contracts, invoices, payments, counterparties, actions, facts) in CSV or JSONL."""
        queries = {
            "domain_objects": (
                "SELECT uuid, object_type, business_key, title, status, amount, currency, ref_date, due_date, "
                + ("sanitized_props_json" if sanitized else "raw_props_json") + " AS properties, quality_status "
                "FROM domain_objects WHERE quality_status!='SUPERSEDED' ORDER BY object_type, updated_at DESC"
            ),
            "contracts": "SELECT uuid, business_key AS contract_no, title, status, amount, currency, ref_date, due_date, quality_status FROM domain_objects WHERE object_type = 'Contract'",
            "invoices": "SELECT uuid, business_key AS invoice_no, title, status, amount, currency, ref_date, due_date, quality_status FROM domain_objects WHERE object_type = 'Invoice'",
            "payments": "SELECT uuid, business_key AS payment_no, title, status, amount, currency, ref_date FROM domain_objects WHERE object_type = 'Payment'",
            "counterparties": (
                "SELECT uuid, business_key, title, status, "
                + ("sanitized_props_json" if sanitized else "raw_props_json") + " AS properties "
                "FROM domain_objects WHERE object_type = 'Counterparty' AND quality_status!='SUPERSEDED'"
            ),
            "actions": (
                "SELECT id, action_type, severity, status, target_uuid, "
                + ("sanitized_title" if sanitized else "raw_title") + " AS title, created_at, executed_at "
                "FROM ontology_actions ORDER BY id DESC"
            ),
            "facts": "SELECT source_id, section, fact_key, fact_value FROM facts ORDER BY id DESC",
        }
        if dataset_name not in queries:
            raise ValueError(f"Неизвестный датасет: {dataset_name}. Доступны: {', '.join(queries)}")
        res = self.execute_readonly_sql(queries[dataset_name], sanitized=sanitized, limit=1000, workspace_id=workspace_id)
        cols, rows = res["columns"], res["rows"]
        if fmt == "jsonl":
            lines = [json.dumps(dict(zip(cols, r)), ensure_ascii=False) for r in rows]
            return "\n".join(lines).encode("utf-8"), "application/x-ndjson; charset=utf-8", f"{dataset_name}.jsonl"
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(cols)
        writer.writerows(rows)
        return ("\ufeff" + buf.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", f"{dataset_name}.csv"

    def export_verified_training_jsonl(self):
        """Turn human-VERIFIED sources in the Vault into supervised training.jsonl records for Qwen3-4B LoRA!"""
        self.hub.vault._require_unlocked()
        with self.hub.lock:
            sources = self.hub.conn.execute(
                "SELECT id, raw_text FROM sources WHERE quality_status = 'VERIFIED' AND raw_text != ''"
            ).fetchall()
            records = []
            for src in sources:
                dec_raw = self.hub.vault.decrypt_text(src["raw_text"])
                mentions = self.hub.conn.execute(
                    """
                    SELECT DISTINCT m.surface, e.kind
                    FROM entity_mentions m
                    JOIN canonical_entities e ON e.id = m.entity_id
                    WHERE m.source_id = ? AND e.is_sensitive = 1
                      AND e.kind IN ('name', 'address', 'contact', 'identifier', 'financial', 'secret', 'other')
                    """,
                    (src["id"],),
                ).fetchall()
                raw_lines = [ln.strip() for ln in dec_raw.splitlines() if ln.strip()][:25]
                if not raw_lines:
                    continue
                lines_dict = {str(idx): ln for idx, ln in enumerate(raw_lines, 1)}
                matches = []
                seen_matches = set()
                for idx_str, ln in lines_dict.items():
                    for m in mentions:
                        surf = self.hub.vault.decrypt_text(m["surface"])
                        if surf and surf in ln and (idx_str, surf, m["kind"]) not in seen_matches:
                            seen_matches.add((idx_str, surf, m["kind"]))
                            matches.append({"line": int(idx_str), "quote": surf, "kind": m["kind"]})
                records.append(json.dumps({"lines": lines_dict, "matches": matches}, ensure_ascii=False))
        return ("\n".join(records) + ("\n" if records else "")).encode("utf-8")

    # --- HyperAuto Pipeline Builder, Custom Rules, Ontology What-If Simulator & AIP SQL ---

    def hyperauto_suggest_pipeline(self, vtab_name):
        """Palantir HyperAuto: inspect a Virtual Table's columns and auto-generate an Ontology mapping pipeline."""
        vtabs = {v["name"]: v for v in self.list_virtual_tables()}
        if vtab_name not in vtabs:
            raise ValueError(f"Виртуальная таблица '{vtab_name}' не найдена.")
        cols = vtabs[vtab_name]["columns"]
        low_map = {c.casefold(): c for c in cols}

        def pick(*candidates):
            for cand in candidates:
                for low, orig in low_map.items():
                    if cand in low:
                        return orig
            return ""

        inv_col = pick("invoice", "счет", "счёт", "faktura")
        con_col = pick("contract", "договор", "контракт", "avtale")
        pay_col = pick("payment", "платеж", "платёж", "оплата")
        cp_col = pick("inn", "инн", "orgnr", "counterparty", "контрагент", "vendor", "customer", "client")

        if inv_col:
            obj_type, key_col = "Invoice", inv_col
        elif pay_col:
            obj_type, key_col = "Payment", pay_col
        elif con_col:
            obj_type, key_col = "Contract", con_col
        elif cp_col:
            obj_type, key_col = "Counterparty", cp_col
        else:
            obj_type, key_col = "AssetRecord", cols[0]

        title_col = pick("title", "name", "наименование", "контрагент", "описание") or key_col
        amount_col = pick("amount", "total", "сумм", "стоимост", "price", "beløp")
        currency_col = pick("currency", "валюта", "cur", "valuta")
        due_col = pick("due", "срок", "deadline", "forfall")
        status_col = pick("status", "статус", "state")

        return {
            "name": f"hyperauto_{vtab_name}",
            "sqlQuery": f"SELECT * FROM vtab_{vtab_name}",
            "targetObjectType": obj_type,
            "keyCol": key_col,
            "titleCol": title_col,
            "amountCol": amount_col,
            "currencyCol": currency_col,
            "dueDateCol": due_col,
            "statusCol": status_col,
            "detectedColumns": cols,
        }

    def save_pipeline(self, spec):
        name = str(spec.get("name", "")).strip()
        if not SAFE_IDENT.fullmatch(name):
            raise ValueError("Имя пайплайна должно состоять из латинских букв, цифр и '_'.")
        sql_q = str(spec.get("sqlQuery", "")).strip().rstrip(";")
        # Dry-run validate SQL in read-only sandbox before saving.
        preview = self.execute_readonly_sql(sql_q, sanitized=True, limit=5)
        obj_type = str(spec.get("targetObjectType", "CustomObject")).strip()[:40]
        key_col = str(spec.get("keyCol", "")).strip()
        if key_col not in preview["columns"]:
            raise ValueError(f"Ключевая колонка '{key_col}' отсутствует в результате SQL ({preview['columns']}).")

        now = time.time()
        with self.hub.lock:
            self.hub.conn.execute(
                """
                INSERT INTO pipelines (
                    name, sql_query, target_object_type, key_col, title_col, amount_col,
                    currency_col, due_date_col, status_col, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    sql_query = excluded.sql_query,
                    target_object_type = excluded.target_object_type,
                    key_col = excluded.key_col,
                    title_col = excluded.title_col,
                    amount_col = excluded.amount_col,
                    currency_col = excluded.currency_col,
                    due_date_col = excluded.due_date_col,
                    status_col = excluded.status_col
                """,
                (
                    name, sql_q, obj_type, key_col,
                    str(spec.get("titleCol", "")).strip(),
                    str(spec.get("amountCol", "")).strip(),
                    str(spec.get("currencyCol", "")).strip(),
                    str(spec.get("dueDateCol", "")).strip(),
                    str(spec.get("statusCol", "")).strip(),
                    now,
                ),
            )
            self.hub.conn.commit()
        self.log_audit("SAVE_PIPELINE", f"pipeline:{name}", details={"targetObjectType": obj_type})
        return {"name": name, "targetObjectType": obj_type, "previewCount": preview["count"]}

    def list_pipelines(self):
        with self.hub.lock:
            return [
                dict(r)
                for r in self.hub.conn.execute("SELECT * FROM pipelines ORDER BY id DESC").fetchall()
            ]

    def run_pipeline(self, name_or_id):
        """Execute a saved Pipeline Builder transform into Domain Objects with full Build & Lineage tracking."""
        t0 = time.perf_counter()
        with self.hub.lock:
            if str(name_or_id).isdigit():
                pipe = self.hub.conn.execute("SELECT * FROM pipelines WHERE id = ?", (int(name_or_id),)).fetchone()
            else:
                pipe = self.hub.conn.execute("SELECT * FROM pipelines WHERE name = ?", (str(name_or_id),)).fetchone()
            if not pipe:
                raise ValueError("Пайплайн не найден.")

        res = self.execute_readonly_sql(pipe["sql_query"], sanitized=False, limit=1000)
        cols = res["columns"]
        now = time.time()

        with self.hub.lock:
            cur = self.hub.conn.execute(
                "INSERT INTO builds (build_kind, trigger_ref, status, health_json, metrics_json, created_at) "
                "VALUES ('PIPELINE_RUN', ?, 'SUCCEEDED', '[{\"check\":\"sql_valid\",\"passed\":true}]', '{}', ?)",
                (f"pipeline:{pipe['name']}", now),
            )
            build_id = cur.lastrowid
            touched = 0
            for raw_row in res["rows"]:
                record = dict(zip(cols, raw_row))
                bkey = str(record.get(pipe["key_col"], "")).strip()
                if not bkey:
                    continue
                raw_title = str(record.get(pipe["title_col"], "")).strip() if pipe["title_col"] else ""
                title = f"{pipe['target_object_type']} {raw_title or bkey}"
                amt, cur_code = (None, "")
                if pipe["amount_col"] and record.get(pipe["amount_col"]) not in (None, ""):
                    amt, cur_code = parse_money(
                        str(record[pipe["amount_col"]]),
                        str(record.get(pipe["currency_col"], "") or "") if pipe["currency_col"] else "",
                    )
                due = norm_date(str(record.get(pipe["due_date_col"], "") or "")) if pipe["due_date_col"] else None
                st = str(record.get(pipe["status_col"], "") or "").strip().lower() if pipe["status_col"] else ""
                if not st:
                    st = "unpaid" if pipe["target_object_type"] == "Invoice" else "active"
                obj_uuid = self._upsert_domain_object(
                    pipe["target_object_type"], bkey, title, status=st,
                    amount=amt, currency=cur_code, due_date=due,
                    props={k: v for k, v in record.items() if v is not None},
                    build_id=build_id,
                )
                self.hub.conn.execute(
                    "INSERT INTO lineage_edges (build_id, upstream_ref, downstream_ref, transform, created_at) "
                    "VALUES (?, ?, ?, 'pipeline_transform', ?)",
                    (build_id, f"pipeline:{pipe['name']}", f"object:{obj_uuid}", now),
                )
                touched += 1

            open_actions = self._evaluate_rules_locked(build_id=build_id)
            metrics = {
                "pipeline": pipe["name"],
                "rowsRead": len(res["rows"]),
                "objectsUpserted": touched,
                "openActions": open_actions,
                "durationMs": round((time.perf_counter() - t0) * 1000, 2),
            }
            self.hub.conn.execute(
                "UPDATE builds SET metrics_json = ? WHERE id = ?",
                (json.dumps(metrics, ensure_ascii=False), build_id),
            )
            self.hub.conn.execute(
                "UPDATE pipelines SET last_run_at = ?, last_rows = ? WHERE id = ?",
                (now, touched, pipe["id"]),
            )
            self.hub.conn.commit()
        self.log_audit("RUN_PIPELINE", f"pipeline:{pipe['name']}", details=metrics)
        return {"buildId": build_id, **metrics}

    def save_custom_rule(self, name, sql_query, *, action_type="CUSTOM_RULE_ALERT", severity="HIGH"):
        """Register a declarative SQL business rule returning (target_uuid_or_key, alert_message)."""
        clean_name = (name or "").strip()[:64]
        if not clean_name:
            raise ValueError("Укажите название бизнес-правила.")
        if severity not in ("HIGH", "MEDIUM", "LOW"):
            raise ValueError("Допустимые уровни severity: HIGH, MEDIUM, LOW.")
        preview = self.execute_readonly_sql(sql_query, sanitized=True, limit=10)
        if len(preview["columns"]) < 2:
            raise ValueError("SQL бизнес-правила должен возвращать минимум 2 колонки: (target_id, message).")
        with self.hub.lock:
            self.hub.conn.execute(
                """
                INSERT INTO custom_rules (name, action_type, severity, sql_query, enabled, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT(name) DO UPDATE SET
                    action_type = excluded.action_type,
                    severity = excluded.severity,
                    sql_query = excluded.sql_query,
                    enabled = 1
                """,
                (clean_name, re.sub(r"\W+", "_", action_type.upper())[:40], severity, sql_query.strip().rstrip(";"), time.time()),
            )
            open_cnt = self._evaluate_rules_locked()
            self.hub.conn.commit()
        self.log_audit("SAVE_CUSTOM_RULE", clean_name, details={"matchesNow": preview["count"]})
        return {"name": clean_name, "matchesNow": preview["count"], "totalOpenActions": open_cnt}

    def list_custom_rules(self):
        with self.hub.lock:
            return [dict(r) for r in self.hub.conn.execute("SELECT * FROM custom_rules ORDER BY id DESC").fetchall()]

    def simulate_scenario(self, options, *, sanitized=True):
        """Branch the live Ontology into an isolated in-memory SQLite snapshot and run What-If stress simulations."""
        t0 = time.perf_counter()
        shift_days = int(options.get("dateShiftDays", 0) or 0)
        limit_delta_pct = float(options.get("contractLimitDeltaPct", 0.0) or 0.0)
        hypo_payments = options.get("hypotheticalPayments") or []
        sim_date = (date.today() + timedelta(days=shift_days)).isoformat()
        title_col = "sanitized_title" if sanitized else "raw_title"

        def snapshot_kpis(db):
            unpaid = db.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS total "
                "FROM domain_objects WHERE object_type = 'Invoice' AND status IN ('unpaid', 'overdue', 'partial')"
            ).fetchone()
            overdue = db.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS total "
                "FROM domain_objects WHERE object_type = 'Invoice' AND status = 'overdue'"
            ).fetchone()
            actions = {
                r["action_key"]: {
                    "actionType": r["action_type"],
                    "severity": r["severity"],
                    "title": r["t"] if sanitized else self.hub.vault.decrypt_text(r["t"]),
                }
                for r in db.execute(
                    f"SELECT action_key, action_type, severity, {title_col} AS t FROM ontology_actions WHERE status = 'OPEN'"
                ).fetchall()
            }
            return {
                "unpaidCount": unpaid["cnt"],
                "unpaidAmount": round(unpaid["total"], 2),
                "overdueCount": overdue["cnt"],
                "overdueAmount": round(overdue["total"], 2),
                "openActionsCount": len(actions),
                "actions": actions,
            }

        sim_conn = sqlite3.connect(":memory:")
        sim_conn.row_factory = sqlite3.Row
        try:
            with self.hub.lock:
                self.hub.conn.backup(sim_conn)

            base_snap = snapshot_kpis(sim_conn)

            if abs(limit_delta_pct) > 1e-6:
                factor = max(0.0, 1.0 + limit_delta_pct / 100.0)
                sim_conn.execute(
                    "UPDATE domain_objects SET amount = ROUND(amount * ?, 2) "
                    "WHERE object_type = 'Contract' AND amount IS NOT NULL",
                    (factor,),
                )

            for idx, hp in enumerate(hypo_payments[:30]):
                inv_key = str(hp.get("invoice", "")).strip()
                amt = float(hp.get("amount", 0) or 0)
                if not inv_key or amt <= 0:
                    continue
                p_uuid = deterministic_uuid("Payment", f"sim-pay-{idx}-{inv_key}")
                inv_uuid = deterministic_uuid("Invoice", inv_key)
                sim_conn.execute(
                    """
                    INSERT OR REPLACE INTO domain_objects (
                        uuid, object_type, business_key, title, status, amount, currency,
                        raw_props_json, sanitized_props_json, updated_at
                    ) VALUES (?, 'Payment', ?, ?, 'completed', ?, ?, '{}', '{}', ?)
                    """,
                    (p_uuid, f"SIM-{idx}", f"Гипотетический платёж по {inv_key}", amt,
                     str(hp.get("currency", "RUB")), time.time()),
                )
                sim_conn.execute(
                    "INSERT OR IGNORE INTO domain_links (from_uuid, to_uuid, relation) VALUES (?, ?, 'SETTLES_INVOICE')",
                    (p_uuid, inv_uuid),
                )

            self._evaluate_rules_locked(conn=sim_conn, reference_date=sim_date)
            proj_snap = snapshot_kpis(sim_conn)
        finally:
            sim_conn.close()

        base_keys = set(base_snap.pop("actions").keys())
        proj_actions_map = proj_snap.pop("actions")
        proj_keys = set(proj_actions_map.keys())
        new_actions = [proj_actions_map[k] for k in sorted(proj_keys - base_keys)]

        result = {
            "referenceDate": sim_date,
            "dateShiftDays": shift_days,
            "contractLimitDeltaPct": limit_delta_pct,
            "baseline": base_snap,
            "projected": proj_snap,
            "delta": {
                "unpaidCount": proj_snap["unpaidCount"] - base_snap["unpaidCount"],
                "unpaidAmount": round(proj_snap["unpaidAmount"] - base_snap["unpaidAmount"], 2),
                "overdueCount": proj_snap["overdueCount"] - base_snap["overdueCount"],
                "overdueAmount": round(proj_snap["overdueAmount"] - base_snap["overdueAmount"], 2),
                "openActionsCount": proj_snap["openActionsCount"] - base_snap["openActionsCount"],
            },
            "newTriggeredActions": new_actions,
            "resolvedActionsCount": len(base_keys - proj_keys),
            "durationMs": round((time.perf_counter() - t0) * 1000, 2),
        }
        self.log_audit("ONTOLOGY_SIMULATION", f"shift={shift_days}d,limit={limit_delta_pct}%",
                       clearance="DECLASSIFIED" if sanitized else "CLASSIFIED")
        return result

    def aip_quantitative_summary(self, sanitized=True):
        """Compute exact SQL aggregates over Domain Objects and Actions so AIP never hallucinates totals."""
        res = self.execute_readonly_sql(
            "SELECT object_type, status, COUNT(*) AS cnt, COALESCE(ROUND(SUM(amount), 2), 0) AS total_amount, currency "
            "FROM domain_objects WHERE quality_status!='SUPERSEDED' GROUP BY object_type, status, currency ORDER BY object_type, cnt DESC",
            sanitized=sanitized, limit=50,
        )
        if not res["rows"]:
            return ""
        lines = [
            f"- {r[0]} [{r[1]}]: count={r[2]}, sum={r[3]} {r[4]}".rstrip()
            for r in res["rows"]
        ]
        return "Exact SQL Aggregations (domain_objects):\n" + "\n".join(lines)
