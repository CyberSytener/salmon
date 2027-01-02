# Dependency & License Audit Matrix (Public Alpha Prep)

**Status:** `PENDING_DEPENDENCY_AUDIT` — root `LICENSE` and `packs/LICENSE` files are **intentionally omitted** pending a dedicated licensing decision by the project owner. No license selection has been made on the owner's behalf.  
**Automated check:** `python3 -B tools/license_audit.py --check` (or `--json`).

---

## 1. Core & Portable Runtime Python Wheels (`requirements.txt` + `package_windows.py`)

`package_windows.py` installs these exact 7 binary wheels with `--no-deps --only-binary=:all:` into `runtime/python/Lib/site-packages`:

| Package | Pinned Version | Declared License | Category | Bundled in Windows Alpha | Notes |
|---|---|---|---|---|---|
| `PyMuPDF` | `1.28.2` | **AGPL-3.0 / Commercial** | Strong copyleft (dual) | Yes | Primary licensing constraint for distributing Salmon core |
| `Pillow` | `12.3.0` | `MIT-CMU` | Permissive | Yes | Image handling and pixel verification |
| `numpy` | `2.4.4` | `BSD-3-Clause` | Permissive | Yes | Matrix/polygon geometry and raster checks |
| `opencv-python` | `5.0.0.93` | `Apache-2.0` | Permissive | Yes | Geometry, video, and ONNX (`opencv-python-headless==5.0.0.93` in Linux CI; verify wheel notices) |
| `cryptography` | `50.0.2` | `Apache-2.0 OR BSD-3-Clause` | Permissive | Yes | `AES-256-GCM`, `PBKDF2`, `Ed25519` pack provenance signatures |
| `cffi` | `2.1.1` | `MIT-0` | Permissive | Yes | Pinned CPython FFI runtime required by `cryptography==50.0.2` |
| `pycparser` | `3.12` | `BSD-3-Clause` | Permissive | Yes | Pinned C header parser required by `cffi==2.1.1` |

## 2. Non-Bundled Development / CI Dependencies (`evaluation/requirements-ci.txt`)

| Package | Pinned Version | Declared License | Purpose |
|---|---|---|---|
| `opencv-python-headless` | `5.0.0.93` | `Apache-2.0` | Headless OpenCV substitute for Linux CI runners |
| `onnxruntime` | `1.32.0` | `MIT` | Optional local auxiliary ONNX runtime |
| `rapidfuzz` | `4.0.1` | `MIT` | Optional fuzzy entity matching helper |
| `jsonschema` | `4.26.0` | `MIT` | Benchmark and contract JSON Schema validation in CI |
| `psutil` | `7.2.2` | `BSD-3-Clause` | Process RSS memory and CPU telemetry in CI/diagnostics |

## 3. Windows Portable Bundle Binaries & Assets (`package_windows.py` / `THIRD_PARTY.txt`)

| Component | Declared License | Notice / Provenance File | Redistribution Notes |
|---|---|---|---|
| Python 3.12.10 embeddable (`amd64`) | `PSF-2.0` | `THIRD_PARTY.txt`, `runtime/python/Lib/site-packages/*.dist-info` | Official python.org embeddable ZIP |
| Microsoft VC++ x64 app-local CRT (`msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`) | Proprietary redistributable | Referenced in `THIRD_PARTY.txt` | Verify redistribution eligibility under Visual Studio license terms |
| `llama.cpp` b13146 Vulkan (`llama-server.exe` + `ggml-*.dll`) | `MIT` (+ LLVM OpenMP runtime notice) | `licenses/llama.cpp.txt`, `licenses/LICENSE-LLVM-OpenMP` | Invoked as local loopback subprocess (`--offline`) |
| `Qwen/Qwen3-4B` + Salmon LoRA 4B v4 (`Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf` + PEFT adapter) | `Apache-2.0` (base Qwen3-4B) | `licenses/Qwen3.txt` (fetched at build via `NOTICE_URLS`), `salmon-4b.json`, `THIRD_PARTY.txt` | Note: committed `docs/portable-build/portable.json` still reflects an older DeepSeek snapshot and must be regenerated when `package_windows.py` runs on Windows |
| `tesseract-ocr/tessdata_fast` (`eng`, `nor`, `rus`) | `Apache-2.0` | `licenses/Tesseract-tessdata.txt` | Bundled under `resources/tessdata/` |
| `YuNet` (`yunet.onnx`) | `MIT` | `licenses/YuNet.txt` | OpenCV Zoo face detection ONNX model |
| `YOLOX-tiny` plate detector (`plates.onnx`) | `Apache-2.0` | `licenses/YOLOX-tiny-attribution.md` | License plate detection ONNX model |
| `FFmpeg` 9.1 Essentials (`ffmpeg.exe`, `ffprobe.exe`, gyan.dev build) | **`GPL-3.0`** (verified in `docs/portable-build/licenses/FFmpeg-README.txt`, commit `74e4393595`, includes `libx264`/`libx265`/`libxvid`) | `licenses/FFmpeg-LICENSE`, `licenses/FFmpeg-README.txt` | Invoked strictly as an external CLI subprocess (not linked into Python), but distributing GPL-3.0 binaries requires complying with GPLv3 §6 corresponding-source obligations for FFmpeg (`74e4393595`) or substituting an LGPL-only FFmpeg build |
| `packs/*.salmonpack.json` (3 packs) | `PENDING_DEPENDENCY_AUDIT` | Declarative JSON artifacts under `app/packs/` | Awaits project-owner license selection |

---

## 4. Evaluated Research Candidates (Not Bundled — Deferred Licensing Clearance)

Evaluated exclusively on the isolated research branch `origin/research/norway-document-intelligence`; **zero weights or upstream code from these candidates are included in Salmon**:

| Candidate | Evaluated Revision | Declared Upstream Terms | Unresolved Redistribution & Packaging Blockers |
|---|---|---|---|
| `rizzo-pii-0.3B` (CPU ONNX NER) | HF `8cc0815c` / GitHub `2f3fc39d` (`1,265.2 MB`) | `MIT` model card & `onnx_ner.py` source; `AGPL-3.0` upstream desktop binaries | Exclude AGPL binaries; clarify redistribution terms for derived ONNX exports, Gemma-derived tokenizer chain, training-data mixture, DeepMount rights, Ai4Privacy attribution, and Llama-related clauses before any bundling |
| `privaite-pii-minilm` (int8 ONNX) | HF `e5f6a01d` / PrivAiTe `105dac77` (`135.2 MB`) | `BSD-3-Clause` model card & PrivAiTe wrapper | Retain copyright, disclaimer, and non-endorsement clauses; audit base tokenizer/training provenance and validate standalone ONNX parity if stripped from PrivAiTe + Presidio |
| `GLiNER multi PII` (reference arm) | HF `1fcf13e8` (`1,155.9 MB`) | `Apache-2.0` | Auxiliary `mDeBERTa` tokenizer terms require separate check; reference arm only (not selected) |

---

## 5. Owner Licensing Options (For Legal / Owner Decision Only)

| Option | Salmon Core | Declarative `packs/` | Trade-Offs Requiring Owner Decision |
|---|---|---|---|
| **Option A (`AGPL-3.0` core)** | `GNU AGPL-3.0` | `Apache-2.0` (separate declarative rule data) | Compatible with `PyMuPDF` AGPL-3.0 without commercial Artifex fees; FFmpeg GPL-3.0 binary still requires GPLv3 §6 corresponding-source compliance if redistributed in binary bundles |
| **Option B (Permissive `Apache-2.0` / `MIT` core)** | `Apache-2.0` | `Apache-2.0` | Incompatible with redistributing `PyMuPDF` under AGPL-3.0 unless an Artifex commercial agreement is obtained or `PyMuPDF` is replaced/isolated; FFmpeg binary distribution obligations remain separate |

**Pre-Distribution Checklist for Project Owner:**
1. Select and approve root `LICENSE` and `packs/LICENSE` after reviewing `PyMuPDF` (`AGPL-3.0` vs. commercial) and `FFmpeg 9.1-essentials` (`GPL-3.0` source-offer requirement vs. LGPL-only FFmpeg build).
2. Re-run `package_windows.py` on Windows x64 so `licenses/Qwen3.txt` is archived alongside `licenses/` (replacing legacy `DeepSeek.txt`) and `docs/portable-build/portable.json` reflects the `Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf` SHA-256 (`94af1faeffd21caeb806ec5c754682c9f5c0687cc219f46e6d0ea41fbd9891f3`).
