"""Resolve exact historical names from an official BRREG snapshot."""
import gzip
import json
from collections import defaultdict
from pathlib import Path
import sys
from datetime import datetime
from time import perf_counter

from company_match import norm
from registry_snapshot import valid


def matching_names(snapshot, names):
    index = defaultdict(list)
    with gzip.open(snapshot,"rt",encoding="utf-8-sig") as stream:
        # The BRREG export is an array of objects, not JSONL.
        companies = json.load(stream)
    for company in companies:
        key = company.get("organisasjonsnummer")
        if not valid(key):
            continue
        past = company.get("historiskeNavn") or []
        current = norm(company.get("navn"))
        if current in names:
            start = max((x["tilDato"] for x in past if x.get("tilDato")),default=None)
            index[current].append(dict(key=key,start=start,end=None,current=True))
        for row in past:
            name = norm(row.get("navn"))
            if name in names:
                index[name].append(dict(key=key,start=row.get("fraDato"),end=row.get("tilDato"),current=False))
    return index


def timestamp(value):
    return datetime.fromisoformat(value).replace(tzinfo=None) if value else None


def lookup(index, name, date=None, exclude=None):
    at = timestamp(date)
    matches = set()
    for item in index.get(norm(name),()):
        if item["key"] == exclude:
            continue
        if at:
            start, end = timestamp(item["start"]),timestamp(item["end"])
            if not start or at < start or (end and at >= end):
                continue
        matches.add(item["key"])
    return sorted(matches)


def run(snapshot, queries, output, bench=False):
    rows = json.loads(queries.read_bytes())
    start = perf_counter()
    index = matching_names(snapshot,{norm(row["name"]) for row in rows})
    indexed = perf_counter()
    suggestions = []
    dated = []
    for row in rows:
        excluded = row["key"] if bench and row["group"]=="absent" else None
        candidates = lookup(index,row["name"],row.get("date"),excluded)
        suggestions.append(dict(name=row["name"],suggestion=candidates[0] if len(candidates)==1 else None,
                                candidates=candidates))
        if bench:
            effective = (row["evidence"].get("fraDato") or "").strip()
            dated_candidates = lookup(index,row["name"],effective,excluded) if effective else candidates
            dated.append(dated_candidates[0] if len(dated_candidates)==1 else None)
            suggestions[-1]["dated_suggestion"] = dated[-1]
            suggestions[-1]["dated_candidates"] = dated_candidates
    result = {"suggestions":suggestions,"snapshot_scan_s":round(indexed-start,3),
              "lookup_s":round(perf_counter()-indexed,3)}
    if bench:
        from registry_match import score
        labelled = [dict(group=row["group"],gold=row["key"],tool=suggestion["suggestion"])
                    for row,suggestion in zip(rows,suggestions)]
        result["metrics"] = score(labelled,"tool")
        result["ambiguous"] = sum(len(r["candidates"])>1 for r in suggestions)
        result["dated_metrics"] = score([dict(r,tool=answer) for r,answer in zip(labelled,dated)],"tool")
        result["dated_queries"] = sum(bool(row["evidence"].get("fraDato")) for row in rows)
        print(result["metrics"],result["dated_metrics"],flush=True)
    output.write_text(json.dumps(result,ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    run(*map(Path,sys.argv[1:4]),bench="--benchmark" in sys.argv[4:])
