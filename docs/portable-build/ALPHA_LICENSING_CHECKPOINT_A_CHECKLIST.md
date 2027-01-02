# Offline Windows Alpha Licensing Closure — Checkpoint A Remediation Checklist

- **Baseline Frozen Alpha SHA:** `52203d5d826c459045f7cbdf5fd9f093d06fe81d` (`feat/nda-privacy-gateway` / `integration/alpha-release-candidate`)
- **Audit Report:** [`ALPHA_LICENSING_CHECKPOINT_A_AUDIT.md`](./ALPHA_LICENSING_CHECKPOINT_A_AUDIT.md)
- **Current Release Gate:** **`HOLD`** (external binary redistribution blocked until all items below are closed)

---

## Gate 1 — Owner & Legal Policy Decisions (Required Before Checkpoint B Code/License Changes)

- [ ] **1.1 Root & Community Pack License Grants:** Approve and authorize committing:
  - Root `LICENSE`: `AGPL-3.0-only` or `AGPL-3.0-or-later` for Salmon Core (`outputs/redactor/`, `training/`, `tools/`).
  - `packs/LICENSE`: `Apache-2.0` for declarative JSON Community Packs (`packs/*.salmonpack.json`).
  - External contribution policy (`CONTRIBUTING.md` with DCO or CLA before accepting external pull requests).
- [ ] **1.2 `salmon-4b` Training Dataset Provenance (`fc102860...`):** Inspect private local build logs for the **4 `--extra-verified` records** appended to the 160 synthetic records in `weights/salmon-4b/training.json` (`train_sha256 = fc1028608f065a9fea9dfa465d7b59d88a3308e3a6b2744d2c8d0093cdf1456e`):
  - Confirm in writing that all 4 records were 100% synthetic or owner-authored non-confidential text with zero third-party PII/NDA material; **OR**
  - Direct Engineering to re-run the 41-step LoRA fine-tune strictly on deterministic 160-row `training/make_synthetic.py` output (`sha256 = 8f5cacff...`).
- [ ] **1.3 `plates.onnx` & `yunet.onnx` Redistribution Disposition:**
  - Decide whether to **(a)** redistribute `plates.onnx` (`Dominevo/dominevo-models@97525ec7` / `open-lpr-models@aed0df35`, `Apache-2.0`) accompanied by `Apache-2.0.txt` and verbatim `NOTICE-open-lpr.txt` (acknowledging upstream's disclosure of unpublished unconsented real plate/face training photos), **(b)** disable automatic licence-plate detection in the external offline alpha (failing closed to manual review/redaction), or **(c)** fund/train a consent-clean replacement detector.
  - Record sign-off (or exclusion) for `yunet.onnx` (`MIT` model weights trained upstream on WIDER FACE).
- [ ] **1.4 FFmpeg Packaging Strategy:** Choose between:
  - **Option A (LGPLv2.1+):** Switch to a pinned LGPLv2.1+ Windows x64 FFmpeg build, archive its source tarball, and update `outputs/redactor/media.py:487` away from GPL-only `-c:v libx264`.
  - **Option B (GPLv3 Aggregate CLI):** Keep `-c:v libx264` using a pinned reproducible GPLv3 FFmpeg Windows x64 build and archive/distribute the **complete Corresponding Source** (FFmpeg + every statically linked library + build scripts) per GPLv3 §6.
- [ ] **1.5 Microsoft VC++ CRT & NumPy `delvewheel` CRT Policy:**
  - Confirm whether the Windows build machine holds a qualifying **GA (non-Preview) Visual Studio license** permitting app-local `msvcp140.dll` / `vcruntime140*.dll` redistribution, or choose an official `VC_redist.x64.exe` prerequisite instead.
  - Confirm comfort with upstream `numpy==2.4.4`'s `delvewheel`-bundled `msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll` (or direct Engineering to strip/relink against standard `msvcp140.dll`).

---

## Gate 2 — Checkpoint B Engineering Remediations (On Dedicated Remediation Branch)

- [ ] **2.1 Replace Intel IPP-Linked `opencv-python` Wheel (`CONFIRMED P0`):**
  - Build a reproducible Windows x64 wheel for `opencv-python-headless==5.0.0.93` (or `opencv-python==5.0.0.93`) from official OpenCV `5.0.0` source with `-DWITH_IPP=OFF -DWITH_ITT=OFF -DWITH_FFMPEG=OFF`.
  - Pin wheel SHA-256, archive OpenCV `5.0.0` source + build recipe, and verify `Intel IPP` and `opencv_videoio_ffmpeg*.dll` are completely absent.
- [ ] **2.2 Remediate FFmpeg Pinning & Source Compliance (`CONFIRMED P0`):**
  - Replace mutable `https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip` in `outputs/redactor/setup_runtime.py:22` with an immutable versioned URL + SHA-256 verification implementing Owner's **Option A** or **Option B** from Gate 1.4.
- [ ] **2.3 Fix VC++ Discovery in `package_windows.py` (`CONFIRMED P0`):**
  - Remove `-prerelease` from `vswhere.exe` in `outputs/redactor/package_windows.py:100` (or remove app-local VC++ copying if `VC_redist.x64.exe` prerequisite is selected in Gate 1.5).
- [ ] **2.4 Fix Model Metadata & Purge Retired DeepSeek Artifacts (`CONFIRMED P0`):**
  - Update `weights/salmon-4b/adapter/README.md` with `Apache-2.0` license metadata, attribution to `Qwen/Qwen3-4B@1cfa9a7208912126459214e8b04321603b3df60c`, prominent **Apache-2.0 §4(b) modification notice**, attested training provenance summary, and removal of local path `c:\Users\Exempel\...`.
  - Remove retired `weights/DeepSeek-R1-0528-Qwen3-8B-Q4_K_M-01..03.part`, `weights/manifest.json`, and `docs/portable-build/licenses/DeepSeek.txt`.
  - Implement Gate 1.3 disposition for `plates.onnx` (including verbatim `LICENSES/NOTICE-open-lpr.txt` + `Apache-2.0.txt` if retained).
- [ ] **2.5 Complete Bundle Notices, Hash Pinning, & Full `portable.json` Coverage (`CONFIRMED P1`):**
  - Pin SHA-256 hashes in `setup_runtime.py` for CPython embeddable ZIP, `llama.cpp` ZIP, FFmpeg ZIP, `tessdata_fast` files + immutable `LICENSE` commit (`88169441a5a6de8aa40939d709b3db1ab4270774`), media ONNX models, and all 7 `win_amd64` wheels (`pip download --require-hashes`).
  - Bundle full verbatim `AGPL-3.0` text (`licenses/AGPL-3.0.txt`), full 77,991-byte Pillow `LICENSE` (`libimagequant` `GPL-3.0-or-later`, `FriBiDi` `LGPL-2.1-or-later`, `FreeType` `FTL`, `IJG`), MuPDF/Tesseract/Leptonica notices, NumPy/OpenBLAS/LAPACK/GCC-exception notices, `cryptography`/OpenSSL `4.0.3` notices, `cffi` (`MIT-0`), `pycparser` (`BSD-3-Clause`), and dataset attributions for `app/{locate,reading,lines,norwegian}.onnx` & `app/russian_words.json` (**CC-BY-4.0** for Nasjonalbiblioteket *NorHand v1*, Zenodo `6542056`; **MIT** for `ai-forever/school_notebooks_{EN,RU}`; **CC0-1.0** for `cyrillic-handwriting-dataset`).
  - Extend `write_manifest()` in `outputs/redactor/package_windows.py` so `portable.json` records SHA-256 digests for **100% of distributed files** (`app/`, `runtime/`, `resources/`, `licenses/`, `THIRD_PARTY.txt`, `LICENSE`).
  - Add Corresponding Source archiving script producing an exact release companion archive (`Salmon-Core`, `PyMuPDF 1.28.2`, `MuPDF 1.28.2`, `OpenCV 5.0.0`, `Pillow 12.3.0`, `libimagequant 4.4.1`, `FriBiDi 1.0.16`, plus `FFmpeg` if Option B).
  - Extend `tools/license_audit.py --check` to enforce wheel/native binary notice and manifest invariants automatically in CI.

---

## Gate 3 — Clean Windows Host Build & Binary Verification (Windows Operator)

- [ ] **3.1 Clean Windows Packaging Run:** Build the portable bundle on a clean Windows 10/11 x64 host from the pinned remediation commit and regenerate `docs/portable-build/portable.json`.
- [ ] **3.2 Binary Compliance Attestations on Built ZIP:**
  - Verify `python.exe -c "import cv2; info = cv2.getBuildInformation(); assert 'ippicv' not in info.lower()"` and confirm `opencv_videoio_ffmpeg*.dll` is absent.
  - If app-local VC++ CRT DLLs are shipped, verify `Get-AuthenticodeSignature` = `Valid` (`Microsoft Corporation`) from a GA Visual Studio installation (no Preview builds).
  - Verify every file in the unpacked portable ZIP matches `portable.json` 1:1 with zero unlisted binaries or missing license files.
  - Verify the companion Corresponding Source archive hashes and reproduces the exact versions shipped in `portable.json`.
  - Execute `Salmon Check.cmd` (`--offline-ready` / `--pilot-check`) and synthetic PDF + image + MP4 redaction smoke tests with network adapters disabled.
