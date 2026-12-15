"""Local, encrypted, dated organization evidence. Never merge by name alone."""
from datetime import date
import json
import re
import unicodedata

import layout_modules as lm

FIELDS = {"name","address","postcode","city","lei","iban","client"}


def normalize(field,value):
    if not isinstance(value,str) or not 0<len(value.strip())<=512 or field not in FIELDS:
        raise ValueError("Проверьте поле организации.")
    text = unicodedata.normalize("NFKC",value).casefold().strip()
    if field=="iban":
        if not lm.valid_value("iban",text):
            raise ValueError("Неверная контрольная сумма IBAN.")
        text = re.sub(r"[\s-]+","",text)
    elif field=="lei":
        if not re.fullmatch("[a-z0-9]{20}",text):
            raise ValueError("Проверьте LEI.")
    elif field in ("name","address","city"):
        if field=="address":
            text = re.sub(r"\bave\b","avenue",text)
        text = " ".join(re.findall(r"\w+",text))
    if not text:
        raise ValueError("Пустое значение.")
    return text


def day(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
        raise ValueError("Нужна дата ГГГГ-ММ-ДД.")
    return date.fromisoformat(value).isoformat()


def brreg(row,observed=None):
    key = row["organisasjonsnummer"]
    base = dict(org=key,source="BRREG")
    history = []
    for event in row.get("historiskeNavn") or []:
        if event.get("navn") and event.get("tilDato"):
            start = (event.get("fraDato") or "")[:10]
            end = event["tilDato"][:10]
            if start and start>=end:
                continue
            history.append(dict(base,start=start,end=end,fields={"name":event["navn"]}))
    address = row.get("forretningsadresse") or {}
    fields = dict(address=" ".join(address.get("adresse") or []),
                  postcode=address.get("postnummer"),city=address.get("poststed"))
    stamp = observed or date.today().isoformat()
    history.append(dict(base,start=stamp,fields={"name":row["navn"],
                   **{k:v for k,v in fields.items() if v and v.strip()}}))
    return history


class Memory:
    def __init__(self,hub):
        self.hub = hub
        self.db = hub.conn
        self.crypto = hub.vault
        with hub.lock:
            self.db.execute("""CREATE TABLE IF NOT EXISTS org_history (
                event TEXT PRIMARY KEY, organization TEXT NOT NULL, feature TEXT NOT NULL,
                channel TEXT NOT NULL, since TEXT NOT NULL, until_date TEXT NOT NULL,
                payload TEXT NOT NULL)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS org_pending(
                id TEXT PRIMARY KEY, query TEXT NOT NULL, decision TEXT NOT NULL, state TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, changed INTEGER NOT NULL DEFAULT 0)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS org_interest(
                feature TEXT, request TEXT REFERENCES org_pending(id) ON DELETE CASCADE,
                PRIMARY KEY(feature,request))""")
            self.db.execute("CREATE INDEX IF NOT EXISTS org_lookup ON org_history(feature)")
            self.db.execute("CREATE INDEX IF NOT EXISTS org_versions ON org_history(organization,channel,since)")

    def idx(self,*args):
        return self.crypto.blind_index("org:v1:"+json.dumps(args,ensure_ascii=False))

    def save(self,rows):
        if not isinstance(rows,list) or not rows:
            raise ValueError("Нужен список подтверждённых записей.")
        with self.hub.lock,self.db:
            changed = set()
            count = self.write_locked(rows,changed)
            self.retry_locked(changed)
            return count

    def write_locked(self,rows,changed):
        """Called inside a transaction shared with link updates and the feed cursor."""
        count = 0
        for row in rows:
            if not isinstance(row,dict):
                raise ValueError("Некорректная запись.")
            org,source,fields = (row.get(k) for k in ("org","source","fields"))
            if (not isinstance(org,str) or not re.fullmatch(r"[0-9]{9}|local:[A-Za-z0-9_-]{1,64}",org)
                    or not isinstance(source,str) or not 1<=len(source.strip())<=180
                    or not isinstance(fields,dict) or not fields or set(fields)-FIELDS):
                raise ValueError("Нужны код организации, источник и подтверждённые поля.")
            start = day(row["start"]) if row.get("start") else ""
            end = day(row["end"]) if row.get("end") else ""
            if not (start or end) or (end and start>=end):
                raise ValueError("Неверный период действия.")
            for field,value in fields.items():
                norm = normalize(field,value)
                payload = dict(org=org,field=field,value=value,source=source,start=start,end=end)
                event = self.idx("event",org,source,field,value,start,end)
                cursor = self.db.execute("""INSERT INTO org_history VALUES (?,?,?,?,?,?,?)
                    ON CONFLICT(event) DO NOTHING""",
                    (event,self.idx("key",org),self.idx(field,norm),self.idx("stream",source,field),
                     start,end,self.crypto.encrypt_text(json.dumps(payload,ensure_ascii=False))))
                count += cursor.rowcount
                if cursor.rowcount:
                    changed.add(self.idx(field,norm))
                    # Dated searches can lose an old match when a later value takes effect.
                    if start:
                        changed.update(r[0] for r in self.db.execute(
                            "SELECT feature FROM org_history WHERE organization=? AND channel=? AND since<? AND until_date=''",
                            (self.idx("key",org),self.idx("stream",source,field),start)))
        return count

    def track(self,fields,asof=None):
        with self.hub.lock,self.db:
            result = self.resolve(fields,asof=asof)
            if result["status"]=="candidate" and not result["review"]:
                return result
            normalized = sorted((f,normalize(f,v)) for f,v in fields.items())
            key = self.idx("pending",normalized,asof or "")
            self._enqueue(key,dict(fields=fields,asof=asof),result,normalized)
            return result

    def _enqueue(self,key,query,result,features):
        self.db.execute("INSERT OR IGNORE INTO org_pending(id,query,decision,state) VALUES(?,?,?,?)",
            (key,self.crypto.encrypt_text(json.dumps(query)),self.crypto.encrypt_text(json.dumps(result)),
             result["status"]))
        self.db.executemany("INSERT OR IGNORE INTO org_interest VALUES(?,?)",
                            [(self.idx(f,v),key) for f,v in features])

    def track_pairs(self,pairs):
        # Keep only encrypted names and extracted evidence, never the PDF bytes.
        with self.hub.lock,self.db:
            for pair in pairs:
                parts = sorted(pair,key=lambda part:(part["label"],sorted(part["fields"].items())))
                features = [(f,normalize(f,v)) for part in parts for f,v in part["fields"].items()]
                key = self.idx("pdf-pair",json.dumps(parts,sort_keys=True))
                self._enqueue(key,dict(pair=parts),self.pair_decision(parts),features)

    def pair_decision(self,parts):
        left,right = [self.resolve(item["fields"]) for item in parts]
        if left.get("review") is False and right.get("review") is False and left["org"]==right["org"]:
            return dict(status="candidate",org=left["org"],review=True)
        return dict(status="ambiguous" if "ambiguous" in (left["status"],right["status"]) else "missing")

    def retry_locked(self,features):
        requests = set()
        for feature in features:
            requests.update(row[0] for row in self.db.execute(
                "SELECT request FROM org_interest WHERE feature=?",(feature,)))
        recovered = 0
        for key in requests:
            query,previous = self.db.execute("SELECT query,decision FROM org_pending WHERE id=?",(key,)).fetchone()
            old = json.loads(self.crypto.decrypt_text(previous))
            saved = json.loads(self.crypto.decrypt_text(query))
            result = self.pair_decision(saved["pair"]) if "pair" in saved else self.resolve(**saved)
            recovered += int(result["status"]=="candidate" and old.get("org")!=result["org"])
            self.db.execute("""UPDATE org_pending SET decision=?,state=?,attempts=attempts+1,
                changed=changed+? WHERE id=?""",(self.crypto.encrypt_text(json.dumps(result)),
                result["status"],int(result!=old),key))
        return dict(rechecked=len(requests),recovered=recovered)

    def pending(self,sanitized=True):
        with self.hub.lock:
            counts = dict(self.db.execute("SELECT state,count(*) FROM org_pending GROUP BY state"))
            entries = []
            for row in self.db.execute("SELECT * FROM org_pending ORDER BY changed DESC,rowid DESC LIMIT 50"):
                query = json.loads(self.crypto.decrypt_text(row["query"]))
                decision = json.loads(self.crypto.decrypt_text(row["decision"]))
                if "pair" in query:
                    label = " ↔ ".join(part["label"] for part in query["pair"])
                else:
                    label = " / ".join(v for f,v in query["fields"].items() if f not in ("client","iban"))
                entries.append(dict(id=row["id"],label=(("PDF · " if "pair" in query else "")+row["id"][5:15]) if sanitized or not label else label,
                    org=("" if not decision.get("org") else self.idx("key",decision["org"])[5:15]
                         if sanitized else decision["org"]),status=row["state"],attempts=row["attempts"],
                    changed=row["changed"],asof=query.get("asof")))
            return dict(counts=counts,entries=entries)

    def history(self,org):
        if not isinstance(org,str) or len(org)>80:
            raise ValueError("Проверьте номер организации.")
        with self.hub.lock:
            rows = self.db.execute("""SELECT payload,channel,until_date FROM org_history WHERE organization=?
                ORDER BY since DESC,until_date DESC,event""",(self.idx("key",org),))
            result = []
            newer = {}
            superseded = {}
            for payload,channel,until in rows:
                item = json.loads(self.crypto.decrypt_text(payload))
                item["end"] = until
                if item["field"] in ("client","iban"):
                    item["value"] = "••••"+(item["value"][-4:] if len(item["value"])>4 else "")
                if item["start"] and newer.get(channel)!=item["start"]:
                    superseded[channel] = newer.get(channel)
                    newer[channel] = item["start"]
                if not item["end"] and superseded.get(channel):
                    item["end"] = superseded[channel]
                result.append(item)
            return result

    def resolve(self,fields,*,asof=None,current=False):
        if not isinstance(fields,dict) or not fields or set(fields)-FIELDS:
            raise ValueError("Нужны признаки организации.")
        when = day(asof) if asof else date.today().isoformat() if current else None
        hits = {}
        with self.hub.lock:
            for field,value in fields.items():
                feature = self.idx(field,normalize(field,value))
                sql = "SELECT organization,payload FROM org_history e WHERE feature=?"
                args = [feature]
                if when:
                    sql += """ AND since!='' AND since<=? AND (until_date='' OR until_date>?)
                        AND (until_date!='' OR NOT EXISTS (SELECT 1 FROM org_history n
                        WHERE n.organization=e.organization AND n.channel=e.channel
                        AND n.since>e.since AND n.since<=?))"""
                    args += [when]*3
                for key,payload in self.db.execute(sql,args):
                    hits.setdefault(key,{}).setdefault(field,payload)
        strong = {"lei","iban","client"}
        if not hits:
            return dict(status="missing",candidates=0)
        ranked = sorted(hits.values(),key=lambda h:(len(strong.intersection(h)),"name" in h,
                        "address" in h,len(h)),reverse=True)
        best = ranked[0]
        # A conflicting identifier must not be overridden by a shared name or street.
        conflicts = any(f in fields and f not in best for f in strong)
        if conflicts or any(not set(other)<set(best) for other in ranked[1:]):
            return dict(status="ambiguous",candidates=len(hits))
        if not {"name","address","lei","iban","client"}.intersection(best):
            return dict(status="insufficient",candidates=len(hits))
        sample = json.loads(self.crypto.decrypt_text(next(iter(best.values()))))
        return dict(status="candidate",org=sample["org"],evidence=sorted(best),candidates=len(hits),
                    review=not ("name" in best and len(best)>1))
