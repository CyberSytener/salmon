"""Resolve missing public facts for queued records. Only public codes cross the network."""
# Only HTTP/JSON work goes to workers. SQLite and the vault remain on the planner thread.
from concurrent.futures import ThreadPoolExecutor
from resource_dispatch import LOAD, POOL


from http.client import HTTPException
from datetime import date
import json
import re
import time

from org_memory import brreg,normalize

LIMIT = 16
MAX_CODES = 300


def valid_org(value):
    return bool(re.fullmatch("[0-9]{9}",value) and int(value) and
                sum(int(c)*w for c,w in zip(value,(3,2,7,6,5,4,3,2,1)))%11==0)


def valid_lei(value):
    return bool(re.fullmatch("[A-Z0-9]{18}[0-9]{2}",value) and
                int("".join(str(int(c,36)) for c in value))%97==1)


def public_keys(mem,field,value):
    """Limit disclosure to registry IDs already attached to matching public facts."""
    key = mem.idx(field,normalize(field,value))
    channels = [mem.idx("stream",source,field) for source in ("BRREG","GLEIF")]
    rows = mem.db.execute("""SELECT payload FROM org_history WHERE feature=? AND channel IN (?,?)
                             GROUP BY organization LIMIT ?""",(key,*channels,LIMIT+1))
    keys = {json.loads(mem.crypto.decrypt_text(r[0]))["org"] for r in rows}
    return sorted(k for k in keys if valid_org(k))


def plan(mem,query):
    fields = query["fields"]
    asof = query.get("asof")
    result = mem.resolve(fields,asof=asof)
    evidence = set(result.get("evidence",[]))
    if "lei" in fields and "lei" not in evidence:
        lei = fields["lei"].strip().upper()
        if not valid_lei(lei):
            return "invalid-lei",[]
        if asof:
            return "dated",[]
        if mem.resolve({"lei":lei})["status"]!="missing":
            return "conflict",[]
        return "lei",[("GLEIF",lei,"lei",lei)]
    if {"client","iban"}.intersection(fields)-evidence:
        return "private",[]
    if "name" not in fields:
        return ("local" if "lei" in evidence else "need-name"),[]
    if "address" not in fields:
        return ("local" if not result.get("review",True) else "need-address"),[]
    if {"name","address"}<=evidence:
        return "local",[]
    # One known side anchors a lookup of the other. Never choose the first of many.
    names = public_keys(mem,"name",fields["name"])
    addresses = public_keys(mem,"address",fields["address"])
    if len(names)>LIMIT or len(addresses)>LIMIT:
        return "too-many",[]
    if set(names)&set(addresses):
        return "conflict",[]
    if names and addresses:
        return "conflict",[]
    if asof and (names or "address" not in evidence):
        return "dated",[]
    if not names and not addresses:
        return "need-lei",[]
    missing = "address" if names else "name"
    return missing,[("BRREG",k,missing,normalize(missing,fields[missing])) for k in names or addresses]


def retrieve(source,codes,request):
    from registry_sync import CARDS,LEIS,BATCH
    data = {}
    for i in range(0,len(codes),BATCH):
        batch = codes[i:i+BATCH]
        if source=="BRREG":
            payload = request(CARDS,dict(organisasjonsnummer=",".join(batch),size=len(batch)))
            records = payload.get("_embedded",{}).get("enheter",[])
            if not records and payload.get("page",{}).get("totalElements")!=0:
                raise ValueError("Некорректная страница BRREG.")
            for row in records:
                key = row["organisasjonsnummer"]
                if key not in batch or key in data:
                    raise ValueError("Неожиданная карточка BRREG.")
                data[key] = brreg(row) if row.get("navn") and not row.get("slettedato") else []
        else:
            params = {"filter[lei]":",".join(batch),"fields[lei-records]":"entity","page[size]":len(batch)}
            for row in request(LEIS,params)["data"]:
                key = row["id"]
                if key not in batch or key in data:
                    raise ValueError("Неожиданный LEI.")
                entity = row["attributes"]["entity"]
                org = re.sub(r"\s+","",entity.get("registeredAs") or "")
                if (valid_org(org) and entity.get("jurisdiction")=="NO" and entity.get("status")=="ACTIVE"
                        and (entity.get("registeredAt") or {}).get("id")=="RA000472"):
                    fields = {"lei":key,"name":(entity.get("legalName") or {}).get("name"),
                              "address":" ".join((entity.get("legalAddress") or {}).get("addressLines") or [])}
                    data[key] = [dict(org=org,source="GLEIF",start=date.today().isoformat(),fields=fields)]
    return data


# Expected exact matches per estimated kB, not a probability of identity.
# Cold-start estimates are smoothed with 20 virtual observations.
KB = {"BRREG":2.0,"GLEIF":1.25}
PRIOR = {("BRREG","name"):0.8, ("GLEIF","name"):0.25,
         ("BRREG","address"):0.85, ("GLEIF","address"):0.75,
         ("GLEIF","lei"):0.95}
MIN_YIELD = 0.06


def public_lei(mem,org):
    rows = mem.db.execute("""SELECT payload FROM org_history WHERE organization=?
        AND channel=? AND until_date='' ORDER BY since DESC LIMIT 2""",
        (mem.idx("key",org),mem.idx("stream","GLEIF","lei")))
    values = {json.loads(mem.crypto.decrypt_text(row[0]))["value"].strip().upper() for row in rows}
    if len(values)==1:
        lei = values.pop()
        if valid_lei(lei) and mem.resolve({"lei":lei},current=True).get("org")==org:
            return lei


def estimate(stats,source,field,stage):
    attempts,hits = stats.get((source,field,stage),(0,0))
    prior = PRIOR[source,field]
    if stage:
        # The two registries often repeat the same current legal name.
        prior *= 0.15 if field=="name" else 0.35
    # Bound the influence of old observations to allow recovery after a poor run.
    weight = min(attempts,80)
    return (20*prior+weight*hits/max(1,attempts))/(20+weight)/KB[source]


def options(mem,work,when,stats):
    routes = []
    for source,key,field,wanted in work:
        org = key if source=="BRREG" else None
        choices = [(source,key)]
        if org and not when:
            lei = public_lei(mem,org)
            if lei:
                choices.append(("GLEIF",lei))
        choices.sort(key=lambda item:estimate(stats,item[0],field,0),reverse=True)
        routes.append((org,field,wanted,choices))
    return routes


def matching(data,source,key,org,field,wanted,when):
    for fact in data.get(source,{}).get(key,[]):
        if org and fact["org"]!=org:
            continue
        if when and not (fact["start"] and fact["start"]<=when<fact.get("end","9999-12-31")):
            continue
        value = fact["fields"].get(field)
        if value and normalize(field,value)==normalize(field,wanted):
            yield dict(fact,fields={field:value})


def capacity(source,latency,load):
    # Avoid contending with interactive inference. Low-latency requests need no pool.
    cpu = load["cpu"]
    if cpu is None or cpu>=80 or latency<60:
        return 1
    if load["active"] and (load["modelMs"]>=400 or load["active"]>1):
        return 1
    if cpu>=55 or load["active"] or (load["recent"] and load["modelMs"]>=1000):
        return 2
    return 3 if source=="BRREG" and latency>=200 else 2


class Schedule:
    def __init__(self,db):
        self.history = {s:(ms,n) for s,ms,n in db.execute("SELECT * FROM org_latency")}
        self.waves = []

    def fetch(self,source,keys,get,allowed):
        from registry_sync import BATCH
        def one(batch):
            with POOL.slot("registry"):
                start = time.perf_counter()
                result = retrieve(source,batch,get)
            return result,1000*(time.perf_counter()-start)

        result = {}
        offset = 0
        while offset<len(keys):
            if not allowed():
                return None
            latency,n = self.history.get(source,(0,0))
            load = LOAD.snapshot()
            width = capacity(source,latency,load)
            batches = [keys[i:i+BATCH] for i in range(offset,min(len(keys),offset+width*BATCH),BATCH)]
            offset += len(batches)*BATCH
            self.waves.append(dict(source=source,workers=len(batches),latencyMs=round(latency),**load))
            if len(batches)==1:
                replies = [one(batches[0])]
            else:
                with ThreadPoolExecutor(max_workers=len(batches)) as pool:
                    replies = list(pool.map(one,batches))
            for rows,ms in replies:
                result.update(rows)
                latency = .75*latency+.25*ms if n else ms
                n+=1
            self.history[source] = (latency,n)
        return result

    def save(self,db):
        db.executemany("INSERT OR REPLACE INTO org_latency VALUES(?,?,?)",
                       [(s,ms,n) for s,(ms,n) in self.history.items()])


def search(jobs,stats,get,allowed,schedule):
    data = {"BRREG":{},"GLEIF":{}}
    codes = {s:set() for s in data}
    failed = set()
    evidence = {rid:[] for rid in jobs}
    pending = [(rid,route,when) for rid,(_,routes,when) in jobs.items() for route in routes]
    outcomes = {}
    stopped = set()
    errors = set()
    limited = set()
    counts = {"budget":0,"low":0,"satisfied":0,"fallback":0}
    for stage in (0,1):
        requests = {s:set() for s in data}
        checks = []
        remaining = MAX_CODES-sum(map(len,codes.values()))
        for rid,route,when in pending:
            org,field,wanted,choices = route
            source,key = choices[stage]
            # An outage provides no negative evidence.
            prior_failed = stage and choices[0][0] in failed
            score = estimate(stats,source,field,0 if prior_failed else stage)
            if score<MIN_YIELD and key not in codes[source] and key not in requests[source]:
                stopped.add(rid)
                counts["low"]+=1
                if prior_failed:
                    errors.add(rid)
                continue
            if key not in codes[source] and key not in requests[source]:
                if not remaining:
                    limited.add(rid)
                    counts["budget"]+=1
                    continue
                remaining-=1
            requests[source].add(key)
            checks.append((rid,route,when,source,key))
            counts["fallback"]+=stage
        for source,keys in requests.items():
            new = keys-codes[source]
            if not new or source in failed:
                continue
            if not allowed():
                return
            codes[source].update(new)
            try:
                rows = schedule.fetch(source,sorted(new),get,allowed)
                if rows is None:
                    return
                data[source].update(rows)
            except (HTTPException,OSError,ValueError,KeyError,TypeError,AttributeError):
                failed.add(source)
        pending = []
        for rid,route,when,source,key in checks:
            org,field,wanted,choices = route
            facts = list(matching(data,source,key,org,field,wanted,when))
            more = len(choices)>stage+1
            if source not in failed:
                bucket = (source,field,int(stage and choices[0][0] not in failed))
                outcomes.setdefault(bucket,{})[key,wanted,when] = bool(facts)
            if facts:
                evidence[rid].extend(facts)
                counts["satisfied"]+=int(more)
            elif more:
                pending.append((rid,route,when))
            elif source in failed or choices[0][0] in failed:
                errors.add(rid)
    return evidence,codes,sorted(failed),errors,stopped,limited,counts,outcomes


class Planner:
    def __init__(self,mem):
        self.mem = mem
        self.db = mem.db
        with mem.hub.lock,self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS org_probes(
                request TEXT PRIMARY KEY REFERENCES org_pending(id) ON DELETE CASCADE,
                reason TEXT NOT NULL, version INTEGER NOT NULL, due INTEGER NOT NULL)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS org_policy(
                id INTEGER PRIMARY KEY,enabled INTEGER DEFAULT 0,due INTEGER DEFAULT 0,last TEXT DEFAULT '{}')""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS org_latency(
                source TEXT PRIMARY KEY,ms REAL NOT NULL,samples INTEGER NOT NULL)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS org_yield(
                source TEXT,field TEXT,stage INTEGER,attempts INTEGER,hits INTEGER,
                PRIMARY KEY(source,field,stage))""")
            self.db.execute("INSERT OR IGNORE INTO org_policy(id) VALUES(1)")

    def stats(self):
        return {(s,f,i):(n,h) for s,f,i,n,h in self.db.execute("SELECT * FROM org_yield")}

    def enable(self,flag):
        if flag:
            self.mem.hub.rbac.check_external_egress("org_evidence", "https://data.brreg.no")
        with self.mem.hub.lock,self.db:
            self.db.execute("UPDATE org_policy SET enabled=?,due=0 WHERE id=1",(int(flag),))

    def state(self):
        with self.mem.hub.lock:
            row = self.db.execute("SELECT * FROM org_policy WHERE id=1").fetchone()
            return dict(enabled=bool(row["enabled"]),last=json.loads(row["last"]))

    def describe(self,row):
        query = json.loads(self.mem.crypto.decrypt_text(row["query"]))
        parts = query.get("pair",[query])
        reasons,jobs = [],[]
        for part in parts:
            reason,work = plan(self.mem,part)
            reasons.append(reason)
            jobs.extend(work)
        return sorted(set(reasons)),jobs

    def annotate(self,entries):
        with self.mem.hub.lock:
            stats = self.stats()
            for item in entries:
                row = self.db.execute("SELECT * FROM org_pending WHERE id=?",(item["id"],)).fetchone()
                if row:
                    item["needs"],work = self.describe(row)
                    routes = options(self.mem,work,item.get("asof"),stats)
                    item["ranking"] = sorted({(s,round(estimate(stats,s,f,0),3))
                                              for _,f,_,choices in routes for s,_ in choices},
                                             key=lambda x:-x[1])
                    probe = self.db.execute("SELECT * FROM org_probes WHERE request=?",(row["id"],)).fetchone()
                    if probe and probe["version"]==row["attempts"] and probe["due"]>time.time():
                        item["checked"] = probe["reason"]

    def run(self,manual=False,request=None):
        if manual and request is None:
            self.mem.hub.rbac.check_external_egress("org_evidence", "https://data.brreg.no")
        elif request is None and self.mem.hub.rbac.get_egress_mode() == "LOCAL_ONLY":
            return
        from registry_sync import request as get
        mem = self.mem
        now = int(time.time())
        with mem.hub.lock:
            policy = self.db.execute("SELECT * FROM org_policy WHERE id=1").fetchone()
            if mem.crypto.is_locked or (not manual and (not policy["enabled"] or policy["due"]>now)):
                return
            queue = self.db.execute("""SELECT q.* FROM org_pending q LEFT JOIN org_probes p ON q.id=p.request
                WHERE p.request IS NULL OR p.due<=? OR p.version!=q.attempts
                ORDER BY q.rowid LIMIT 250""",(now,)).fetchall()
            stats = self.stats()
            schedule = Schedule(self.db)
            reserved = set()
            jobs = {}
            for row in queue:
                _,work = self.describe(row)
                when = json.loads(mem.crypto.decrypt_text(row["query"])).get("asof")
                routes = options(mem,work,when,stats)
                required = {choices[0] for *_,choices in routes}
                if len(reserved|required)>MAX_CODES:
                    break
                reserved.update(required)
                jobs[row["id"]] = (row["attempts"],routes,when)

        def allowed():
            return not mem.crypto.is_locked and (manual or (
                not mem.hub._watch_stop.is_set() and self.state()["enabled"]))

        response = search(jobs,stats,request or get,allowed,schedule)
        if response is None:
            return
        evidence,codes,failed,errors,stopped,limited,counts,outcomes = response
        with mem.hub.lock,self.db:
            if mem.crypto.is_locked or (not manual and (mem.hub._watch_stop.is_set() or not self.state()["enabled"])):
                return
            changes = set()
            delta = {}
            probes = {}
            for rid,(version,work,when) in jobs.items():
                current = self.db.execute("SELECT attempts FROM org_pending WHERE id=?",(rid,)).fetchone()
                if not current or current[0]!=version:
                    continue
                reason = "unavailable" if work else "local"
                if rid in errors:
                    probes[rid] = ("failed",now+900)
                    continue
                if rid in limited:
                    probes[rid] = ("budget",now+900)
                    continue
                if rid in stopped:
                    reason = "low"
                for fact in evidence[rid]:
                    reason = "verified"
                    field,value = next(iter(fact["fields"].items()))
                    feature = mem.idx(field,normalize(field,value))
                    if not fact.get("end") and self.db.execute("""SELECT 1 FROM org_history h WHERE
                            organization=? AND feature=? AND channel=? AND until_date='' AND NOT EXISTS
                            (SELECT 1 FROM org_history n WHERE n.organization=h.organization
                             AND n.channel=h.channel AND n.since>h.since) LIMIT 1""",
                            (mem.idx("key",fact["org"]),feature,mem.idx("stream",fact["source"],field))).fetchone():
                        continue
                    delta[(fact["org"],fact["source"],field,value,fact["start"],fact.get("end"))] = fact
                probes[rid] = (reason,now+86400)
            for bucket,results in outcomes.items():
                self.db.execute("""INSERT INTO org_yield VALUES(?,?,?,?,?)
                    ON CONFLICT(source,field,stage) DO UPDATE SET attempts=attempts+excluded.attempts,
                    hits=hits+excluded.hits""",(*bucket,len(results),sum(results.values())))
            schedule.save(self.db)
            added = mem.write_locked(list(delta.values()),changes)
            result = dict(at=now,planned=len(probes),codes={k:len(v) for k,v in codes.items()},
                          waves=schedule.waves,utility=counts,failed=failed,added=added,**mem.retry_locked(changes))
            for rid,(reason,due) in probes.items():
                self.db.execute("""INSERT OR REPLACE INTO org_probes(request,reason,version,due)
                    SELECT id,?,attempts,? FROM org_pending WHERE id=?""",(reason,due,rid))
            delay = 30 if len(jobs)<len(queue) or len(queue)==250 else 900
            if probes or manual:
                self.db.execute("UPDATE org_policy SET due=?,last=? WHERE id=1",(now+delay,json.dumps(result)))
            else:
                self.db.execute("UPDATE org_policy SET due=? WHERE id=1",(now+delay,))
            return result
