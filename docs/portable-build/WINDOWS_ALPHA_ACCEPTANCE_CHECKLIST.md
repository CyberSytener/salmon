# Offline Windows Portable Alpha — Clean-Machine Acceptance Checklist

**Current Windows Execution Status:** **`PENDING`**  
*(Linux CI and staged portable-directory layout simulation passed on Ubuntu 24.04, but the Windows x64 bundle has **not** yet been built or executed on a clean Windows machine for this release candidate.)*

---

## 1. Build Host Prerequisites & Bundle Assembly (Online Windows x64 Build Host)

Run on a 64-bit Windows build machine with Python 3.12 x64, Git LFS, Visual Studio C++ x64 Redistributable (`Microsoft.VC143.CRT`), and staged resources in `work\`:

```powershell
git lfs install
git lfs pull
python weights\restore.py --model salmon-4b
python -B tools\license_audit.py --check
python -B outputs\redactor\package_windows.py --name "Redactor Windows RC"
```

Verify on the build host before copying to the air-gapped target:
- [ ] `outputs\Redactor Windows RC\portable.json` exists and records `"defaultModel": "models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf"` with SHA-256 `94af1faeffd21caeb806ec5c754682c9f5c0687cc219f46e6d0ea41fbd9891f3`.
- [ ] `outputs\Redactor Windows RC\licenses\Qwen3.txt`, `llama.cpp.txt`, `LICENSE-LLVM-OpenMP`, `Tesseract-tessdata.txt`, `YuNet.txt`, `YOLOX-tiny-attribution.md`, `FFmpeg-LICENSE`, `FFmpeg-README.txt`, and `THIRD_PARTY.txt` are present.
- [ ] `runtime\python\Lib\site-packages` contains only the 7 pinned wheels (`PyMuPDF 1.28.2`, `Pillow 12.3.0`, `numpy 2.4.4`, `opencv-python 5.0.0.93`, `cryptography 50.0.2`, `cffi 2.1.1`, `pycparser 3.12`).

---

## 2. Clean Air-Gapped Windows Target Verification (NIC Disabled / Windows Sandbox)

Copy `Redactor Windows RC` onto a clean 64-bit Windows 10/11 VM or Windows Sandbox (`Pilot\Sandbox.cmd`) with **all network adapters disabled** and **no system Python or Visual C++ Redistributable pre-installed**.

### Step 2.1 — Self-Diagnostics & Manifest Integrity
```bat
Diagnostics.cmd
runtime\python\python.exe -B app\salmon_cli.py diagnose --json
```
- [ ] `Diagnostics.cmd` exits with code `0` (`[OK]` for Python, LLM runtime, LLM weights SHA-256, OCR `rus`/`eng`/`nor`, YuNet, YOLOX-tiny, FFmpeg, FFprobe, Built-in Community Packs, Portable component sizes, Python dependencies including `cryptography`, and `diagnose.py`).
- [ ] `diagnose --json` reports `"ok": true`, `"containsPii": false`, `"telemetryRemote": false`, `"portableManifest": {"ok": true, "appFilesCount": 64, "missingAppFiles": [], "isPortableBundle": true}`, and all 5 `saapHooks` in `"DISABLED"` mode.

### Step 2.2 — Synthetic 2-Workspace Norwegian Accounting Pilot & Fail-Closed CLI
```bat
runtime\python\python.exe -B app\salmon_cli.py pilot-rehearsal --out C:\PilotOut
```
- [ ] `pilot-rehearsal` exits with code `0` and prints `"ok": true`, `"leaksDetected": 0`, `"pdfExportVerified": true`, `"auditChainValid": true`.
- [ ] Re-open `C:\PilotOut\fjord-bygg-redacted.pdf` and confirm 0 selectable text, 0 attachments (`factur-x.xml` stripped), 0 PDF `/Info` or XMP metadata, and solid black masks.
- [ ] Verify fail-closed CLI blocking: running `redact-pdf` without `--include-review` on a document with review items exits with code `2` (`"error": "UNRESOLVED_REVIEW"`) and writes no output file.

### Step 2.3 — Offline `LOCAL_ONLY` Egress & External Provider Lockout
```bat
Rules.cmd
```
*(Or `Start.cmd -CpuOnly` / `Start.cmd` with GPU to verify `llama-server.exe --offline` startup on `127.0.0.1:8869` and UI on `http://127.0.0.1:8870`.)*
- [ ] `GET http://127.0.0.1:8870/api/hub/security/status` reports `"egressMode": "LOCAL_ONLY"`.
- [ ] Attempting to switch egress mode away from `LOCAL_ONLY` (`POST /api/hub/security/egress` with `{"egressMode": "STRICT_ALLOWLIST"}`) is rejected with `HTTP 403` (`Offline alpha requires LOCAL_ONLY`).
- [ ] `GET /api/gateway/providers` lists `openai_compatible`, `gemini_openai`, and `anthropic` as `"enabled": false`, and attempting to enable any external provider via `POST /api/gateway/providers` is rejected with `HTTP 403` (`External providers disabled in offline alpha`).
- [ ] Attempting to trigger public-registry sync (`POST /api/hub/organizations/sync` with `{"action": "enable"}` or `{"action": "run"}`) is rejected with `HTTP 403`.
- [ ] Opening PDF, PNG, and MP4 fixtures from `Pilot\Cases\A` in Microsoft Edge (`http://127.0.0.1:8870`) succeeds offline, and exported PDF/PNG/MP4 artifacts pass `Pilot\Review.md` checks.

---

## 3. Sign-Off Record

| Field | Value |
|---|---|
| Candidate Git SHA | *(record exact SHA built)* |
| Windows Edition & Build | *(e.g., Windows 11 24H2 clean VM, NIC disconnected)* |
| CPU / GPU Mode Tested | *(CPU-only / Vulkan GPU)* |
| Cold-Start Model Load Time | *(seconds)* |
| Operator & Date | **`PENDING`** |
