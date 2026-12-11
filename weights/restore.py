"""Restore the pinned standalone GGUF from its Git LFS parts."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

here = Path(__file__).resolve().parent
manifest = json.loads((here / "manifest.json").read_text(encoding="utf-8"))
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, default=here.parent / "work/models" / manifest["file"])
output = parser.parse_args().output.resolve()

if output.exists():
    with output.open("rb") as stream:
        valid = hashlib.file_digest(stream, "sha256").hexdigest() == manifest["sha256"]
    if valid:
        print(output)
        raise SystemExit(0)
    raise SystemExit(f"Existing file differs from the pinned model: {output}")

for part in manifest["parts"]:
    path = here / part["file"]
    if not path.is_file() or path.stat().st_size != part["bytes"]:
        raise SystemExit(f"Missing or incomplete Git LFS part: {path.name}. Run git lfs pull.")

output.parent.mkdir(parents=True, exist_ok=True)
total = hashlib.sha256()
with NamedTemporaryFile(dir=output.parent, delete=False) as pending:
    temporary = Path(pending.name)
try:
    with temporary.open("wb") as pending:
        for part in manifest["parts"]:
            digest = hashlib.sha256()
            with (here / part["file"]).open("rb") as source:
                while chunk := source.read(8 * 1024 * 1024):
                    digest.update(chunk)
                    total.update(chunk)
                    pending.write(chunk)
            if digest.hexdigest() != part["sha256"]:
                raise ValueError(f"Checksum mismatch: {part['file']}")
    if temporary.stat().st_size != manifest["bytes"] or total.hexdigest() != manifest["sha256"]:
        raise ValueError("Reassembled GGUF checksum mismatch")
    temporary.rename(output)
finally:
    temporary.unlink(missing_ok=True)
print(output)
