"""Export and independently verify the original eight pilot files in both modes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import ROOT, CATEGORIES, server, start_server, wait_health


def export_one(source, use_model):
    data = source.read_bytes()
    if source.suffix == ".jpg":
        result = server.scan_photo(data, use_model, CATEGORIES)
        masks = json.loads(json.dumps(result["findings"]))
        return server.media.export_photo(data, masks), result["model"]
    with server.pymupdf.open(stream=data, filetype="pdf") as pdf:
        lines, _, options = server.scan_text_inputs(pdf[0], CATEGORIES)
    findings, status = server.scan_page(0, lines, use_model, CATEGORIES, **options)
    masks = [{**item, "box": list(item["box"])} for item in findings]
    return server.export_pdf(data, masks), status


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    env = {**os.environ, "REDACTOR_PILOT_BUNDLE": str(args.bundle.resolve())}
    checker = ROOT / "work/pilot-kit/check-ocr-challenge.py"
    process = None
    with args.weights.open("rb") as stream:
        report = {
            "deepseek_sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
            "reasoning_budget": args.reasoning_budget,
            "compact_kv": args.compact_kv,
            "cases": [],
        }
    try:
        for mode in ("rules", "deepseek"):
            if mode == "deepseek":
                server.MODEL_URL = f"http://127.0.0.1:{args.port}/v1"
                server.MODEL_KEY = "local-evaluation"
                process = start_server(args)
                wait_health(process, args.port)
            folders = (folder for folder in (args.bundle / "Pilot/Challenges").iterdir() if folder.is_dir())
            for folder in sorted(folders):
                for kind, file, extension in (("pdf", "document.pdf", ".pdf"), ("photo", "photo.jpg", ".png")):
                    output = args.output / f"{folder.name}-{mode}{extension}"
                    payload, model_status = export_one(folder / file, mode == "deepseek")
                    output.write_bytes(payload)
                    verdict = json.loads(subprocess.check_output(
                        [sys.executable, "-B", checker, folder.name, kind, output], env=env,
                    ))
                    case = {"variant": folder.name, "kind": kind, "mode": mode,
                            "model_status": model_status, **verdict}
                    report["cases"].append(case)
                    print(json.dumps(case), flush=True)
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
    (args.output / "paired-pilot.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18969)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--reasoning-budget", type=int, default=192)
    parser.add_argument("--compact-kv", action="store_true")
    run(parser.parse_args())
