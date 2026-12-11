"""Evaluate the production detector on frozen document OCR and an independent gold set."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outputs/redactor"))
import server
sys.path.insert(0, str(Path(__file__).resolve().parent))
from documents import KINDS

CATEGORIES = frozenset(KINDS)


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def extract(path):
    with server.pymupdf.open(path) as pdf:
        lines, failed, options = server.scan_text_inputs(pdf[0], CATEGORIES)
    return {"lines": lines, "ocrFailed": failed,
            "ocr_emails": list(options["ocr_emails"]), "page_aspect": options["page_aspect"]}


def prepare(root):
    truth = read_jsonl(root / "truth.jsonl")
    if len(truth) != 1000 or len({row["id"] for row in truth}) != 1000:
        raise ValueError("Expected 1,000 distinct documents")
    with ProcessPoolExecutor(max_workers=5) as pool, (root / "ocr.jsonl").open("x", encoding="utf-8") as out:
        for i, row in enumerate(pool.map(extract, (root / item["file"] for item in truth)), 1):
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            if i % 200 == 0:
                print(f"OCR {i}/{len(truth)}", flush=True)


def norm(text):
    return " ".join(text.casefold().split())


def centre(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def score(gold, predictions):
    remaining = list(gold)
    counts = {kind: Counter() for kind in KINDS}
    for item in predictions:
        x, y = centre(item["box"])
        matches = [i for i, target in enumerate(remaining)
                   if item["kind"] == target["kind"] and norm(item["text"]) == norm(target["text"])
                   and abs(y - centre(target["box"])[1]) <= .035
                   and abs(x - centre(target["box"])[0]) <= .05]
        if matches:
            remaining.pop(matches[0])
            counts[item["kind"]]["tp"] += 1
        else:
            counts[item["kind"]]["fp"] += 1
    for item in remaining:
        counts[item["kind"]]["fn"] += 1
    return counts


def evaluate(pair, model):
    gold, ocr = pair
    lines = {int(i): line for i, line in ocr["lines"].items()}
    start = time.perf_counter()
    items, status = server.scan_page(0, lines, model, CATEGORIES, ocr_emails=ocr["ocr_emails"],
                                     page_aspect=ocr["page_aspect"])
    return {"id": gold["id"], "format": gold["format"], "language": gold["language"],
            "counts": score(gold["entities"], items), "predictions": items, "status": status,
            "ocrFailed": ocr["ocrFailed"], "seconds": time.perf_counter() - start}


def metrics(counts):
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    return {"tp": tp, "fp": fp, "fn": fn, "support": tp + fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None}


def summarize(rows):
    by_kind = {kind: Counter() for kind in KINDS}
    for row in rows:
        for kind, counts in row["counts"].items():
            by_kind[kind].update(counts)
    total = Counter()
    for counts in by_kind.values():
        total.update(counts)
    return {"documents": len(rows), "statuses": Counter(row["status"] for row in rows),
            "ocr_failures": sum(row["ocrFailed"] for row in rows),
            "median_seconds": statistics.median(row["seconds"] for row in rows),
            "classes": {kind: metrics(counts) for kind, counts in by_kind.items()},
            "micro": metrics(total)}


def start_server(args):
    tuning = ["--flash-attn", "on", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0"] if getattr(args, "compact_kv", False) else []
    return subprocess.Popen([
        str(args.runtime.resolve()), "--model", str(args.weights.resolve()), "--offline",
        "--host", "127.0.0.1", "--port", str(args.port), "--n-gpu-layers", "99",
        "--parallel", str(args.workers), "--ctx-size", str(1536 * args.workers),
        "--reasoning", "on", "--reasoning-budget", str(getattr(args, "reasoning_budget", 192)), "--no-warmup", "--no-ui",
        "--log-disable", "--cache-ram", "0", *tuning,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=server.media.WINDOW_FLAGS)


def wait_health(process, port):
    for _ in range(90):
        if process.poll() is not None:
            raise RuntimeError(f"llama-server exited with code {process.returncode}")
        try:
            with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                if json.load(response).get("status") == "ok":
                    return
        except URLError:
            pass
        time.sleep(1)
    raise TimeoutError("llama-server did not become ready")


def run(args):
    truth = read_jsonl(args.corpus / "truth.jsonl")
    ocr = read_jsonl(args.corpus / "ocr.jsonl")
    pairs = list(zip(truth, ocr, strict=True))
    cohort = set(random.Random(483611).sample(range(len(pairs)), args.cohort))
    cohort_ids = {truth[i]["id"] for i in cohort}
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []
    process = None
    try:
        if args.weights:
            server.MODEL_URL = f"http://127.0.0.1:{args.port}/v1"
            server.MODEL_KEY = "local-evaluation"
            server.MODEL_TIMEOUT = 150
            process = start_server(args)
            wait_health(process, args.port)
        start = time.perf_counter()
        selected = (pair for i, pair in enumerate(pairs) if not args.sample or i in cohort)
        with ThreadPoolExecutor(max_workers=args.workers) as pool, (
            args.output / "predictions.jsonl"
        ).open("x", encoding="utf-8", buffering=1) as stream:
            for row in pool.map(lambda pair: evaluate(pair, bool(args.weights)), selected):
                rows.append(row)
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                if len(rows) % 50 == 0:
                    print(f"{args.output.name}: {len(rows)} documents", flush=True)
        wall = time.perf_counter() - start
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
    report = {"weights": args.weights.name if args.weights else None,
              "ocr_sha256": hashlib.sha256((args.corpus / "ocr.jsonl").read_bytes()).hexdigest(),
              "wall_seconds": wall, "reasoning_budget": args.reasoning_budget if args.weights else None,
              "compact_kv": args.compact_kv if args.weights else None, "all": summarize(rows),
              "paired_cohort": summarize([row for row in rows if row["id"] in cohort_ids]),
              "formats": {form: summarize([row for row in rows if row["format"] == form])
                          for form in ("text", "scan")}}
    if args.weights:
        with args.weights.open("rb") as stream:
            report["weights_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    (args.output / "metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["all"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(required=True)
    prep = subparsers.add_parser("prepare")
    prep.add_argument("corpus", type=Path)
    prep.set_defaults(command=lambda args: prepare(args.corpus))
    bench = subparsers.add_parser("run")
    bench.add_argument("corpus", type=Path)
    bench.add_argument("output", type=Path)
    bench.add_argument("--weights", type=Path)
    bench.add_argument("--runtime", type=Path)
    bench.add_argument("--port", type=int, default=18969)
    bench.add_argument("--workers", type=int, default=8)
    bench.add_argument("--cohort", type=int, default=150)
    bench.add_argument("--sample", action="store_true")
    bench.add_argument("--reasoning-budget", type=int, default=192)
    bench.add_argument("--compact-kv", action="store_true")
    bench.set_defaults(command=run)
    args = parser.parse_args()
    args.command(args)
