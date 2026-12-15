"""Materialize the structured Norwegian connector records, including archived Markdown."""
import hashlib
import re
import time

BRREG_FILE = re.compile(r"brreg-([0-9]{9})\.md", re.I)
TED_FILE = re.compile(r"ted-nor-([0-9]+-[0-9]+)\.md", re.I)
ROLE_ORG = re.compile(r"^([^:\n]+): (.+?) \(Org\.nr: (\d{9})\)$", re.M)
PERSON = re.compile(r"^([^:\n]+): (.+?) \(født (\d{4}-\d\d-\d\d)\)$", re.M)
EQUITY = re.compile(r"^Sum egenkapital \((\d{4})\): (-?\d+(?:\.\d+)?) ([A-Z]{3})$", re.M)
RULE_NAME = "NO_BRREG_FINANCIAL_RISK"
RULE_SQL = """
SELECT o.uuid, 'BRREG · ' || o.title ||
    CASE WHEN r.bankrupt THEN ' · банкротство'
         ELSE ' · отрицательный капитал за ' || a.year END AS message,
    CASE WHEN r.bankrupt THEN r.source_id ELSE a.source_id END AS source_id, a.year
FROM norway_records r JOIN domain_objects o ON o.uuid = r.object_uuid
LEFT JOIN norway_records a ON a.source_id = (
    SELECT n.source_id FROM norway_records n
    WHERE n.object_uuid = r.object_uuid AND n.year IS NOT NULL
    ORDER BY n.year DESC, n.source_id DESC LIMIT 1
)
WHERE r.registry = 'BRREG' AND (r.bankrupt OR a.equity < 0)
AND r.source_id = (
    SELECT n.source_id FROM norway_records n
    WHERE n.object_uuid = r.object_uuid AND n.registry = 'BRREG'
    ORDER BY n.source_id DESC LIMIT 1
)
""".strip()


def init_schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS norway_records (
            source_id INTEGER PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
            registry TEXT NOT NULL, public_id TEXT NOT NULL, object_uuid TEXT NOT NULL,
            year INTEGER, equity REAL, bankrupt INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS norway_link_history (
            source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            from_uuid TEXT NOT NULL,
            to_uuid TEXT NOT NULL,
            relation TEXT NOT NULL,
            PRIMARY KEY(source_id,from_uuid,to_uuid,relation)
        );
        CREATE INDEX IF NOT EXISTS idx_norway_public ON norway_records(public_id, source_id);
        CREATE INDEX IF NOT EXISTS idx_norway_object ON norway_records(object_uuid, source_id);
        CREATE INDEX IF NOT EXISTS idx_norway_history_from ON norway_link_history(from_uuid);
        CREATE INDEX IF NOT EXISTS idx_norway_history_to ON norway_link_history(to_uuid);
        CREATE INDEX IF NOT EXISTS idx_links_from ON domain_links(from_uuid);
        CREATE INDEX IF NOT EXISTS idx_links_to ON domain_links(to_uuid);
    """)


def register_rule(db):
    # Upgrade only the connector's legacy expression. Preserve manual edits and disabled rules.
    db.execute("""
        INSERT INTO custom_rules(name,action_type,severity,sql_query,enabled,created_at)
        VALUES (?, 'NORWAY_REGISTRY_RISK', 'HIGH', ?, 1, ?)
        ON CONFLICT(name) DO UPDATE SET sql_query=excluded.sql_query
        WHERE custom_rules.action_type='NORWAY_REGISTRY_RISK'
          AND instr(custom_rules.sql_query, 'sanitized_props_json LIKE ''%konkurs%''') > 0
    """, (RULE_NAME, RULE_SQL, time.time()))


def retire_legacy_objects(db):
    """Keep the old parse for audit. Never retire shared or reviewed objects."""
    db.execute("""
        UPDATE domain_objects AS o SET quality_status='SUPERSEDED'
        WHERE o.quality_status='AUTO' AND o.quality_note=''
          AND ((o.object_type='Counterparty' AND o.business_key LIKE 'name:%')
            OR (o.object_type='Obligation' AND o.business_key LIKE 'contract:TED-%'))
          AND EXISTS (SELECT 1 FROM domain_object_sources ds WHERE ds.object_uuid=o.uuid)
          AND NOT EXISTS (SELECT 1 FROM domain_object_sources ds
                          LEFT JOIN norway_records n ON ds.source_id=n.source_id
                          WHERE ds.object_uuid=o.uuid AND n.source_id IS NULL)
          AND NOT EXISTS (SELECT 1 FROM domain_links WHERE from_uuid=o.uuid OR to_uuid=o.uuid)
          AND NOT EXISTS (SELECT 1 FROM norway_link_history WHERE to_uuid=o.uuid)
    """)
    db.execute("""
        UPDATE ontology_actions SET status='DISMISSED'
        WHERE status='OPEN' AND action_type='RESOLVE_MDM_DUPLICATE'
          AND EXISTS (SELECT 1 FROM domain_objects o
                      WHERE (o.quality_status='SUPERSEDED' OR
                             o.uuid IN (SELECT object_uuid FROM norway_records))
                        AND instr(ontology_actions.action_key, o.uuid)>0)
    """)


def parse_record(filename, text):
    lei=re.fullmatch(r"gleif-([A-Z0-9]{18}[0-9]{2})[.]md",filename)
    if lei:
        title=re.search(r"^# LEI: (.+)$",text,re.M)
        if (title and re.search(r"^LEI: "+lei[1]+"$",text,re.M)
                and re.search(r"^Registered as: [0-9]{9}$",text,re.M)):
            return "GLEIF",lei[1],title[1].strip()
        return None
    municipality=re.fullmatch(r"kartverket-([0-9]{4})[.]md",filename)
    if municipality:
        title=re.search(r"^# Kommune: (.+)$",text,re.M)
        if title and re.search(r"^Kommunenummer: "+municipality[1]+"$",text,re.M):
            return "KART","NO-"+municipality[1],title[1].strip()
        return None
    unit = re.fullmatch(r"brreg-unit-([0-9]{9})\.md",filename)
    if unit:
        title = re.search(r"^# Underenhet: (.+)$", text, re.M)
        parent = re.search(r"^Overordnet enhet: ([0-9]{9})$", text, re.M)
        if title and parent and parent[1]!=unit[1] and re.search(r"^Organisasjonsnummer: "+unit[1]+"$",text,re.M):
            return "BRREG_UNIT",unit[1],title[1].strip()
        return None
    company = BRREG_FILE.fullmatch(filename)
    if company:
        title = re.search(r"^# Foretaksprofil: (.+)$", text, re.M)
        if title and re.search(r"^Organisasjonsnummer: " + company[1] + "$", text, re.M):
            return "BRREG", company[1], title[1].strip()
    tender = TED_FILE.fullmatch(filename)
    if tender and text.startswith("# Offentlig anbud / kontrakt:"):
        number = re.search(r"^Avtale nr\.\s*:?\s*(TED-\d+-\d+)$", text, re.M)
        if number and number[1] == "TED-" + tender[1]:
            return "TED", number[1], text.splitlines()[0].split(":", 1)[1].strip()
    return None


def materialize(engine, src, text, record, replacements, build_id):
    db = engine.hub.conn
    registry, key, title = record
    sid = src["id"]
    objects = []

    def upsert(kind, obj_key, label, *, reference=False, **fields):
        # A citation or a replay must not rewrite a more authoritative card, or its redactions.
        if reference or not current:
            existing = db.execute("SELECT uuid FROM domain_objects WHERE object_type=? AND business_key=?",
                                  (kind, obj_key)).fetchone()
            if existing:
                uid = existing[0]
                engine._record_object_source(uid, sid, build_id)
                objects.append(uid)
                return uid
        uid = engine._upsert_domain_object(kind, obj_key, label, replacements=replacements,
                                           source_id=sid, build_id=build_id, **fields)
        objects.append(uid)
        return uid

    def link(target, relation):
        if primary == target:
            return
        db.execute("INSERT OR IGNORE INTO norway_link_history VALUES (?,?,?,?)",
                   (sid, primary, target, relation))
        if current:
            engine._link_objects(primary, target, relation, sid)

    # Snapshot order is local ingestion order. Replaying an older source cannot replace newer links.
    previous = db.execute("SELECT source_id FROM norway_records WHERE public_id=? "
                          "ORDER BY source_id DESC LIMIT 1", (key,)).fetchone()
    current = not previous or sid >= previous[0]
    if current and previous:
        db.execute("DELETE FROM domain_links WHERE source_id=? AND EXISTS ("
                   "SELECT 1 FROM norway_link_history h WHERE h.source_id=domain_links.source_id "
                   "AND h.from_uuid=domain_links.from_uuid AND h.to_uuid=domain_links.to_uuid "
                   "AND h.relation=domain_links.relation)", (previous[0],))
    year = equity = None
    bankrupt = False
    if registry=="GLEIF":
        number=re.search(r"^Registered as: ([0-9]{9})$",text,re.M)[1]
        primary=upsert("LegalEntityIdentifier",key,title,props={"lei":key,"orgnr":number})
        target=db.execute("SELECT object_uuid FROM norway_records WHERE registry='BRREG' AND public_id=? ORDER BY source_id DESC LIMIT 1",(number,)).fetchone()
        if target:
            link(target[0],"IDENTIFIES")
    elif registry=="KART":
        primary=upsert("Municipality",key,title,props={"municipalityCode":key[3:]})
    elif registry == "BRREG_UNIT":
        parent = re.search(r"^Overordnet enhet: ([0-9]{9})$",text,re.M)[1]
        primary = upsert("LocalUnit","unit:"+key,title,props={"orgnr":key,"parent":parent})
        secondary = upsert("Counterparty","tax:"+parent,"Org.nr "+parent,reference=True,props={"taxIds":[parent]})
        link(secondary,"UNIT_OF")
        area=re.search(r"^Kommunenummer: ([0-9]{4})$",text,re.M)
        if area:
            place=db.execute("SELECT object_uuid FROM norway_records WHERE registry='KART' AND public_id=? ORDER BY source_id DESC LIMIT 1",("NO-"+area[1],)).fetchone()
            if place:
                link(place[0],"LOCATED_IN")
    elif registry == "BRREG":
        register_rule(db)
        bankrupt = bool(re.search(r"^Konkurs: JA$", text, re.M))
        history = {int(y): (float(value), currency) for y, value, currency in EQUITY.findall(text)}
        if history:
            year = max(history)
            equity = history[year][0]
        props = {"name": title, "taxIds": [key], "bankrupt": bankrupt,
                 "equityHistory": {str(y): {"amount": v, "currency": cur} for y, (v, cur) in history.items()}}
        primary = upsert("Counterparty", "tax:" + key, title, props=props if current else {})
        roles = text.partition("## Roller og ledelse")[2].split("## Offentlig årsregnskap")[0]
        for role, name, org in ROLE_ORG.findall(roles):
            secondary = upsert("Counterparty", "tax:" + org, name, reference=True, props={"taxIds": [org]})
            relation = {"Revisor": "AUDITOR", "Regnskapsfører": "ACCOUNTANT"}.get(role, "REGISTERED_ORG")
            link(secondary, relation)
        for role, name, born in PERSON.findall(roles):
            # A registry name and DOB give a candidate identity, never a national identifier.
            identity = engine.hub.vault.blind_index("brreg-role:" + " ".join(name.casefold().split()) + "|" + born)
            person = upsert("Person", identity, "Участник BRREG " + identity[-10:])
            relation = {"Daglig leder": "MANAGER", "Styrets leder": "CHAIR",
                        "Styremedlem": "BOARD_MEMBER", "Varamedlem": "DEPUTY"}.get(role, "REGISTERED_PERSON")
            link(person, relation)
    else:
        notice_type = re.search(r"^Type: (COMPETITION|RESULT)\b", text, re.M)
        status = notice_type[1].lower() if notice_type else "notice"
        total = re.search(r"^Total: (\d+(?:\.\d+)?) ([A-Z]{3})$", text, re.M)
        published = re.search(r"^Publiseringsdato: (\d{4}-\d\d-\d\d)", text, re.M)
        primary = upsert("Contract", key, title or key, status=status,
                         amount=float(total[1]) if total else None, currency=total[2] if total else "",
                         ref_date=published[1] if published else None,
                         props={"contractNo": key, "source": src["name"], "noticeType": status})
        for label, relation in (("Oppdragsgiver", "BUYER"), ("Leverandør (vinner)", "WINNER")):
            for name in re.findall("^" + re.escape(label) + r": (.+)$", text, re.M):
                name = name.strip()
                if not name or name == "Norsk offentlig oppdragsgiver":
                    continue
                # Keep composite labels intact. A comma may be part of an agency's official name.
                org = re.fullmatch(r"(.+?) \(Org\.nr: (\d{9})\)", name)
                if org:
                    name, number = org.groups()
                    unit=db.execute("SELECT object_uuid FROM norway_records WHERE registry='BRREG_UNIT' AND public_id=? ORDER BY source_id DESC LIMIT 1",(number,)).fetchone()
                    if unit:
                        link(unit[0],relation)
                        continue
                    party_key = "tax:" + number
                else:
                    normalized = " ".join(name.casefold().split())
                    party_key = "ted-name:" + hashlib.sha256(normalized.encode()).hexdigest()
                party = upsert("Counterparty", party_key, name, reference=True)
                link(party, relation)

    db.execute("""
        INSERT OR REPLACE INTO norway_records(source_id,registry,public_id,object_uuid,year,equity,bankrupt)
        VALUES (?,?,?,?,?,?,?)
    """, (sid, registry, key, primary, year, equity, bankrupt))
    return objects
