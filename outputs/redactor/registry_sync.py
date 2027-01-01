"""Incremental BRREG feed plus rotating GLEIF refresh. No private query terms leave the vault."""
from datetime import date, datetime, timedelta, timezone
import json
import re
from threading import Lock
import time
from urllib.parse import urlencode

from org_memory import Memory, brreg, normalize

FEED = "https://data.brreg.no/enhetsregisteret/api/oppdateringer/enheter"
CARDS = "https://data.brreg.no/enhetsregisteret/api/enheter"
LEIS = "https://api.gleif.org/api/v1/lei-records"
BATCH = 50


def request(url,params):
    from norway_open_data import _http_json
    return _http_json(url+"?"+urlencode(params),timeout=15)


def scheduled_request(url,params):
    from resource_dispatch import POOL
    with POOL.slot("registry"):
        return request(url,params)


def fetch_cards(keys):
    cards = {}
    for start in range(0,len(keys),BATCH):
        batch = keys[start:start+BATCH]
        body = scheduled_request(CARDS,dict(organisasjonsnummer=",".join(batch),size=len(batch)))
        for row in body.get("_embedded",{}).get("enheter",[]):
            key = row["organisasjonsnummer"]
            if key not in batch or not row.get("navn"):
                raise ValueError("Неполная карточка BRREG.")
            cards[key] = row
        if not set(batch)<=cards.keys():
            raise ValueError("BRREG вернул не все карточки.")
    return cards


def fetch_gleif(mapping):
    if not mapping:
        return []
    page = scheduled_request(LEIS,{"filter[lei]":",".join(mapping),"page[size]":len(mapping)})
    if {row["id"] for row in page["data"]} != set(mapping):
        raise ValueError("Неполный ответ GLEIF.")
    result = []
    for row in page["data"]:
        entity = row["attributes"]["entity"]
        number = re.sub(r"\s+","",entity.get("registeredAs") or "")
        if (mapping.get(row["id"])!=number or (entity.get("registeredAt") or {}).get("id")!="RA000472"
                or entity.get("jurisdiction")!="NO" or entity.get("status")!="ACTIVE"):
            continue
        address = entity.get("legalAddress") or {}
        fields = dict(name=entity["legalName"]["name"],address=" ".join(address.get("addressLines") or []),
                      postcode=address.get("postalCode"),city=address.get("city"))
        result.append(dict(org=number,source="GLEIF",start=date.today().isoformat(),
                           fields={k:v for k,v in fields.items() if v and v.strip()}))
    return result


class RegistrySync:
    def __init__(self,hub):
        from evidence import Planner
        self.mem = Memory(hub)
        self.planner = Planner(self.mem)
        self.hub = hub
        self.db = hub.conn
        self.busy = Lock()
        with hub.lock,self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS registry_sync(
                source TEXT PRIMARY KEY,enabled INTEGER DEFAULT 0,position INTEGER DEFAULT 0,
                due INTEGER DEFAULT 0,result TEXT DEFAULT '{}')""")
            self.db.executemany("INSERT OR IGNORE INTO registry_sync(source) VALUES(?)",[("BRREG",),("GLEIF",)])
            self.db.execute("CREATE INDEX IF NOT EXISTS org_stream ON org_history(channel)")

    def status(self):
        with self.hub.lock:
            return {r["source"]:dict(enabled=bool(r["enabled"]),cursor=r["position"],
                    last=json.loads(r["result"])) for r in self.db.execute("SELECT * FROM registry_sync")}

    def enable(self,flag):
        if type(flag)!=bool:
            raise ValueError("Выберите режим синхронизации.")
        if flag:
            self.hub.rbac.check_external_egress("registry_sync", FEED)
        with self.hub.lock,self.db:
            self.db.execute("UPDATE registry_sync SET enabled=?,due=0",(flag,))

    def prepare(self,source,position):
        m = self.mem
        if source=="GLEIF":
            with self.hub.lock:
                channel = m.idx("stream","GLEIF","lei")
                rows = self.db.execute("""SELECT rowid,payload FROM org_history
                    WHERE channel=? AND rowid>? AND until_date='' ORDER BY rowid LIMIT ?""",
                    (channel,position,BATCH+1)).fetchall()
                mapping = {}
                for _,payload in rows[:BATCH]:
                    item = json.loads(m.crypto.decrypt_text(payload))
                    if re.fullmatch("[0-9]{9}",item["org"]):
                        mapping[item["value"].upper()] = item["org"]
            values = fetch_gleif(mapping)
            return values,{},rows[BATCH-1][0] if len(rows)>BATCH else 0,len(mapping)
        params = dict(size=1000,sort="id,ASC")
        if position:
            params["oppdateringsid"] = position+1
        else:
            params["dato"] = (datetime.now(timezone.utc)-timedelta(days=7)).strftime("%Y-%m-%dT00:00:00.000Z")
        response = scheduled_request(FEED,params)
        events = response.get("_embedded",{}).get("oppdaterteEnheter",[])
        if not events and response.get("page",{}).get("totalElements")!=0:
            raise ValueError("Нет корректной страницы BRREG.")
        with self.hub.lock:
            tracked = {}
            for event in events:
                key = event["organisasjonsnummer"]
                if not re.fullmatch("[0-9]{9}",key) or int(event["oppdateringsid"])<=position:
                    raise ValueError("Неверная последовательность BRREG.")
                position = int(event["oppdateringsid"])
                if self.db.execute("SELECT 1 FROM org_history WHERE organization=? LIMIT 1",
                                   (m.idx("key",key),)).fetchone():
                    tracked[key] = event
        stops = {k:v for k,v in tracked.items() if v["endringstype"] in ("Sletting","Fjernet")}
        cards = fetch_cards(sorted(set(tracked)-set(stops)))
        return [r for card in cards.values() for r in brreg(card)],stops,position,len(events)

    def apply(self,source,rows,stops,position,scanned):
        """Commit version changes, reconsiderations and cursor as one unit."""
        m = self.mem
        changed = set()
        with self.hub.lock,self.db:
            delta = []
            for row in rows:
                if row.get("end"):
                    delta.append(row)
                    continue
                key = m.idx("key",row["org"])
                fields = {}
                for field in ("name","address","city","postcode"):
                    channel = m.idx("stream",source,field)
                    prev = self.db.execute("""SELECT feature,since,event FROM org_history
                        WHERE organization=? AND channel=? AND until_date='' ORDER BY since DESC,rowid DESC LIMIT 1""",
                        (key,channel)).fetchone()
                    value = row["fields"].get(field)
                    if prev:
                        if prev["since"]>row["start"] or (value and prev["feature"]==m.idx(field,normalize(field,value))):
                            continue
                        self.db.execute("UPDATE org_history SET until_date=? WHERE event=?",
                                        (row["start"],prev["event"]))
                        changed.add(prev["feature"])
                    if value:
                        event = m.idx("event",row["org"],source,field,value,row["start"],"")
                        if self.db.execute("UPDATE org_history SET until_date='' WHERE event=? AND until_date!=''",
                                           (event,)).rowcount:
                            changed.add(m.idx(field,normalize(field,value)))
                        else:
                            fields[field] = value
                if fields:
                    delta.append(dict(row,fields=fields))
            for org,event in stops.items():
                key = m.idx("key",org)
                for field in ("name","address","city","postcode"):
                    channel = m.idx("stream",source,field)
                    changed.update(r[0] for r in self.db.execute(
                        "SELECT feature FROM org_history WHERE organization=? AND channel=?",(key,channel)))
                    if event["endringstype"]=="Fjernet":
                        self.db.execute("DELETE FROM org_history WHERE organization=? AND channel=?",(key,channel))
                    else:
                        self.db.execute("""UPDATE org_history SET until_date=? WHERE organization=?
                            AND channel=? AND until_date=''""",(event["dato"][:10],key,channel))
            added = m.write_locked(delta,changed)
            result = dict(scanned=scanned,added=added,stopped=len(stops),at=int(time.time()),
                          **m.retry_locked(changed))
            delay = 30 if source=="BRREG" and scanned==1000 else 900
            self.db.execute("UPDATE registry_sync SET position=?,due=?,result=? WHERE source=?",
                            (position,int(time.time())+delay,json.dumps(result),source))
            return result

    def complete(self):
        if not self.busy.acquire(False):
            raise ValueError("Уже выполняется запрос к реестрам.")
        try:
            return self.planner.run(manual=True)
        finally:
            self.busy.release()

    def run(self,manual=False):
        if manual:
            self.hub.rbac.check_external_egress("registry_sync", FEED)
        elif self.hub.rbac.get_egress_mode() == "LOCAL_ONLY":
            return self.status()
        if not self.busy.acquire(False):
            return self.status()
        try:
            for source in ("BRREG","GLEIF"):
                with self.hub.lock:
                    row = self.db.execute("SELECT * FROM registry_sync WHERE source=?",(source,)).fetchone()
                    if not manual and self.hub._watch_stop.is_set():
                        break
                    if self.mem.crypto.is_locked or (not manual and (not row["enabled"] or row["due"]>time.time())):
                        continue
                try:
                    batch = self.prepare(source,row["position"])
                    if not manual and self.hub._watch_stop.is_set():
                        break
                    with self.hub.lock:
                        if not manual and not self.status()[source]["enabled"]:
                            continue
                        if not self.mem.crypto.is_locked:
                            self.apply(source,*batch)
                except Exception as exc:
                    if not manual and self.hub._watch_stop.is_set():
                        break
                    with self.hub.lock,self.db:
                        self.db.execute("UPDATE registry_sync SET due=?,result=? WHERE source=?",
                            (int(time.time())+900,json.dumps(dict(error=type(exc).__name__,at=int(time.time()))),source))
            if not manual and not self.hub._watch_stop.is_set():
                self.planner.run()
            return {} if not manual and self.hub._watch_stop.is_set() else self.status()
        finally:
            self.busy.release()
