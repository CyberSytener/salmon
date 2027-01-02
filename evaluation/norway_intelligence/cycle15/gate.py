"""Bounded domestic commercial chart, explicit account mapping, calendar 2026/2027."""
import csv
import json
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path
from decimal import Decimal

from prepare import ROOT, DIGEST
OLD = ROOT.parent / "cycle14"
sys.path.insert(0, str(OLD))
import evidence_adapter as adapter
from extract import absolute, sha
from validation import E, NS, need, parse, Hold, CACHE

SHAPES = json.loads((OLD/"shapes.json").read_bytes())
LIST_NAME = "naeringsspesifikasjon.csv"

@lru_cache(None)
def assets():
    locks = json.loads((OLD/"group-assets.json").read_bytes())
    raw = (CACHE/LIST_NAME).read_bytes()
    need(sha(raw)==locks[LIST_NAME][1], "commercial list integrity")
    pairs = {}
    for i,row in enumerate(csv.DictReader(raw.decode("utf-8-sig").splitlines(),delimiter=";"),2):
        key = row["GroupingCategory"],row["GroupingCode"]
        pairs.setdefault(key,i)
    schemas = {}
    for version,path,digest in (("1.40", ROOT/".cache/v140.xsd", DIGEST),
                                ("1.30", CACHE/"saft.xsd", json.loads((OLD/"assets.json").read_bytes())["saft.xsd"][1])):
        data = path.read_bytes()
        need(sha(data)==digest,"schema integrity")
        schemas[version] = E.XMLSchema(parse(data))
    return schemas,pairs,sha(raw)

def frozen(folder):
    # Only the workspace allowlist root changes. The historical validator and solver are untouched.
    previous = adapter.ROOT
    try:
        adapter.ROOT = folder.parent.parent
        return adapter.predict(folder,"xml",SHAPES)
    finally:
        adapter.ROOT = previous

def inspect(folder,log):
    schemas,pairs,list_hash = assets()
    scope = json.loads((folder/"scope.json").read_bytes())
    for path in sorted(folder.glob("*.xml")):
        data = path.read_bytes()
        root = parse(data)
        checks = log[path.name] = dict(sha256=sha(data),xsd=False,pairs=[])
        def field(parent, path):
            nodes = parent.xpath(path,namespaces=NS)
            need(len(nodes)==1 and nodes[0].text,"missing or ambiguous "+path)
            return dict(xpath=absolute(nodes[0]),value=nodes[0].text)
        version = checks["version"] = field(root,"s:Header/s:AuditFileVersion")
        need(version["value"] in schemas,"unsupported version")
        schemas[version["value"]].assertValid(root)
        checks["xsd"] = True
        period = checks["period"] = [field(root,"s:Header/s:SelectionCriteria/s:"+name)
                                     for name in ("SelectionStartDate","SelectionEndDate")]
        start,end = [date.fromisoformat(v["value"]) for v in period]
        need(start<=end and start.year==end.year,"unsupported reporting interval")
        if version["value"]=="1.40":
            need(start.year==2027,"untested 1.40 reporting period")
            raise Hold("no pinned applicable 2027 grouping list")
        need(start.year==2026,"outside 1.30 historical profile")
        need(scope["currency"]=="NOK" and scope["family"]=="S","outside domestic ledger profile")
        for account in root.xpath("s:MasterFiles/s:GeneralLedgerAccounts/s:Account",namespaces=NS):
            account_id,category,code = [field(account,"s:"+key) for key in ("AccountID","GroupingCategory","GroupingCode")]
            key = category["value"],code["value"]
            line = pairs.get(key)
            checks["pairs"].append(dict(account=account_id,category=category,code=code,list_file=LIST_NAME,
                                        list_sha256=list_hash,row=line))
            need(line is not None,"unlisted commercial grouping pair")
            need(scope.get("grouping_basis")=="naeringsspesifikasjon" and
                 scope.get("approved_chart",{}).get(account_id["value"])==list(key),"unverified account-to-pair mapping")
        for node in root.xpath("//*[local-name()='Amount' or contains(local-name(),'Balance') or local-name()='TotalDebit' or local-name()='TotalCredit']"):
            value=Decimal(node.text)
            need(value>=0 and value==value.quantize(Decimal("0.01")),"unsupported monetary precision or sign")

def predict(folder):
    need(folder.resolve()==folder and folder.parent in (ROOT/"packs",OLD/"packs"),"foreign workspace")
    need(all(p.is_file() and p.resolve()==p for p in folder.iterdir()),"foreign source")
    log={}
    try:
        inspect(folder,log)
    except (ValueError,KeyError,E.DocumentInvalid,E.XMLSyntaxError,ArithmeticError) as exc:
        return dict(status="HOLD",reason=str(exc).split(", line ")[0],value=None,currency=None,semantic=log)
    result = frozen(folder)
    result["semantic"] = log
    return result
