"""Independently verify the export bytes recovered from the guest results disk."""
import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

work = Path(__file__).resolve().parents[1]
checker = work / "pilot-kit/check.py"
python = work.parent / "outputs/Redactor Windows/runtime/python/python.exe"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("folders", type=Path, nargs="+")
parser.add_argument("--automatic", action="store_true")
args = parser.parse_args()
folders = [path.resolve() for path in args.folders]


def verify(task):
    variant, kind, mode, extension = task
    name = f"{variant}-{mode}.{extension}"
    file = next((folder / name for folder in reversed(folders) if (folder / name).is_file()), None)
    verdict = {"passed": False, "issues": ["missing-export"]}
    if file is not None:
        verdict = json.loads(subprocess.check_output([python, "-B", checker, variant, kind, file], text=True))
        verdict.update(file=f"{file.parent.name}/{name}", sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    return dict(variant=variant, kind=kind, mode=mode, **verdict)


modes = ("auto",) if args.automatic else ("auto", "reviewed", "manual")
tasks = [(variant, kind, mode, extension)
         for kind, extension in (("pdf", "pdf"), ("photo", "png"), ("video", "mp4"))
         for variant in ("A", "B")
         for mode in modes]
with ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(verify, tasks))
for item in results:
    print(json.dumps(item))
sys.exit(any(not item["passed"] for item in results if args.automatic or item["mode"] != "auto"))
