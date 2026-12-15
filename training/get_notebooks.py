"""Fetch pinned original school_notebooks datasets, verifying each SHA-256."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
from time import sleep
from urllib.request import Request, urlopen

REVISIONS = {"EN": "8f4edc041879a2e0162401ee1754a7555b660c6a", "RU": "a10cd26104f054dc116a9dbc4a29c34b494eb9ae"}
CHUNK = 16 * 1024 * 1024


def download(job):
    url, path, start, end = job
    for attempt in range(6):
        try:
            request = Request(url, headers={"Range": f"bytes={start}-{end}"})
            with urlopen(request, timeout=65) as response:
                if not response.headers.get("Content-Range", "").startswith(f"bytes {start}-{end}/"):
                    raise ValueError("Invalid byte range")
                data = response.read(end-start+1)
                if len(data) != end-start+1:
                    raise ValueError("Incomplete response")
            with path.open("r+b") as f:
                f.seek(start)
                f.write(data)
            return
        except (OSError, ValueError):
            if attempt == 5:
                raise
            sleep(attempt+1)


def fetch(root):
    jobs, files = [], []
    for lang, revision in REVISIONS.items():
        repo = "ai-forever/school_notebooks_" + lang
        with urlopen(f"https://huggingface.co/api/datasets/{repo}/tree/{revision}", timeout=30) as f:
            tree = json.load(f)
        directory = root / lang
        directory.mkdir(exist_ok=True, parents=True)
        (directory / "index.json").write_text(json.dumps(tree, indent=2))
        for item in tree:
            name = item["path"]
            if name not in ("images.zip", "annotations_test.json", "annotations_val.json", "annotations_train.json"):
                continue
            size = item["size"]
            file = directory / name
            digest = item["lfs"]["oid"] if "lfs" in item else None
            def verify(file, size=size, digest=digest, oid=item["oid"]):
                if not file.exists() or file.stat().st_size != size:
                    return False
                if digest:
                    with file.open("rb") as stream:
                        return hashlib.file_digest(stream, "sha256").hexdigest() == digest
                return hashlib.sha1(f"blob {size}\0".encode() + file.read_bytes()).hexdigest() == oid
            if verify(file):
                continue
            part = file.with_suffix(file.suffix+".part")
            with part.open("wb") as stream:
                stream.truncate(size)
            url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{name}"
            jobs.extend((url, part, i, min(i+CHUNK, size)-1) for i in range(0, size, CHUNK))
            files.append((part, file, verify))
    with ThreadPoolExecutor(10) as pool:
        for i, _ in enumerate(pool.map(download, jobs)):
            if i % 10 == 0:
                print(i+1, "/", len(jobs), flush=True)
    for part, file, verify in files:
        if not verify(part):
            raise ValueError(f"Invalid hash for {file}")
        part.replace(file)
        print("OK", file)


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
