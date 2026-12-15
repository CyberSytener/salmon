"""Download Cyrillic Handwriting Dataset v5 and NorHand v1 lines without running dataset code."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import sys
import zipfile

from get_notebooks import CHUNK, download

NO = "https://huggingface.co/datasets/Teklia/NorHand-v1-line/resolve/2725c76fe2bd2c0f100c641621e21f4887cbb26c/data/"
RU = "https://api.kaggle.com/v1/datasets/download/constantinwerner/cyrillic-handwriting-dataset?datasetVersionNumber=5"
FILES = [
    ("test.parquet", 37640003, "4a6c2ab7298459384c981aa145811494aacef9c76aa04ca6a2a5e5c1e500d9a8"),
    ("train.parquet", 538026176, "c999f41aa66e4658e5130d3677b4ad4462da1ac47c6e9de13a3062df73382f83"),
    ("validation.parquet", 48922445, "c0f84c649ad121dbbf7edc0bddae898a3ecd2b7b3413a2a5ea22dab9edae498b"),
    ("cyrillic.zip", 1623532905, "5412358edb0c5b0aefc468195433439b46d45ce95e8ce2f955c6713a97d2ce81"),
]


def fetch(root):
    root.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(8) as pool:
        for name, size, sha in FILES:
            dest = root/name
            url = RU if name.endswith(".zip") else NO+name
            if not dest.exists():
                part = dest.with_suffix(".part")
                with part.open("wb") as f:
                    f.truncate(size)
                jobs = [(url, part, i, min(i+CHUNK, size)-1) for i in range(0, size, CHUNK)]
                for count, _ in enumerate(pool.map(download, jobs), 1):
                    if count%10 == 0:
                        print(name, count, len(jobs), flush=True)
            else:
                part = dest
            with part.open("rb") as f:
                digest = hashlib.file_digest(f,"sha256").hexdigest()
            if sha and sha != digest:
                raise ValueError(f"Checksum mismatch for {name}")
            if name.endswith(".zip"):
                with zipfile.ZipFile(part) as z:
                    if z.testzip() is not None:
                        raise ValueError("Damaged archive")
            if part != dest:
                part.replace(dest)
            print(name, digest, flush=True)


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
