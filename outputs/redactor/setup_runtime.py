"""Bootstrap local runtime binaries (llama.cpp Vulkan, FFmpeg) and GGUF models (Qwen3-4B + Qwen3-Embedding-0.6B)."""

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "work"

LLAMA_URLS = (
    "https://github.com/ggml-org/llama.cpp/releases/download/b13146/llama-b13146-bin-win-vulkan-x64.zip",
)
FFMPEG_URLS = (
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
)
QWEN_LLM_URLS = (
    "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf",
    "https://huggingface.co/lmstudio-community/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf",
    "https://huggingface.co/bartowski/Qwen_Qwen3-4B-GGUF/resolve/main/Qwen_Qwen3-4B-Q4_K_M.gguf",
)
QWEN_EMBED_URLS = (
    "https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/main/Qwen3-Embedding-0.6B-Q8_0.gguf",
    "https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/main/Qwen3-Embedding-0.6B-Q4_K_M.gguf",
)


def sha256_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download_first(urls, destination, label):
    if destination.is_file() and destination.stat().st_size > 1024:
        print(f"[SKIP] {label} already present: {destination} ({destination.stat().st_size / 1024**2:.1f} MB)", flush=True)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    last_error = None
    for url in urls:
        try:
            existing = partial.stat().st_size if partial.is_file() else 0
            headers = {"User-Agent": "Salmon-Bootstrap/1.0"}
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"
            print(f"[GET] {label} <- {url}", flush=True)
            with urlopen(Request(url, headers=headers), timeout=60) as resp:
                mode = "ab" if getattr(resp, "status", 200) == 206 and existing > 0 else "wb"
                if mode == "wb":
                    existing = 0
                total_hdr = resp.headers.get("Content-Length")
                total = (int(total_hdr) + existing) if total_hdr and total_hdr.isdigit() else 0
                written = existing
                next_mark = written + 64 * 1024 * 1024
                with partial.open(mode) as out:
                    while chunk := resp.read(4 * 1024 * 1024):
                        out.write(chunk)
                        written += len(chunk)
                        if written >= next_mark:
                            pct = f" ({written * 100 / total:.0f}%)" if total else ""
                            print(f"  ... {written / 1024**2:.0f} MB{pct}", flush=True)
                            next_mark = written + 64 * 1024 * 1024
            partial.replace(destination)
            print(f"[OK] {label}: {destination} ({destination.stat().st_size / 1024**2:.1f} MB)", flush=True)
            return destination
        except (HTTPError, URLError, OSError) as err:
            last_error = err
            print(f"[WARN] {url} failed: {err}", flush=True)
            if partial.is_file() and isinstance(err, HTTPError) and err.code in (404, 416):
                partial.unlink(missing_ok=True)
    raise RuntimeError(f"Failed to download {label}: {last_error}")


def setup_llama():
    llama_dir = WORK / "llama"
    server_exe = llama_dir / "llama-server.exe"
    if server_exe.is_file():
        print(f"[SKIP] llama-server already unpacked: {server_exe}", flush=True)
        return
    archive = download_first(LLAMA_URLS, WORK / "llama-vulkan-x64.zip", "llama.cpp b13146 Vulkan")
    llama_dir.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            fname = Path(member.filename).name
            if fname and (fname.endswith((".exe", ".dll")) or "LICENSE" in fname.upper()):
                with zf.open(member) as src, (llama_dir / fname).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
    if not server_exe.is_file():
        raise RuntimeError("llama-server.exe was not found inside archive")
    print(f"[OK] Unpacked llama.cpp into {llama_dir}", flush=True)


def setup_ffmpeg():
    ff_dir = WORK / "ffmpeg"
    ffmpeg_exe = ff_dir / "ffmpeg.exe"
    ffprobe_exe = ff_dir / "ffprobe.exe"
    if ffmpeg_exe.is_file() and ffprobe_exe.is_file():
        print(f"[SKIP] FFmpeg already unpacked: {ffmpeg_exe}", flush=True)
        return
    archive = download_first(FFMPEG_URLS, WORK / "ffmpeg-essentials.zip", "FFmpeg Essentials")
    ff_dir.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as zf:
        for member in zf.infolist():
            fname = Path(member.filename).name.lower()
            if fname in ("ffmpeg.exe", "ffprobe.exe"):
                with zf.open(member) as src, (ff_dir / fname).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
    if not (ffmpeg_exe.is_file() and ffprobe_exe.is_file()):
        raise RuntimeError("ffmpeg.exe / ffprobe.exe missing after unpack")
    print(f"[OK] Unpacked FFmpeg into {ff_dir}", flush=True)


def setup_models(*, qwen_llm=True, qwen_embed=True, restore_deepseek=False):
    models_dir = WORK / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    if restore_deepseek:
        ds_target = models_dir / "DeepSeek-R1-0528-Qwen3-8B-Q4_K_M.gguf"
        if not ds_target.is_file():
            subprocess.run([sys.executable, "-B", str(ROOT / "weights/restore.py")], check=True)
    if qwen_llm:
        llm_path = download_first(QWEN_LLM_URLS, models_dir / "Qwen3-4B-Q4_K_M.gguf", "Qwen3-4B-Q4_K_M.gguf")
        if llm_path.open("rb").read(4) != b"GGUF":
            raise RuntimeError("Downloaded Qwen3-4B file is not a valid GGUF")
        print(f"[SHA256] Qwen3-4B-Q4_K_M.gguf = {sha256_file(llm_path)}", flush=True)
    if qwen_embed:
        emb_path = download_first(
            QWEN_EMBED_URLS, models_dir / "Qwen3-Embedding-0.6B-Q8_0.gguf", "Qwen3-Embedding-0.6B-Q8_0.gguf"
        )
        if emb_path.open("rb").read(4) != b"GGUF":
            raise RuntimeError("Downloaded Qwen3-Embedding file is not a valid GGUF")
        print(f"[SHA256] Qwen3-Embedding-0.6B-Q8_0.gguf = {sha256_file(emb_path)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-llama", action="store_true")
    parser.add_argument("--skip-ffmpeg", action="store_true")
    parser.add_argument("--skip-qwen", action="store_true")
    parser.add_argument("--skip-embed", action="store_true")
    parser.add_argument("--restore-deepseek", action="store_true")
    args = parser.parse_args()
    if not args.skip_llama:
        setup_llama()
    if not args.skip_ffmpeg:
        setup_ffmpeg()
    setup_models(
        qwen_llm=not args.skip_qwen,
        qwen_embed=not args.skip_embed,
        restore_deepseek=args.restore_deepseek,
    )
    print("Runtime bootstrap complete.", flush=True)


if __name__ == "__main__":
    main()
