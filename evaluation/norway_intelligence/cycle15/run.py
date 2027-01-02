"""Offline comparison. Writes predictions and resource counters apart from the fixture tree."""
import sys
events = []
def guard(event,args):
    if event.startswith(("socket.","subprocess.")) or event=="os.system":
        events.append(event)
        raise RuntimeError("offline boundary")
sys.addaudithook(guard)
import argparse
import csv
import json
import time
import psutil
from gate import ROOT,OLD,NS,CACHE,LIST_NAME,assets,predict,frozen,parse,sha
from admission import groups

def citations(folder,result):
    count=0
    for name,fields in result.get("fields",{}).items():
        raw=(folder/name).read_bytes()
        root=parse(raw)
        for field in fields.values():
            assert field["file"]==name and field["sha256"]==sha(raw)
            nodes=root.xpath(field["path"],namespaces=NS)
            assert len(nodes)==1 and nodes[0].text==field["raw"]
            count+=1
    for name,log in result.get("semantic",{}).items():
        raw=(folder/name).read_bytes()
        root=parse(raw)
        assert log["sha256"]==sha(raw)
        for item in [log["version"],*log.get("period",[]),*(field for pair in log["pairs"] for field in
                    (pair["account"],pair["category"],pair["code"]))]:
            nodes=root.xpath(item["xpath"],namespaces=NS)
            assert len(nodes)==1 and nodes[0].text==item["value"]
            count+=1
        for pair in log["pairs"]:
            if pair["row"] is not None:
                data=(CACHE/LIST_NAME).read_bytes()
                row=list(csv.DictReader(data.decode("utf-8-sig").splitlines(),delimiter=";"))[pair["row"]-2]
                assert pair["list_sha256"]==sha(data)
                assert (row["GroupingCategory"],row["GroupingCode"])==(pair["category"]["value"],pair["code"]["value"])
    if result["status"]!="HOLD":
        for name,context in result["context"].items():
            assert sha((folder/name).read_bytes())==context["sha256"]
        assert result["currency"]=="NOK" and not result["edges"] and result["confirmed"] is None
    else:
        assert result["value"] is None
    return count

def published(folder):
    f=frozen(folder)
    if f["status"]!="HOLD":
        for path in folder.glob("*.xml"):
            for node in parse(path.read_bytes()).xpath("//s:Account",namespaces=NS):
                if tuple(node.findtext("s:"+n,namespaces=NS) for n in ("GroupingCategory","GroupingCode")) not in groups():
                    return dict(status="HOLD",value=None,reason="unlisted pair")
    return f

def run(output):
    assets()
    from collections import Counter
    details=[]
    summary={}
    with (ROOT/"truth.tsv").open() as stream:
        truth=list(csv.DictReader(stream,delimiter="\t"))
    assert {r["id"] for r in truth}=={p.name for p in (ROOT/"packs").iterdir()}
    for arm,func in (("cycle14_numeric",frozen),("cycle14_final",published),("cycle15",predict)):
        counts=Counter()
        for case in truth:
            folder=ROOT/"packs"/case["id"]
            start=time.process_time_ns()
            f=func(folder)
            counts["cpu_ns"]+=time.process_time_ns()-start
            counts["xml_locations"]+=citations(folder,f)
            issued=f["status"]!="HOLD"
            correct=f["status"]==case["status"] and (not issued or f["value"]==case["value"])
            counts["exact_outcomes"]+=int(correct)
            counts["supported"]+=int(issued and correct)
            counts["invalid_admissions"]+=int(issued and not correct)
            counts["incorrect_matches"]+=int(f["status"]=="MATCH" and not correct)
            counts["holds"]+=int(not issued)
            details.append(dict(id=folder.name,arm=arm,correct=correct,finding=f))
        counts["peak_process_bytes"]=psutil.Process().memory_info().peak_wset
        summary[arm]=counts
    historical={}
    for folder in sorted((OLD/"packs").glob("S*")):
        f=predict(folder)
        historical[folder.name]={"status":f["status"],"reason":f["reason"]}
        assert f["status"]=="HOLD" and f["value"] is None
    assert not events
    output.mkdir(parents=True,exist_ok=True)
    (output/"metrics.json").write_bytes(json.dumps(dict(summary=summary,events=events,historical=historical,
                                                         cases=details),indent=2).encode())
    print(json.dumps(summary))
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=__import__("pathlib").Path,default=ROOT/"raw")
    run(parser.parse_args().out)
