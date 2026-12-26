"""Create a read-only VM optical disk containing one GGUF and the eight-case runner."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
CASE_NAMES = ("small", "skew", "faded", "mixed")


def write_media(model, iso_path):
    import pycdlib

    node = shutil.which("node")
    runner = WORK / "node_modules/playwright-core"
    if not node or not runner.is_dir():
        raise ValueError("Install Node.js and run npm ci --prefix work.")
    with model.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("Expected a GGUF file.")
    if iso_path.exists():
        raise FileExistsError(iso_path)
    iso_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=iso_path.parent) as scratch:
        tmp = Path(scratch)
        archive_path = tmp / "tools.zip"
        with ZipFile(archive_path, "w", ZIP_DEFLATED, compresslevel=1) as archive:
            archive.write(node, "node.exe")
            archive.write(WORK / "windows-pilot/full.cjs", "pilot-kit/full.cjs")
            for name in ("rehearse.cjs", "check-ocr-challenge.py", "targets.json"):
                archive.write(WORK / "pilot-kit" / name, f"pilot-kit/{name}")
            for file in (WORK / "pilot-kit/ocr-truth").iterdir():
                archive.write(file, f"pilot-kit/ocr-truth/{file.name}")
            for name in ("server.py", "document_modules.py", "phrase_index.py", "indirect.py", "layout_modules.py", "discovery.py", "form_learning.py", "org_memory.py", "registry_sync.py", "evidence.py", "resource_dispatch.py", "foundry.py", "hub.py", "media.py", "handwriting.py", "locate.onnx", "reading.onnx",
                         "form_fields.py", "word_hints.py", "russian_words.json", "lines.onnx", "norwegian.onnx", "norway_open_data.py",
                         "norway_graph.py", "security.py", "salmon-4b.json", "start.ps1", "index.html", "app.js", "model_contract.py"):
                archive.write(ROOT / "outputs/redactor" / name, f"app/{name}")
            for variant in CASE_NAMES:
                for name in ("document.pdf", "photo.jpg"):
                    archive.write(ROOT / "outputs/redactor/pilot/Challenges" / variant / name,
                                  f"Pilot/Challenges/{variant}/{name}")
            for file in runner.rglob("*"):
                if file.is_file():
                    archive.write(file, Path("node_modules/playwright-core") / file.relative_to(runner))

        parts = []
        digest = hashlib.sha256()
        with model.open("rb") as source:
            while data := source.read(8 * 1024**2):
                part = tmp / f"model.{len(parts):03}"
                parts.append(part)
                with part.open("wb") as stream:
                    for _ in range(224):
                        stream.write(data)
                        digest.update(data)
                        if stream.tell() >= 1792 * 1024**2 or not (data := source.read(8 * 1024**2)):
                            break
        manifest = tmp / "candidate.json"
        manifest.write_text(json.dumps({"sha256": digest.hexdigest(), "bytes": model.stat().st_size,
                                        "parts": [part.name for part in parts]}, indent=2), encoding="utf-8")
        iso = pycdlib.PyCdlib()
        iso.new(interchange_level=3, joliet=3, vol_ident="SALMON_QA")
        files = [ROOT / "training/Run-QA.cmd", ROOT / "training/guest_qa.ps1", archive_path, manifest, *parts]
        for index, file in enumerate(files, 1):
            iso.add_file(str(file), f"/FILE{index}.BIN;1", joliet_path=f"/{file.name}")
        staged = tmp / "candidate.iso"
        iso.write(str(staged))
        iso.close()
        staged.rename(iso_path)
    print(f"{iso_path} SHA256={digest.hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gguf", type=Path)
    parser.add_argument("iso", type=Path)
    args = parser.parse_args()
    write_media(args.gguf.resolve(), args.iso.resolve())
