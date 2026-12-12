"""Head-to-head GGUF evaluator: runs a GGUF checkpoint via llama-server on validation.jsonl and computes span P/R/F1."""
import argparse
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outputs/redactor"))
from model_contract import SYSTEM_PROMPT
from pipeline import KINDS, read_examples

MODEL_SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "line": {"type": "integer"},
                    "quote": {"type": "string"},
                    "kind": {"enum": list(KINDS)},
                },
                "required": ["line", "quote", "kind"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["matches"],
    "additionalProperties": False,
}


HTTP = build_opener(ProxyHandler({}))


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def gpu_layers_auto():
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4, check=False,
        )
        if res.returncode == 0:
            free_mib = int(res.stdout.strip().splitlines()[0])
            return 99 if free_mib >= 3000 else 0
    except (OSError, ValueError, IndexError):
        pass
    return 0


def evaluate_gguf(gguf_path: Path, val_path: Path, llama_server: Path, *, limit: int = 0) -> dict:
    rows, _ = read_examples(val_path)
    if limit > 0:
        rows = rows[:limit]

    port = free_port()
    api_key = secrets.token_hex(16)
    ngl = gpu_layers_auto()
    cmd = [
        str(llama_server),
        "--host", "127.0.0.1",
        "--port", str(port),
        "--model", str(gguf_path),
        "--alias", "redactor",
        "--api-key", api_key,
        "--ctx-size", "4096",
        "--n-gpu-layers", str(ngl),
        "--reasoning-budget", "0",
        "--temp", "0",
        "--seed", "42",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base_url = f"http://127.0.0.1:{port}/v1"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}

    try:
        deadline = time.time() + 45
        ready = False
        while time.time() < deadline:
            try:
                with HTTP.open(Request(f"{base_url}/models", headers=headers), timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        break
            except (OSError, URLError):
                time.sleep(0.4)
        if not ready:
            raise RuntimeError(f"llama-server did not start in time for {gguf_path}")

        tp = fp = fn = valid_json = 0
        by_kind = {}
        t0 = time.perf_counter()

        for row in rows:
            numbered = {int(k): v for k, v in row["lines"].items()}
            gold = {(int(m["line"]), m["quote"], m["kind"]) for m in row["matches"]}
            req_body = json.dumps({
                "model": "redactor",
                "temperature": 0,
                "max_tokens": 512,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema", "schema": MODEL_SCHEMA},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps(row["lines"], ensure_ascii=False)},
                ],
            }, ensure_ascii=False).encode("utf-8")
            pred = set()
            try:
                with HTTP.open(Request(f"{base_url}/chat/completions", req_body, headers), timeout=45) as resp:
                    content = json.load(resp)["choices"][0]["message"]["content"]
                raw_matches = json.loads(content)["matches"]
                valid_json += 1
                pred = {
                    (int(m["line"]), m["quote"], m["kind"])
                    for m in raw_matches
                    if isinstance(m, dict)
                    and isinstance(m.get("line"), int)
                    and m.get("line") in numbered
                    and isinstance(m.get("quote"), str)
                    and m["quote"].strip()
                    and m["quote"] in numbered[m["line"]]
                    and m.get("kind") in KINDS
                }
            except Exception:
                pred = set()

            tp += len(gold & pred)
            fp += len(pred - gold)
            fn += len(gold - pred)
            for _, _, k in (gold & pred):
                by_kind.setdefault(k, {"tp": 0, "fp": 0, "fn": 0})["tp"] += 1
            for _, _, k in (pred - gold):
                by_kind.setdefault(k, {"tp": 0, "fp": 0, "fn": 0})["fp"] += 1
            for _, _, k in (gold - pred):
                by_kind.setdefault(k, {"tp": 0, "fp": 0, "fn": 0})["fn"] += 1

        by_kind_summary = {}
        for k, counts in sorted(by_kind.items()):
            kp = counts["tp"] / (counts["tp"] + counts["fp"]) if (counts["tp"] + counts["fp"]) else 1.0
            kr = counts["tp"] / (counts["tp"] + counts["fn"]) if (counts["tp"] + counts["fn"]) else 1.0
            kf1 = 2 * kp * kr / (kp + kr) if (kp + kr) else 0.0
            by_kind_summary[k] = {**counts, "f1": round(kf1, 4)}

        elapsed = time.perf_counter() - t0
        precision = tp / (tp + fp) if (tp + fp) else 1.0
        recall = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        return {
            "model": gguf_path.name,
            "gpuLayers": ngl,
            "examples": len(rows),
            "validJsonRate": round(valid_json / max(1, len(rows)), 4),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "byKind": by_kind_summary,
            "totalSeconds": round(elapsed, 2),
            "msPerExample": round((elapsed / max(1, len(rows))) * 1000, 1),
        }
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, action="append", help="One or more GGUF files to benchmark")
    parser.add_argument("--validation-data", type=Path, default=ROOT / "training-data/validation.jsonl")
    parser.add_argument("--llama-server", type=Path, default=ROOT / "work/llama/llama-server.exe")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    results = [evaluate_gguf(m.resolve(), args.validation_data.resolve(), args.llama_server.resolve(), limit=args.limit)
               for m in args.model]
    report = {"validationData": str(args.validation_data), "results": results}
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
