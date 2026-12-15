"""Offline batch recommendations for review. No registry writes or gold keys."""
import json, random, sys
from pathlib import Path
from registry_match import infer_tasks, save
from lookup_history import matching_names, lookup
from company_match import Index, norm, rules, hybrid, needs_model


def suggest(base, export, catalog, queries, output, snapshot=None):
    rows = json.loads(catalog.read_bytes())
    companies = {c["key"]:c for c in rows}
    if len(companies)!=len(rows) or len(companies)<5:
        raise ValueError("Catalog needs at least five distinct company keys")
    index = Index(companies)
    tasks, pending = [], []
    rng = random.Random(8117)
    requests = json.loads(queries.read_bytes())
    history = matching_names(snapshot, {norm(q["name"]) for q in requests}) if snapshot else {}
    for q in requests:
        matches = lookup(history, q["name"], q.get("date")) if history else []
        if len(matches)==1 and matches[0] in companies:
            tasks.append(dict(name=norm(q["name"]), archive=matches[0]))
            continue
        opts,_ = index.search(q)
        rng.shuffle(opts)
        use_model = needs_model(opts)
        task = dict(name=norm(q["name"]), options=opts, context=True, use_model=use_model)
        tasks.append(task)
        if use_model:
            pending.append(task)
    output.mkdir(parents=True,exist_ok=False)
    if pending:
        save(output/"model.json",infer_tasks(base,output,pending,export))
    results = []
    for r in tasks:
        if "archive" in r:
            key = r["archive"]
            results.append(dict(query=r["name"],suggestion=key,name=companies[key]["name"],
                                flags=None,hybrid=None,fields=None,source="BRREG",
                                used_model=False,verified=False))
            continue
        pick = hybrid(r["options"],r.get("llm",0))
        rule_pick, _ = rules(r["options"])
        accepted = pick and pick == rule_pick
        option = r["options"][pick-1] if accepted else None
        results.append(dict(query=r["name"], suggestion=option[2] if option else None,
                            name=option[0] if option else None, flags=option[3] if option else None,
                            hybrid=r["options"][pick-1][2] if pick else None,
                            fields=r["options"][rule_pick-1][2] if rule_pick else None,
                            used_model=r["use_model"], verified=False))
    save(output/"suggestions.json",results)


if __name__=="__main__":
    suggest(*map(Path,sys.argv[1:]))
