"""Build the Windows x64 pilot bundle from the local app and model resources."""

import argparse
import hashlib
import json
import os
import shutil
import platform
import subprocess
import sys
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


APP = Path(__file__).resolve().parent
OUTPUTS = APP.parent
WORK = OUTPUTS.parent / "work"
CACHE = WORK / "windows-build"
PYTHON_ARCHIVE = "python-3.12.10-embed-amd64.zip"
PYTHON_URL = f"https://www.python.org/ftp/python/3.12.10/{PYTHON_ARCHIVE}"
APP_FILES = ("app.js", "diagnose.py", "foundry.py", "hub.py", "index.html", "media.py", "nda_gateway.py", "norway_open_data.py", "norway_graph.py", "registry_snapshot.py", "registry_index.py", "public_links.py", "gleif_snapshot.py", "security.py", "server.py", "document_modules.py", "phrase_index.py", "indirect.py", "layout_modules.py", "discovery.py", "form_learning.py", "org_memory.py", "registry_sync.py", "evidence.py", "evidence_contract.py", "pdf_verify.py", "salmon_cli.py", "salmon_packs.py", "einvoice.py", "saap_hooks.py", "perf_metrics.py", "resource_dispatch.py", "model_contract.py",
             "setup_runtime.py", "salmon-4b.json", "start.ps1", "requirements.txt", "verify.py", "verify_foundry.py", "verify_gateway.py",
             "verify_dictionary.py", "verify_indirect.py", "verify_photo_names.py", "verify_spatial.py", "verify_variants.py",
             "verify_alpha_workflow.py", "verify_pdf_export.py", "verify_evidence_contract.py", "verify_saap_and_packs.py",
             "handwriting.py", "locate.onnx", "reading.onnx", "form_fields.py", "lines.onnx", "norwegian.onnx", "word_hints.py",
             "russian_words.json", "verify_reading.py", "verify_gpu_stack.py", "verify_hub.py", "verify_media.py", "verify_norway.py", "verify_security.py")
SALMON = json.loads((APP / "salmon-4b.json").read_text(encoding="utf-8"))
MODEL = "models/" + SALMON["file"]
ADAPTER_ROOT = APP.parents[1] / "weights/salmon-4b"
VC_DLLS = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
RESOURCE_FILES = (
    MODEL, "llama/llama-server.exe", "ffmpeg/ffmpeg.exe", "ffmpeg/ffprobe.exe",
    "media-models/yunet.onnx", "media-models/plates.onnx", "tessdata/eng.traineddata",
    "tessdata/nor.traineddata", "tessdata/rus.traineddata",
)
NOTICE_URLS = {
    "llama.cpp.txt": "https://raw.githubusercontent.com/ggml-org/llama.cpp/b13146/LICENSE",
    "Qwen3.txt": "https://huggingface.co/Qwen/Qwen3-4B/resolve/main/LICENSE",
    "Tesseract-tessdata.txt": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/LICENSE",
    "YuNet.txt": ("https://raw.githubusercontent.com/opencv/opencv_zoo/"
                  "47534e27c9851bb1128ccc0102f1145e27f23f98/models/face_detection_yunet/LICENSE"),
    "YOLOX-tiny-attribution.md": ("https://huggingface.co/Dominevo/dominevo-models/resolve/"
                                  "97525ec7338a110d4303f500e9314ded8a29fbaa/THIRD_PARTY_MODELS.md"),
}


def cache_download(url, target):
    if not target.is_file():
        partial = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(url, timeout=30) as response, partial.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        partial.replace(target)
    return target


def package_runtime(bundle):
    runtime = bundle / "runtime" / "python"
    runtime.mkdir(parents=True)
    archive = cache_download(PYTHON_URL, CACHE / PYTHON_ARCHIVE)
    with ZipFile(archive) as source:
        source.extractall(runtime)
    paths = runtime / "python312._pth"
    paths.write_text("python312.zip\n.\nLib\\site-packages\n..\\..\\app\n", encoding="ascii")
    pending = CACHE / "wheels"
    pip = [sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir"]
    pins = ["-r", str(APP / "requirements.txt")]
    subprocess.run(pip + ["download", "--only-binary=:all:", "--dest", str(pending)] + pins, check=True)
    subprocess.run(pip + ["install", "--no-index", "--find-links", str(pending), "--no-compile",
                          "--target", str(runtime / "Lib" / "site-packages")] + pins, check=True)
    return runtime / "python.exe"


def package_resources(bundle, model):
    names = list(RESOURCE_FILES)
    names.extend(f"llama/{path.name}" for path in sorted((WORK / "llama").glob("*.dll")))
    for name in names:
        target = bundle / "resources" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(model if name == MODEL else WORK / name, target)
    copied = bundle / "resources" / MODEL
    with copied.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SALMON["sha256"]:
            raise ValueError("Salmon GGUF SHA-256 mismatch")
    for relative, expected in SALMON["artifacts"].items():
        name = f"models/salmon-4b/{relative}"
        target = bundle / "resources" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ADAPTER_ROOT / relative, target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Salmon training artifact SHA-256 mismatch: {relative}")
        names.append(name)
    return [bundle / "resources" / name for name in names]


def find_vc_redist():
    program_files = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
    vswhere = program_files / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        return None
    result = subprocess.run(
        [str(vswhere), "-latest", "-prerelease", "-products", "*", "-requires",
         "Microsoft.VisualStudio.Component.VC.Redist.14.Latest", "-property", "installationPath"],
        capture_output=True, text=True, check=True,
    )
    if not result.stdout.strip():
        return None
    root = Path(result.stdout.strip()) / "VC" / "Redist" / "MSVC"
    candidates = root.glob("14.*/x64/Microsoft.VC143.CRT")
    return max(
        (folder for folder in candidates if all((folder / name).is_file() for name in VC_DLLS)),
        key=lambda folder: tuple(int(number) for number in folder.parent.parent.name.split(".")),
        default=None,
    )


def package_vc_runtime(bundle, source):
    files = []
    for folder in ("runtime/python", "resources/llama"):
        for name in VC_DLLS:
            path = bundle / folder / name
            shutil.copy2(source / name, path)
            files.append(path)
    return files


def package_notices(bundle):
    folder = bundle / "licenses"
    folder.mkdir()
    for name, url in NOTICE_URLS.items():
        shutil.copy2(cache_download(url, CACHE / name), folder / name)
    shutil.copy2(WORK / "llama" / "LICENSE-LLVM-OpenMP", folder)
    with ZipFile(WORK / "ffmpeg-essentials.zip") as source:
        for name in ("LICENSE", "README.txt"):
            member = next(item for item in source.namelist() if item.endswith(f"/{name}"))
            (folder / f"FFmpeg-{name}").write_bytes(source.read(member))
    (bundle / "THIRD_PARTY.txt").write_text(
        "Python 3.12.10: https://www.python.org/downloads/release/python-31210/\n"
        "Python dependencies and licenses: runtime/python/Lib/site-packages/*.dist-info.\n"
        "Visual C++ x64 app-local libraries: https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files\n"
        "PyMuPDF 1.28.2: https://pypi.org/project/PyMuPDF/1.28.2/\n"
        "PyMuPDF license options: https://pymupdf.io/licensing\n"
        "llama.cpp b13146: https://github.com/ggml-org/llama.cpp/releases/tag/b13146\n"
        "Salmon LoRA v4: resources/models/salmon-4b/training.json; base Qwen/Qwen3-4B (Apache-2.0).\n"
        "Tesseract language files: https://github.com/tesseract-ocr/tessdata_fast\n"
        "YuNet: https://github.com/opencv/opencv_zoo/tree/47534e27c9851bb1128ccc0102f1145e27f23f98/models/face_detection_yunet\n"
        "YOLOX-tiny plate detector: https://huggingface.co/Dominevo/dominevo-models/tree/97525ec7338a110d4303f500e9314ded8a29fbaa/plateDetection/yolox-tiny-plate\n"
        "FFmpeg 9.1 Essentials as supplied by https://www.gyan.dev/ffmpeg/builds/\n"
        "FFmpeg build configuration: resources/ffmpeg/ffmpeg.exe -buildconf\n"
        "FFmpeg licensing: https://ffmpeg.org/legal.html\n",
        encoding="utf-8",
    )


def write_manifest(bundle, binaries):
    components = {}
    for path in binaries:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        components[path.relative_to(bundle).as_posix()] = {"bytes": path.stat().st_size, "sha256": digest}
    manifest = {"defaultModel": MODEL, "platform": "Windows x64", "python": "3.12.10", "components": components}
    (bundle / "portable.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main():
    global WORK, CACHE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="Redactor Windows", help="New folder name under outputs")
    parser.add_argument("--vc-redist", type=Path, help="x64 Microsoft.VC143.CRT folder from Visual Studio")
    parser.add_argument("--resources", type=Path, default=WORK, help="Installed build resources and download cache")
    parser.add_argument("--model", type=Path, help="Exact released Salmon GGUF")
    args = parser.parse_args()
    WORK = args.resources.resolve()
    CACHE = WORK / "windows-build"
    model = args.model or WORK / MODEL
    name = args.name
    if name in ("", ".", "..") or name != Path(name).name:
        parser.error("--name must be a single directory name")
    destination = OUTPUTS / name
    if (sys.platform != "win32" or sys.version_info[:2] != (3, 12)
            or platform.machine().lower() not in {"amd64", "x86_64"}):
        raise SystemExit("Build this bundle with Python 3.12 x64 on Windows.")
    if destination.exists():
        raise SystemExit(f"Bundle already exists: {destination}. Choose a new --name.")
    vc = args.vc_redist or find_vc_redist()
    if vc is None or not all((vc / name).is_file() for name in VC_DLLS):
        raise SystemExit("Pass --vc-redist with the x64 Microsoft.VC143.CRT redistributable directory.")
    if not CACHE.resolve().is_relative_to(WORK):
        raise SystemExit(f"Build directory is outside the workspace: {CACHE.resolve()}")
    for name in RESOURCE_FILES:
        if not (model if name == MODEL else WORK / name).is_file():
            raise SystemExit(f"Missing resource: {WORK / name}")
    CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="package-", dir=CACHE) as stage:
        bundle = Path(stage) / "Redactor Windows"
        app = bundle / "app"
        app.mkdir(parents=True)
        for name in APP_FILES:
            shutil.copy2(APP / name, app)
        repo_packs = APP.parents[1] / "packs"
        if repo_packs.is_dir():
            target_packs = app / "packs"
            target_packs.mkdir(parents=True, exist_ok=True)
            for pf in sorted(repo_packs.glob("*.salmonpack.json")):
                shutil.copy2(pf, target_packs / pf.name)
            if (repo_packs / "README.md").is_file():
                shutil.copy2(repo_packs / "README.md", target_packs / "README.md")
        shutil.copy2(APP / "WINDOWS.md", bundle / "README.md")
        pilot = APP / "pilot"
        if pilot.is_dir():
            target = bundle / "Pilot"
            shutil.copytree(pilot, target, ignore=shutil.ignore_patterns("Results", "__pycache__"))
            (target / "Results").mkdir()
            shutil.copy2(pilot / "Results" / "README.txt", target / "Results")
        python = package_runtime(bundle)
        package_notices(bundle)
        resources = package_resources(bundle, model)
        crt = package_vc_runtime(bundle, vc)
        subprocess.run([str(python), "-B", "-c", "import cv2, numpy, pymupdf, server; from PIL import Image"],
                       cwd=bundle, check=True)
        write_manifest(bundle, [python, *resources, *crt])
        for name, launcher_args, closing in (
            ("Start.cmd", "%*", 'if not "%REDACTOR_EXIT%"=="0" pause'),
            ("Rules.cmd", "-WithoutModel -Port 8871 %*", 'if not "%REDACTOR_EXIT%"=="0" pause'),
            ("Diagnostics.cmd", "-Diagnose %*", "pause"),
        ):
            (bundle / name).write_text(
                '@echo off\nsetlocal\n'
                'set "PSModulePath=%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\Modules;%PSModulePath%"\n'
                'powershell.exe -NoProfile -ExecutionPolicy Bypass '
                f'-File "%~dp0app\\start.ps1" {launcher_args}\n'
                f'set "REDACTOR_EXIT=%ERRORLEVEL%"\n{closing}\nexit /b %REDACTOR_EXIT%\n',
                encoding="ascii",
            )
        bundle.rename(destination)
    print(destination)


if __name__ == "__main__":
    main()
