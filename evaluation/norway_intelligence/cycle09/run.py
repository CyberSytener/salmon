"""Run one method per fresh Python process; score only after both predictions exist."""
import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

attempts = []


def offline(event, args):
    if event.startswith(("socket.", "subprocess.")) or event == "os.system":
        attempts.append(event)
        raise RuntimeError("offline boundary")


sys.addaudithook(offline)
sys.dont_write_bytecode = True
import psutil
from pilot import ROOT, inspect_pack

RAW = ROOT / "raw"


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def verify():
    hashes = json.loads((ROOT / "freeze.json").read_bytes())
    files = {p.relative_to(ROOT).as_posix() for p in (ROOT / "packs").rglob("*") if p.is_file()}
    assert files == hashes.keys()
    for name, digest in hashes.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
    return hashes


def measure(method, dest):
    verify()
    proc = psutil.Process()
    out = []
    for folder in sorted((ROOT / "packs").iterdir()):
        wall = time.perf_counter()
        cpu = time.process_time()
        finding = inspect_pack(folder, baseline=method == "baseline")
        out.append(dict(finding=finding, cpu_ms=1000*(time.process_time()-cpu),
                        wall_ms=1000*(time.perf_counter()-wall)))
    mem = proc.memory_info()
    peak = getattr(mem, "peak_wset", None)
    save(dest / (method + ".json"), dict(cases=out, peak_process_bytes=peak,
         network_or_process_attempts=attempts, python=sys.version.split()[0]))


def score(dest):
    hashes = verify()
    with (ROOT / "truth.csv").open(encoding="utf8") as stream:
        truth = list(csv.DictReader(stream))
    summary = {}
    for method in ("baseline", "adapted"):
        run = json.loads((dest / (method+".json")).read_bytes())
        counts = dict(detected=0, false_gap=0, missed=[], correct_status=0, exact_money=0,
                      correct_native=0, correct_scan=0, valid_citations=0, total_citations=0,
                      required_locations_present=0, review_cases=0, review_locations=0)
        assert [c["finding"]["entity"] for c in run["cases"]] == [t["entity"] for t in truth]
        for case, target in zip(run["cases"], truth):
            f = case["finding"]
            correct = f["status"] == target["status"]
            counts["correct_status"] += correct
            counts["correct_"+target["source"]] += correct
            counts["exact_money"] += bool(target["delta"] and f["delta"] == target["delta"]
                                          and f["currency"] == target["currency"])
            if target["status"] == "DISCREPANCY":
                if correct:
                    counts["detected"] += 1
                else:
                    counts["missed"].append(f["entity"])
            if target["status"] == "MATCH":
                counts["false_gap"] += f["status"] in ("DISCREPANCY", "MISSING_EVIDENCE")
            for ref, digest in f["citations"].items():
                file, loc = ref.split("@")
                path = ROOT / "packs" / f["entity"] / file
                good = hashes.get(path.relative_to(ROOT).as_posix()) == digest
                if file.endswith(".csv"):
                    with path.open(encoding="utf8") as stream:
                        rows = list(csv.DictReader(stream, delimiter=";"))
                    good &= loc.startswith("r") and 2 <= int(loc[1:]) <= len(rows)+1
                elif file.endswith(".pdf"):
                    import pymupdf
                    with pymupdf.open(path) as doc:
                        good &= loc.startswith("p") and 1 <= int(loc[1:]) <= len(doc)
                else:
                    good &= loc in json.loads(path.read_bytes())
                counts["valid_citations"] += good
                counts["total_citations"] += 1
            counts["required_locations_present"] += set(target["required_locations"].split("|")) <= f["citations"].keys()
            if f["status"] != "MATCH":
                counts["review_cases"] += 1
                counts["review_locations"] += len(f["citations"])
        summary[method] = counts
    save(dest / "score.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("method", choices=["baseline", "adapted", "score"])
    parser.add_argument("--out", type=Path, default=RAW)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.method == "score":
        score(args.out)
    else:
        measure(args.method, args.out)

