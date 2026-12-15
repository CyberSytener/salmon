"""Recover registry identities from documented Norwegian company changes."""
import gzip
import json
import random
import sys
from collections import Counter
from pathlib import Path

from company_match import Index, rules, street, needs_model
from registry_match import clean, infer_tasks, save
from registry_snapshot import valid


def read(path):
    return json.loads(path.read_bytes())


def exclusions(previous, parts=("train.jsonl", "validation.jsonl", "heldout.json", "test.json")):
    keys, names = set(), set()
    for source in previous:
        for part in parts:
            path = source/part
            if not path.exists():
                continue
            rows = [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()] if part.endswith("jsonl") else read(path)
            for row in rows:
                keys.add(row["key"])
                names.add(row["name"])
                for option in row["options"]:
                    keys.add(option[2])
                    names.add(option[0])
    return keys,names


def moves(root, previous, cache="address-snapshot"):
    reference = {a["lei"]:a for a,b in read(previous/"raw/pairs.json")}
    records = {}
    for path in sorted((root/cache).glob("*.json")):
        record = read(path)
        company = reference[record["lei"]]
        by_date = {}
        for event in record["changes"]:
            field = event["field"].rsplit(":",1)[-1]
            if field in ("FirstAddressLine","PostalCode","City"):
                by_date.setdefault(event["date"],{})[field] = event
        for date, fields in sorted(by_date.items(),reverse=True):
            line = fields.get("FirstAddressLine")
            postal = fields.get("PostalCode")
            number = postal and postal["valueOld"].isdigit() and postal["valueNew"].isdigit() and postal["valueOld"]!=postal["valueNew"]
            if not (number or line and street(line["valueOld"])!=street(line["valueNew"])):
                continue
            # Use only the fields actually observed on that date. Missing fields stay absent.
            address = {name:fields[field]["valueOld"] for name,field in
                       (("street","FirstAddressLine"),("zip","PostalCode"),("city","City")) if field in fields}
            records[company["key"]] = dict(address,address_date=date,lei=record["lei"],events=fields)
            break
    return records


def prepare(root, old, previous):
    blocked,names = exclusions([old,previous])
    changes = moves(root,previous)
    rng = random.Random(5126)
    catalog, renames, relocation = [], [], []
    with gzip.open(root/"brreg.gz","rt",encoding="utf-8-sig") as source:
        data = json.load(source)
    for r in data:
        key = r.get("organisasjonsnummer")
        kind = (r.get("organisasjonsform") or {}).get("kode")
        n = clean(r.get("navn",""))
        if not valid(key) or key in blocked or not n or n in names or kind not in ("AS","ASA"):
            continue
        a = r.get("forretningsadresse") or {}
        c = dict(key=key,name=n,official=r["navn"],form=kind,street=" ".join(a.get("adresse") or []),
                 zip=a.get("postnummer"),city=a.get("poststed"))
        historic = sorted((x for x in r.get("historiskeNavn") or [] if x.get("tilDato") and x.get("navn")),
                          key=lambda x:x["tilDato"],reverse=True)
        old_name = next((x for x in historic if (s:=clean(x["navn"])) and s!=n and s not in names),None)
        if key in changes:
            relocation.append((c,old_name,changes[key]))
        elif old_name:
            renames.append((c,old_name,None))
        else:
            catalog.append((c,None,None))
    del data
    print("source",len(renames),len(relocation),len(catalog),flush=True)
    for rows in (renames,relocation,catalog):
        rng.shuffle(rows)

    # Choose distinct entities and exclude shared normalized labels across partitions.
    labels = set()
    def unique(rows,count):
        picked = []
        for c,h,m in rows:
            aliases = {c["name"]}
            if h:
                aliases.add(clean(h["navn"]))
            if labels & aliases:
                continue
            labels.update(aliases)
            picked.append((c,h,m))
            if len(picked)==count:
                break
        return picked
    moving = unique(relocation, len(relocation))
    renamed = unique(renames,10900)
    background = unique(catalog,5000)
    assert len(renamed)==10900 and len(background)==5000
    split = len(moving)*2//5
    val = len(moving)//10
    datasets = [
        ("train",renamed[:400]+moving[:split],renamed[500:700]+background[:500]),
        ("validation",renamed[400:460]+moving[split:split+val],renamed[700:900]+background[500:750]),
        ("test",renamed[900:]+moving[split+val:],background[750:]),
    ]
    manifest = {}
    for part, targets, extra in datasets:
        if part=="test":
            targets = targets[-10000:]
        index = Index({c["key"]:c for c,_,_ in targets+extra})
        rows = []
        rng.shuffle(targets)
        for i,(company,hist,move) in enumerate(targets):
            key = company["key"]
            if move:
                # The date ties the old address fields to each other. The name is current.
                query = {**move,"name":company["name"]}
                group = "move"
            else:
                # BRREG supplies the old name and date. The only address available here is current.
                query = {**company,"name":clean(hist["navn"])}
                group = "rename"
            excluded = i%5==0
            opts, raw = index.search(query,key if excluded else None)
            rng.shuffle(opts)
            gold = next((j for j,o in enumerate(opts,1) if o[2]==key),0)
            pick, high = rules(opts)
            if move and high:
                # Route documented address changes through both models for the comparison.
                high = False
            eligible = needs_model(opts) or high or group=="move"
            rf = raw[0][2] if raw[0][1]>=85 and raw[0][1]-raw[1][1]>=5 else None
            rows.append(dict(key=key,name=query["name"],official=company["official"],notice=key,
                             evidence=move or hist,kind=group,context=True,options=opts,eligible=eligible,
                             group="absent" if excluded else "variant",gold=gold,fields=pick,high=high,
                             raw_key=rf,raw_hit=any(o[2]==key for o in raw)))
        manifest[part] = dict(size=len(rows),calls=sum(r["eligible"] and not r["high"] for r in rows),
                              groups=Counter(r["kind"] for r in rows),catalog=len(index.catalog))
        if part=="test":
            save(root/"test.json",rows)
        else:
            (root/(part+".jsonl")).write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")
        print(part,manifest[part],flush=True)
    save(root/"split.json",manifest)


def run(mode, root, old, previous, bundle):
    if mode=="prepare":
        prepare(root,old,previous)
    elif mode in ("before","after"):
        output = root/mode
        output.mkdir(exist_ok=True)
        rows = [r for r in read(root/"test.json") if r["eligible"] and not r["high"]]
        rows.extend(read(root/"address-test.json"))
        export = (previous if mode=="before" else root)/"run/export"
        save(output/"metrics.json",infer_tasks(bundle,output,rows,export,workers=8))
    else:
        raise ValueError(mode)


if __name__=="__main__":
    run(sys.argv[1],*map(Path,sys.argv[2:]))
