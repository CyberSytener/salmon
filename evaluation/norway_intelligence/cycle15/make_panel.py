"""Build fictional packets from the historical document shape. No adapter or oracle imports."""
from pathlib import Path
import csv
import json
from decimal import Decimal
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT.parent / "cycle14" / "packs" / "S01"
NS = "urn:StandardAuditFile-Taxation-Financial:NO"
ET.register_namespace("", NS)
scenarios = ["match", "gap", "duplicate", "mixed_pair", "unknown", "swapped",
             "no_master", "revision", "period", "unbound", "old_version", "future_match",
             "future_gap", "unknown_version", "negative_gap", "missing_mapping"]

def write_case(i, mode):
    folder = ROOT / "packs" / f"F{i:02}"
    folder.mkdir(parents=True, exist_ok=True)
    year = 2027 if mode in ("future_match", "future_gap", "old_version") else 2026
    version = "1.40" if mode.startswith("future") else "1.31" if mode == "unknown_version" else "1.30"
    source = ET.parse(TEMPLATE / "source-1.xml").getroot()
    opening = Decimal("89.19")
    movement = Decimal("203.07") + i
    closing = opening + movement
    reference = f"DRAW-{i:02}"
    account = "B-17"
    other = "L-04"
    pairs = [(account, "balanseverdiForOmloepsmiddel", "1920"), (other, "langsiktigGjeld", "2220")]
    for node in source.iter():
        if node.text:
            node.text = node.text.replace("2026", str(year)).replace("INV-S01", reference)
            node.text = node.text.replace("1500", account).replace("3000", other)
        name = node.tag.split("}")[-1]
        if name in ("DebitAmount", "CreditAmount"):
            node[0].text = str(movement)
        if name in ("TotalCredit","TotalDebit"):
            node.text = str(movement)
        if name.startswith(("Opening", "Closing")):
            node.text = str(opening if name.startswith("Opening") else closing)
    def setval(parent, name, value):
        parent.find("{*}" + name).text = value
    header = source.find("{*}Header")
    setval(header, "AuditFileVersion", version)
    masters = source.findall(".//{*}Account")
    for j, master in enumerate(masters):
        _, category, code = pairs[1-j if mode=="swapped" else j]
        setval(master, "AccountDescription", ["Bankinnskudd","Langsiktig bankgjeld"][j])
        setval(master, "GroupingCategory", category)
        setval(master, "GroupingCode", "2220" if mode=="mixed_pair" and j==0 else "999999" if mode=="unknown" and j==1 else code)
    if mode=="no_master":
        source.find(".//{*}GeneralLedgerAccounts").remove(masters[1])
    if mode=="period":
        source.find(".//{*}Period").text = "11"
    if mode=="unbound":
        setval(source.findall(".//{*}Line")[1], "AccountID", "L-05")
    def save(name):
        (folder/name).write_bytes(ET.tostring(source, encoding="utf-8"))
    save("ledger.xml")
    if mode in ("duplicate","revision"):
        if mode=="revision":
            source.find(".//{*}Transaction/{*}Description").text = "Amended"
        save("export.xml")
    scope = json.loads((TEMPLATE/"scope.json").read_text())
    scope.update(start=f"{year}-12-01",close=f"{year}-12-31",control=account,reference=reference,
                 bank="Fictional bank account A",direct_authorizations=[],grouping_basis="naeringsspesifikasjon",
                 approved_chart={key:[cat,code] for key,cat,code in pairs})
    if mode=="missing_mapping":
        del scope["control"]
    (folder/"scope.json").write_bytes(json.dumps(scope,indent=2).encode())
    with (TEMPLATE/"peer.csv").open() as stream:
        peer = next(csv.DictReader(stream))
    peer.update(id=scope["bank"],date=scope["close"],control=account,reference=reference,
                amount=str(closing - (Decimal("13.47") if mode in ("gap","future_gap") else
                                      Decimal("-7.03") if mode=="negative_gap" else 0)))
    with (folder/"peer.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=peer)
        writer.writeheader()
        writer.writerow(peer)

if __name__=="__main__":
    for index, scenario in enumerate(scenarios,1):
        write_case(index,scenario)
