"""Compare history recovery and quantify the work handled without a model."""
import csv
import json
from pathlib import Path
import sys
from company_match import hybrid
from history_links import exclusions
from score_multi import differences, digest, read, summarize
from registry_match import save


def run(root, old, previous):
    rows = read(root/"test.json")
    blocked,names = exclusions([old,previous])
    local_keys, local_names = exclusions([root], ("train.jsonl","validation.jsonl"))
    blocked.update(local_keys)
    names.update(local_names)
    assert len(rows)==len({r["key"] for r in rows})==10000
    for row in rows:
        assert row["key"] not in blocked and row["name"] not in names
        assert all(option[2] not in blocked and option[0] not in names for option in row["options"])
        if row["group"]=="absent":
            assert not row["gold"] and not row["raw_hit"]
    moves = read(root/"address-test.json")
    assert len(moves)==len({row["key"] for row in moves})
    assert not any(row["key"] in local_keys or any(o[2] in local_keys for o in row["options"]) for row in moves)
    assert not ({row["key"] for row in rows} & {row["key"] for row in moves})
    pending = [row for row in rows if not row["high"] and row["eligible"]] + moves
    metadata = {"test_sha256":digest(root/"test.json")}
    for label in ("before","after"):
        path = root/label
        predictions = read(path/"predictions.json")
        assert [{k:v for k,v in r.items() if k!="llm"} for r in predictions] == [
            {k:v for k,v in r.items() if k not in ("before","after")} for r in pending]
        metadata[label] = read(path/"metrics.json")
        decisions = {r["key"]:r["llm"] for r in predictions}
        for row in rows+moves:
            row[label] = hybrid(row["options"],decisions.get(row["key"],0))
    for row in rows+moves:
        row["consensus"] = row["after"] if row["after"]==row["fields"] else 0
    groups = {"all":rows,"model_called":pending[:len(pending)-len(moves)],
              "rules_only":[row for row in rows if row["high"] or not row["eligible"]],
              "rename":[row for row in rows if row["kind"]=="rename"],
              "move":moves,
              "absent":[row for row in rows if row["group"]=="absent"]}
    report = {"metadata":metadata,"model_calls":len(pending)-len(moves),
              **{k:summarize(v) for k,v in groups.items()},
              "delta95pp":{key:differences(rows,key) for key in ("before","fields")}}
    for label,group in groups.items():
        report[label]["calls"] = sum(row["eligible"] and not row["high"] for row in group)
    lookup = root/"registry-lookup.json"
    if lookup.exists():
        archive = read(lookup)
        routed = []
        for row, item in zip(rows,archive["suggestions"],strict=True):
            assert item["name"]==row["name"]
            selected = item["suggestion"]
            if selected is None and row["consensus"]:
                selected = row["options"][row["consensus"]-1][2]
            routed.append(dict(group=row["group"],gold=row["key"],pick=selected,
                               called=not item["suggestion"] and row["eligible"] and not row["high"]))
        from registry_match import score
        report["archive_first_replay"] = dict(score(routed,"pick"),calls=sum(r["called"] for r in routed))
    save(root/"results.json",report)
    with (root/"decisions.csv").open("w",newline="",encoding="utf-8-sig") as f:
        out = csv.writer(f,delimiter=";")
        methods = ["fields","before","after","consensus"]
        out.writerow(["orgnr","query","registered_name","type","entity_excluded","gold_in_top5","model_called",
                      "rapidfuzz",*methods,"source","evidence"])
        for row in rows+moves:
            e = row["evidence"]
            url = ("https://api.gleif.org/api/v1/lei-records/"+e["lei"]+"/field-modifications" if row["kind"]=="move"
                   else "https://data.brreg.no/enhetsregisteret/api/enheter/"+row["key"])
            out.writerow([row["key"],row["name"],row["official"],row["kind"],row["group"]=="absent",bool(row["gold"]),
                          row["eligible"] and not row["high"],row["raw_key"],
                          *[row["options"][row[m]-1][2] if row[m] else "" for m in methods],
                          url,json.dumps(e,ensure_ascii=False)])
    print(report["all"])


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
