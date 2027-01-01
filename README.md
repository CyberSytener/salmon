# Salmon — Private Context Engine & NDA AI Privacy Gateway

Local corporate knowledge layer and privacy gateway positioned between an organization's documents and external LLM providers, enabling AI-assisted analysis inside isolated NDA workspaces without uncontrolled disclosure of sensitive data. The local PDF, photo, and video redaction tool **Redactor**, source code, packaging scripts, and verification suites live in [outputs/redactor](outputs/redactor). [Work Plan (.docx)](outputs/product-roadmap.docx) · [Vision & Roadmap](docs/SALMON_VISION_ROADMAP.md) · [Threat Model](docs/THREAT_MODEL.md)

## NDA Space & AI Privacy Gateway Architecture

- **Isolated workspaces (`nda_workspaces`):** dedicated client matters with per-workspace disclosure policies (`STRICT_NDA`, `STANDARD_PII`, `LOCAL_ONLY`), policy version history (`nda_policy_history`), encrypted NDA custom-term dictionaries, and workspace ACL enforcement across search, SQL (`TEMP VIEW` + `set_authorizer`), exports, and pseudonym rehydration.
- **Encryption and access control:** `AES-256-GCM` + `HMAC-SHA256` blind index, DPAPI/PBKDF2 key envelope, in-memory key lock (`HTTP 423`), master-key rotation, encrypted backups, single-use download tickets, CSRF `Origin` checks, `REDACTOR_SECURE_DEFAULTS=1` hardened mode, and a tamper-evident `SHA-256` audit hash chain.
- **Request inspection and routing:** deterministic validators (tax IDs / Org.nr / IBAN / payment cards / email / contract IDs) + local **Salmon LoRA 4B** model hook, second-pass inspection of serialized outbound JSON, manual approval bound to payload `SHA-256`, global egress mode (`STRICT_ALLOWLIST` / `LOCAL_ONLY`), unified provider router (`local`, `mock`, `openai_compatible`, `gemini_openai`, `anthropic`), and multi-provider comparison (`/api/gateway/compare`).
- **Local OpenAI-compatible proxy:** `POST /v1/chat/completions` (JSON + SSE) with `Bearer slmn_...` authentication, grounded `[Source #N]` citation verification, exact local `Decimal` financial calculations in Foundry, and local pseudonym rehydration restricted to the authorized workspace.
- **Explicit limitations:** the system reduces identifier leakage risk and supports a strictly local `LOCAL_ONLY` mode, but it does not guarantee absolute anonymity or automatic legal compliance with every NDA or GDPR obligation; detailed scope and known constraints (CPython RAM buffers, SSD wear leveling, indirect re-identification) are documented in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Verification & Benchmarks (CI)

```bash
python3 -B evaluation/run_ci.py
```

The CI runner executes syntax checks on `outputs/redactor/app.js`, regression suites (`verify_security.py`, `verify_hub.py`, `verify_foundry.py`, `verify_gateway.py`, and PDF/Evidence/SAAP verifiers), unit tests in `evaluation/test_*.py`, the adversarial leakage benchmark [evaluation/gateway_leakage_bench.py](evaluation/gateway_leakage_bench.py) (1,050 disclosure probes), and the end-to-end pilot benchmark [evaluation/pilot_e2e_bench.py](evaluation/pilot_e2e_bench.py) (1,000 documents, 2 workspaces, 100 questions), as well as unassisted detection checks (`--suite detection`). Benchmark reports are written to `evaluation/results/gateway-leakage-1000.{json,md}` and `evaluation/results/pilot-e2e-1000.{json,md}`.

## Model Weights

The portable Windows build uses **Salmon LoRA 4B v4**. The repository stores its GGUF split across two Git LFS parts alongside the trainable PEFT adapter, tokenizer, and training manifest. The GGUF SHA-256 is `94af1faeffd21caeb806ec5c754682c9f5c0687cc219f46e6d0ea41fbd9891f3`. The packager verifies both the GGUF and adapter files, and the launcher verifies the GGUF digest before starting the model server. [Weights Manifest](weights/salmon-4b.json) · [PEFT Adapter](weights/salmon-4b/adapter)

```powershell
git lfs install
git lfs pull
python weights/restore.py --model salmon-4b
```

The script verifies the SHA-256 digest of each part and the reassembled file in `work/models`. To reproduce the earlier pilot with DeepSeek 8B, run `python weights/restore.py --model deepseek`. [DeepSeek Manifest](weights/manifest.json)

## Fine-Tuning the Model

To continue training Salmon, load the base `Qwen3-4B` checkpoint together with the adapter in `weights/salmon-4b/adapter`. The three base shard SHA-256 digests are recorded in the training log. [Training Log](weights/salmon-4b/training.json) · [Training, GGUF Export & Offline VM Acceptance](training/README.md)

## Running & Packaging

Install Python 3.12 dependencies and unpack `llama.cpp` and FFmpeg from the pinned links in the Redactor guide. OCR language packs and ONNX detectors reside under `work`. To launch from source on Windows, run `outputs/redactor/start.cmd`. To assemble the portable distribution, run `python outputs/redactor/package_windows.py`. The packager uses the unpacked FFmpeg binaries and the original `work/ffmpeg-essentials.zip` archive to bundle license notices. [Redactor Guide](outputs/redactor/README.md) · [Verified Portable Build Inventory](docs/portable-build/THIRD_PARTY.txt)

## Pilots

- [Pilot Set A/B](outputs/redactor/pilot/README.md)
- [Synthetic 2-Workspace Norwegian Accounting Pilot](outputs/redactor/pilot/nda-pilot/README.md)
- [OCR & Layout Challenge PDFs and Photos](outputs/redactor/pilot/Challenges/README.md)
- [Unattended Run on Six Source Files (historical snapshot)](outputs/pilot-offline-automatic/Отчёт.md)
- [Salmon LoRA v4 — Eight Unattended Exports & Three-Model 1,000-Document Comparison](evaluation/results/salmon-v4/README.md)
- [Earlier Verification of Eight Challenge Sources (historical snapshot)](outputs/pilot-ocr-challenges-label/Отчёт.md)

## Self-Diagnostics, CLI & Dependency License Audit

```bash
python3 -B tools/license_audit.py --check
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/diagnose.py
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/salmon_cli.py pilot-rehearsal
```

The minimal offline CLI [salmon_cli.py](outputs/redactor/salmon_cli.py) supports `diagnose`, `redact-pdf`, `gateway-prepare`, and `pilot-rehearsal` (emitting PII-free reports). Dependency license matrix (awaiting project owner sign-off, `PENDING_DEPENDENCY_AUDIT`): [DEPENDENCY_LICENSE_AUDIT.md](docs/architecture/DEPENDENCY_LICENSE_AUDIT.md).
