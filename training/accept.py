"""Recover results from the stopped VM and independently check all eight exports."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from vm_media import CASE_NAMES, ROOT


def recover(image, run):
    from pyfatfs.PyFatFS import PyFatFS

    with PyFatFS(str(image), read_only=True) as disk:
        names = sorted(name for name in disk.listdir("/")
                       if re.fullmatch(r"candidate-\d{8}-\d{6}", name, re.IGNORECASE))
        if not names:
            raise ValueError("No candidate results on the VM disk")
        source = "/" + names[-1]
        for name in disk.listdir(source):
            if name.lower() == "run.log" or re.fullmatch(r"(small|skew|faded|mixed)-auto\.(pdf|png)", name):
                with disk.openbin(f"{source}/{name}") as original, (run / name.lower()).open("wb") as copy:
                    shutil.copyfileobj(original, copy)


def check(model, run, bundle):
    with model.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    log = (run / "run.log").read_text(encoding="utf-8-sig").splitlines()
    if ("Network adapters=0 default routes=0" not in log
            or f"Candidate GGUF SHA256={sha}" not in log
            or "Candidate model ready on CPU" not in log):
        raise ValueError("VM log does not attest this candidate and an offline run")
    guest = [json.loads(line) for line in log if line.startswith('{"variant"')]
    expected = {(variant, kind) for variant in CASE_NAMES for kind in ("pdf", "photo")}
    keys = [(row["variant"], row["kind"]) for row in guest if row.get("mode") == "auto" and "passed" in row]
    if set(keys) != expected or len(keys) != len(expected) or len(guest) != len(expected):
        raise ValueError("VM log does not contain exactly the eight automatic export verdicts")
    guest_by_case = {(row["variant"], row["kind"]): row for row in guest}
    fixtures = ROOT / "work/pilot-kit/check-ocr-challenge.py"
    environment = {**os.environ, "REDACTOR_PILOT_BUNDLE": str(bundle)}
    python = bundle / "runtime/python/python.exe"
    results = []
    for variant, kind in sorted(expected):
        output = run / f"{variant}-auto.{('pdf' if kind == 'pdf' else 'png')}"
        verdict = json.loads(subprocess.check_output(
            [python, "-B", fixtures, variant, kind, output], text=True, env=environment,
        ))
        record = guest_by_case[variant, kind]
        if "modelStatuses" in record:
            verdict["modelStatuses"] = record["modelStatuses"]
        results.append({"variant": variant, "kind": kind, **verdict})
    model_ok = all(
        isinstance(row.get("modelStatuses"), list)
        and bool(row["modelStatuses"])
        and all(status == "ok" for status in row["modelStatuses"])
        for row in guest
    )
    passed = "FULL CHECK EXIT 0" in log and model_ok and all(
        row["passed"] and row["emailCoverage"] == 1 for row in [*guest, *results]
    )
    report = {"model_sha256": sha, "passed": passed, "modelStatusesOk": model_ok, "cases": results}
    (run / "acceptance.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--results-disk", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT / "outputs/Redactor Windows")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    recover(args.results_disk, args.output)
    raise SystemExit(0 if check(args.model, args.output.resolve(), args.bundle.resolve()) else 1)
