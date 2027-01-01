# Dependency & License Audit Matrix (Public Alpha Prep)

**Status:** `PENDING_DEPENDENCY_AUDIT` — root `LICENSE` and `packs/LICENSE` files are **intentionally omitted** pending a dedicated licensing decision by the project owner.  
**Automated check:** `python3 -B tools/license_audit.py --check` (or `--json`).

---

## 1. Core Runtime Dependencies (`outputs/redactor/requirements.txt`)

| Package | Version | License | Category | Notes |
|---|---|---|---|---|
| `PyMuPDF` | `1.28.2` | **AGPL-3.0 / Commercial** | Strong copyleft (dual) | Primary licensing constraint for distributing Salmon core |
| `Pillow` | `12.3.0` | `MIT-CMU` | Permissive | Image handling and pixel verification |
| `numpy` | `2.4.4` | `BSD-3-Clause` | Permissive | Matrix/polygon geometry and raster checks |
| `opencv-python` | `5.0.0.93` | `Apache-2.0` | Permissive | Geometry, video, and ONNX (`opencv-python-headless==5.0.0.93` in CI; verify wheel notices) |

## 2. Optional Hub / Gateway / CI Dependencies (`evaluation/requirements-ci.txt`)

| Package | Version | License | Purpose |
|---|---|---|---|
| `cryptography` | `50.0.2` | `Apache-2.0 OR BSD-3-Clause` | `AES-256-GCM`, `PBKDF2`, `Ed25519` pack provenance signatures |
| `onnxruntime` | `1.32.0` | `MIT` | Local auxiliary ONNX detectors |
| `rapidfuzz` | `4.0.1` | `MIT` | Fuzzy entity matching in Hub/Foundry |
| `jsonschema` | `4.26.0` | `MIT` | Benchmark and contract JSON Schema validation in CI |
| `psutil` | `7.2.2` | `BSD-3-Clause` | Process RSS memory and resource telemetry in CI/diagnostics |

> Note: when building the Windows portable bundle, explicitly verify whether `cryptography` is bundled for Hub, Gateway, and pack-signature support without breaking minimal standalone Redactor operation.

## 3. Windows Portable Bundle Components (`package_windows.py` / `THIRD_PARTY.txt`)

| Component | License | Notice File |
|---|---|---|
| Python 3.12.10 embeddable | `PSF-2.0` | `runtime/python/Lib/site-packages/*.dist-info` |
| Microsoft VC++ x64 app-local CRT | Proprietary redistributable | Referenced in `THIRD_PARTY.txt` |
| `llama.cpp` b13146 Vulkan | `MIT` | `docs/portable-build/licenses/llama.cpp.txt`, `LICENSE-LLVM-OpenMP` |
| `Qwen3-4B` + Salmon LoRA v4 | `Apache-2.0` | `salmon-4b.json`, `THIRD_PARTY.txt` |
| `tesseract-ocr/tessdata_fast` (`eng`, `nor`, `rus`) | `Apache-2.0` | `docs/portable-build/licenses/Tesseract-tessdata.txt` |
| `YuNet` (`yunet.onnx`) | `MIT` | `docs/portable-build/licenses/YuNet.txt` |
| `YOLOX-tiny` plate detector (`plates.onnx`) | `Apache-2.0` | `docs/portable-build/licenses/YOLOX-tiny-attribution.md` |
| `FFmpeg` Essentials 9.1 | **GPL-3.0 / LGPL-2.1+** (depends on build flags) | `FFmpeg-LICENSE`, `FFmpeg-README.txt` (`ffmpeg.exe -buildconf`) |
| `packs/*.salmonpack.json` (3 packs) | `PENDING_DEPENDENCY_AUDIT` | Requires project-owner sign-off |

---

## 4. Evaluated Research Candidates (Not Bundled — Deferred Licensing Clearance)

Evaluated exclusively on the isolated research branch `origin/research/norway-document-intelligence` (`b3bbcc2cf9ffa78fa6f985405512cb8230f5da54`); **zero weights or upstream code from these candidates are included in Salmon**:

| Candidate | Evaluated Revision | Declared Upstream Terms | Unresolved Redistribution & Packaging Blockers |
|---|---|---|---|
| `rizzo-pii-0.3B` (CPU ONNX NER) | HF `8cc0815c` / GitHub `2f3fc39d` (`1,265.2 MB`) | `MIT` model card & `onnx_ner.py` source; `AGPL-3.0` upstream desktop binaries | Exclude AGPL binaries; clarify redistribution terms for derived ONNX exports, Gemma-derived tokenizer chain, training-data mixture, DeepMount rights, Ai4Privacy attribution, and Llama-related clauses before any bundling |
| `privaite-pii-minilm` (int8 ONNX) | HF `e5f6a01d` / PrivAiTe `105dac77` (`135.2 MB`) | `BSD-3-Clause` model card & PrivAiTe wrapper | Retain copyright, disclaimer, and non-endorsement clauses; audit base tokenizer/training provenance and validate standalone ONNX parity if stripped from PrivAiTe + Presidio |
| `GLiNER multi PII` (reference arm) | HF `1fcf13e8` (`1,155.9 MB`) | `Apache-2.0` | Auxiliary `mDeBERTa` tokenizer terms require separate check; reference arm only (not selected) |

---

## 5. Decision Matrix for the Project Owner

| Option | Salmon Core | Declarative `packs/` | Impact on Commercial Strategy |
|---|---|---|---|
| **Option 1 (recommended for open-source distribution without a paid PyMuPDF license)** | `GNU AGPL-3.0` | `Apache-2.0` (declarative rules/data separated from core engine) | Full compatibility with `PyMuPDF` AGPL-3.0; protects core against proprietary forks; compatible with paid support/integration subscriptions and dual licensing |
| **Option 2 (permissive `Apache-2.0` / `MIT` core)** | `Apache-2.0` | `Apache-2.0` | Requires **either** an Artifex commercial `PyMuPDF` distribution agreement (subject to legal counsel review) **or** replacing/isolating `PyMuPDF` behind a permissive PDF backend (e.g., `pypdfium2` BSD/Apache) |

**Pre-Public-Alpha Checklist:** inspect `ffmpeg.exe -buildconf` flags in the Windows portable archive, confirm `Qwen3.txt` presence under `docs/portable-build/licenses/` (fetched at build time via `NOTICE_URLS`), and confirm that `packs/` are distributed as standalone declarative JSON artifacts.
