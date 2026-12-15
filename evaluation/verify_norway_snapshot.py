"""Audit one frozen BRREG/TED import or upgrade via a temporary SQLite backup.

Run on the Windows account that owns the vault. The snapshot must contain one
version per publication/company and no other documents. Only counts are printed.
"""

import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
from hub import KnowledgeHub


ROLES = {"MEDL": "BOARD_MEMBER", "VARA": "DEPUTY", "LEDE": "CHAIR",
         "DAGL": "MANAGER", "REVI": "AUDITOR", "REGN": "ACCOUNTANT"}


def company_edges(raw, key, vault):
    for group in (raw["roles"] or {}).get("rollegrupper", []):
        for role in group["roller"]:
            if role.get("fratraadt"):
                continue
            relation = ROLES[role["type"]["kode"]]
            if role.get("enhet"):
                target = "tax:" + role["enhet"]["organisasjonsnummer"]
            else:
                person = role["person"]
                name = " ".join(person["navn"].get(k) or "" for k in ("fornavn", "mellomnavn", "etternavn"))
                identity = " ".join(name.casefold().split()) + "|" + person["fodselsdato"]
                target = vault.blind_index("brreg-role:" + identity)
            yield key, relation, target


def notice_edges(text, key):
    for line in text.splitlines():
        label, _, value = line.partition(": ")
        relation = {"Oppdragsgiver": "BUYER", "Leverandør (vinner)": "WINNER"}.get(label)
        if not relation or not value or value == "Norsk offentlig oppdragsgiver":
            continue
        number = re.search(r"\(Org\.nr: (\d{9})\)$", value)
        normalized = " ".join(value.casefold().split()).encode()
        target = "tax:" + number[1] if number else "ted-name:" + hashlib.sha256(normalized).hexdigest()
        yield key, relation, target


def audit(hub, archive):
    db = hub.conn
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("SQLite integrity failure")
    expected, records, alerts = set(), set(), set()
    seen = set()
    for row in db.execute("""SELECT s.id, s.name, s.sha256, b.payload FROM sources s
                             LEFT JOIN source_blobs b ON b.source_id=s.id"""):
        sid, name, digest, payload = row
        if not re.fullmatch(r"(brreg-\d{9}|ted-nor-\d+-\d+)\.md", name) or name in seen:
            raise ValueError("Expected a single snapshot containing only connector files")
        seen.add(name)
        path = archive / name
        content = path.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(content).hexdigest() != digest or hub.vault.decrypt_blob(payload) != content:
            raise ValueError(f"Archive or encrypted blob mismatch for source {sid}")
        if name.startswith("brreg-"):
            raw = json.loads(path.with_suffix(".raw.json").read_text(encoding="utf-8"))
            public_id = raw["entity"]["organisasjonsnummer"]
            key = "tax:" + public_id
            edges = company_edges(raw, key, hub.vault)
            accounts = sorted(raw["accounts"], key=lambda a: a["regnskapsperiode"]["tilDato"], reverse=True)
            equity = [a["egenkapitalGjeld"]["egenkapital"]["sumEgenkapital"] for a in accounts]
            if raw["entity"].get("konkurs") or (equity and equity[0] < 0):
                alerts.add((sid, key))
        else:
            key = public_id = "TED-" + path.stem.removeprefix("ted-nor-")
            edges = notice_edges(content.decode(), key)
        records.add((sid, public_id, key))
        expected.update((sid, *edge) for edge in edges)
        hits = hub.search(public_id, sanitized=True, limit=10)
        if not any(hit["sourceId"] == sid for hit in hits):
            raise ValueError(f"Missing search result for source {sid}")

    def compare(label, query, reference):
        actual = set(map(tuple, db.execute(query)))
        if actual != reference:
            raise ValueError(f"{label}: missing {len(reference - actual)}, unexpected {len(actual - reference)}")

    if not expected:
        raise ValueError("No graph to verify")
    compare("records", """SELECT r.source_id,r.public_id,o.business_key FROM norway_records r
                          JOIN domain_objects o ON r.object_uuid=o.uuid""", records)
    for table in ("domain_links", "norway_link_history"):
        compare(table, f"""SELECT l.source_id,a.business_key,l.relation,b.business_key FROM {table} l
                           LEFT JOIN domain_objects a ON a.uuid=l.from_uuid
                           LEFT JOIN domain_objects b ON b.uuid=l.to_uuid""", expected)
    compare("alerts", """SELECT json_extract(a.payload_json,'$.sourceId'),o.business_key
                         FROM ontology_actions a LEFT JOIN domain_objects o ON o.uuid=a.target_uuid
                         WHERE a.action_type='NORWAY_REGISTRY_RISK' AND a.status='OPEN'""", alerts)
    counts = dict(db.execute("SELECT quality_status,COUNT(*) FROM domain_objects GROUP BY quality_status"))
    return {"verifiedSources": len(records), "verifiedEdges": len(expected), "verifiedAlerts": len(alerts),
            "relations": dict(Counter(edge[2] for edge in expected)), "objects": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        dest = Path(tmp) / "knowledge.db"
        uri = args.database.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(dest)) as dst:
            src.backup(dst)
        shutil.copyfile(str(args.database) + ".vault.json", str(dest) + ".vault.json")
        with closing(KnowledgeHub(dest)) as hub:
            result = audit(hub, args.archive)
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
