"""Local-only validation on bounded UTF-8 XML. Original input never enters an XSLT URI loader."""
import re
import sys
from pathlib import Path
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
CACHE=ROOT/".cache"
sys.path.insert(0,str(CACHE/"lib"))
from lxml import etree as E
from saxonche import PySaxonProcessor

class Hold(ValueError):
    pass
def need(test,reason):
    if not test:
        raise Hold(reason)

SAF="urn:StandardAuditFile-Taxation-Financial:NO"
CAM="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"
UBL="urn:oasis:names:specification:ubl:schema:xsd:"
NS=dict(s=SAF,c=CAM,a=UBL+"CommonAggregateComponents-2",b=UBL+"CommonBasicComponents-2",
        i=UBL+"Invoice-2",n=UBL+"CreditNote-2")
KINDS={"{"+uri+"}"+tag:k for uri,tag,k in [(SAF,"AuditFile","ledger"),(CAM,"Document","receipt"),
          (NS["i"],"Invoice","invoice"),(NS["n"],"CreditNote","credit")]}
@lru_cache(None)
def schema(kind):
    locations=dict(ledger="saft.xsd",receipt="camt.xsd",invoice="ubl/xsd/maindoc/UBL-Invoice-2.1.xsd",
                   credit="ubl/xsd/maindoc/UBL-CreditNote-2.1.xsd")
    return E.XMLSchema(E.parse(str(CACHE/locations[kind]),E.XMLParser(no_network=True,resolve_entities=False)))
@lru_cache(None)
def rules():
    p=PySaxonProcessor(license=False)
    x=p.new_xslt30_processor()
    return p,[x.compile_stylesheet(stylesheet_file=str(CACHE/(k+".xsl"))) for k in ("cen","peppol")]

def parse(data):
    need(0<len(data)<=250000 and b'\0' not in data,"unsupported XML size or encoding")
    text=data.decode("utf-8-sig")
    need(not re.search(r'<!DOCTYPE|<!ENTITY',text,re.I),"DTD/entity declaration prohibited")
    parser=E.XMLParser(no_network=True,resolve_entities=False,load_dtd=False,recover=False,huge_tree=False)
    root=E.fromstring(data,parser)
    need(not root.getroottree().docinfo.doctype and root.getroottree().docinfo.encoding.upper() in ("UTF-8","UTF8"),"unsafe XML declaration")
    return root

def validated(data,log):
    root=parse(data)
    kind=KINDS.get(root.tag)
    need(kind,"unsupported root or namespace")
    log["kind"]=kind
    schema(kind).assertValid(root)
    log["xsd"]=True
    if kind in ("invoice","credit"):
        p,sheets=rules()
        node=p.parse_xml(xml_text=E.tostring(root,encoding="unicode"))
        failures=[]
        for sheet in sheets:
            svrl=E.fromstring(sheet.transform_to_string(xdm_node=node).encode())
            failures.extend((el.get("flag","fatal"),el.get("id","unknown")) for el in svrl.iter("{http://purl.oclc.org/dsdl/svrl}failed-assert"))
        log["assertions"]=failures
        need(not failures,"billing rule: "+",".join(f[1] for f in failures))
    return kind,root
