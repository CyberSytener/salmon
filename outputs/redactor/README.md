# Local File Redaction (Redactor)

Double-click `start.cmd`. The application opens at `http://127.0.0.1:8770`. Leave the launcher console open while working and press `Ctrl+C` in that window to stop the server. If the local LLM runtime (Salmon LoRA 4B / DeepSeek) is unavailable, Redactor starts with OCR, deterministic rules, object detectors, and manual masks. Model availability is shown in the top bar; restart the application after resolving any runtime issue to attach the local model.

1. In the **Search Profile** panel, select the categories to redact before sharing with an external recipient. The profile is stored locally in the browser. Open a PDF, photo, or video. Changing active categories re-evaluates the open file while preserving manual masks and edits.
2. Inspect detected regions and uncheck false positives. The search status indicator jumps directly to regions requiring manual review. Re-running detection targets those areas while preserving existing adjustments. To resize or reshape a finding, select it in the list and click **Edit Bounds**. For video, editing adds or updates a keyframe point on the current frame.
3. Download the sanitized copy. For video, enable **Keep Audio** only when the original audio track must be retained.

| Input | Processing | Output |
| --- | --- | --- |
| PDF up to 32 MB and 40 pages | Local LLM and deterministic rules detect sensitive text; scanned pages run through OCR. | Rasterized PDF with burned-in opaque masks and stripped structure/metadata |
| JPG and PNG up to 32 MB and 24 MP | ONNX detectors locate faces and license plates; OCR and local LLM locate sensitive text for solid fill. | PNG stripped of original metadata |
| H.264 MP4 up to 80 MB, 60 s, 1080p, up to 60 fps | Clips up to 360 estimated frames are inspected at export frame rate; longer clips are sampled at 6 fps with mask positions interpolated across intermediate frames on export. | MP4 with opaque masks by default; audio omitted unless explicitly enabled |

For video, coverage depends on object visibility and inter-frame motion. Inspect rapid movement, occlusions, and small targets across the entire timeline. When retained, the audio stream is copied unmodified.

All processing executes locally on `127.0.0.1`. Uploaded files are held in memory until the tab closes or 30 minutes of inactivity elapse. FFmpeg reads and encodes through temporary scratch files inside `work`, which are removed after processing completes.

## Running from Source

The Windows x64 portable bundle is staged in `Redactor Windows` next to the source checkout. To build a fresh bundle, run `python -B package_windows.py --name "Redactor Windows 2"` from `outputs/redactor` under 64-bit Python 3.12. The packager bundles local model weights and fetches the official embeddable Python distribution, pinned wheel packages, and third-party license texts. App-local Visual C++ x64 CRT DLLs are copied from a local Visual Studio redistributable directory (or an explicit `--vc-redist` path).

Install Python dependencies via `python -m pip install -r requirements.txt`. Local model weights, OCR language files, and native binaries reside in `work` adjacent to `outputs`. Preserve that directory layout when moving a development checkout.

| Resource | Target Path |
| --- | --- |
| [llama.cpp b13146 for Windows x64 Vulkan](https://github.com/ggml-org/llama.cpp/releases/tag/b13146) | `work\llama\llama-server.exe` plus archive DLLs |
| [Qwen3-4B GGUF weights (recommended base)](https://huggingface.co/Qwen/Qwen3-4B-GGUF) | `work\models\Qwen3-4B-Q4_K_M.gguf` |
| [Qwen3-Embedding-0.6B GGUF embeddings](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF) | `work\models\Qwen3-Embedding-0.6B-Q8_0.gguf` |
| [DeepSeek 8B GGUF weights (legacy pilot alternative)](https://huggingface.co/lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF) | `work\models\DeepSeek-R1-0528-Qwen3-8B-Q4_K_M.gguf` |
| [Tesseract fast language packs](https://github.com/tesseract-ocr/tessdata_fast) | `work\tessdata\eng.traineddata`, `rus.traineddata`, `nor.traineddata` |
| [YuNet face detector (OpenCV Zoo)](https://github.com/opencv/opencv_zoo/tree/47534e27c9851bb1128ccc0102f1145e27f23f98/models/face_detection_yunet) | Save `face_detection_yunet_2026may.onnx` as `work\media-models\yunet.onnx` |
| [YOLOX-tiny license plate detector](https://huggingface.co/Dominevo/dominevo-models/tree/97525ec7338a110d4303f500e9314ded8a29fbaa/plateDetection/yolox-tiny-plate/onnx) | Save `dominevo-yolox-tiny-plate.onnx` as `work\media-models\plates.onnx` |
| [FFmpeg Essentials for Windows](https://www.gyan.dev/ffmpeg/builds/) | `work\ffmpeg\ffmpeg.exe` and `work\ffmpeg\ffprobe.exe` |

Automated bootstrap of `llama.cpp`, `FFmpeg`, `Qwen3-4B`, and `Qwen3-Embedding-0.6B`:

```powershell
python -B setup_runtime.py
```

Self-verification suites (run from `outputs/redactor`):

```powershell
python -B verify.py
python -B verify_media.py
python -B verify_hub.py
python -B verify_foundry.py
python -B verify_security.py
python -B verify_gpu_stack.py
```

## Unified Ontology, Foundry Studio, RBAC & CryptoVault (`hub.py`, `foundry.py`, `security.py`)

The **Ontology · AIP** workbench in the top bar (or CLI `python -B hub.py ...`) opens a local operational console backed by `work\knowledge.db`:
- **Connectors and ingestion:** `PDF`, `DOCX`, `XLSX`, `CSV/TSV`, `EML` (with recursive attachment extraction), `HTML`, `JSON/JSONL`, `MD/TXT`, `ZIP`, photos, video, audio, watched local folders (`auto-watch`), web URLs (with SSRF protection), and SSL IMAP.
- **Foundry Domain Ontology & MDM:** automatic materialization of `Contract`, `Invoice`, `Payment`, `Counterparty` (MDM keyed on tax ID / `Org.nr` / `VAT`), `Obligation`, and `Incident` objects; automated payment reconciliation, action proposals (`ontology_actions`), zero-copy virtual tables (`.csv/.tsv/.jsonl/.sqlite`), read-only SQL sandbox with C-level authorizer enforcement (`sqlite3.set_authorizer`), HyperAuto pipelines, and an in-memory what-if simulator.
- **At-rest encryption & Zero-Trust RBAC (`security.py`):** binary `source_blobs` and sensitive database columns are encrypted with **AES-256-GCM** (OpenSSL / Windows CNG `bcrypt.dll`) paired with an **HMAC-SHA256** blind index, leaving zero plaintext PII in FTS5 indexes or on disk. The master key is wrapped via **Windows DPAPI** or a **PBKDF2-HMAC-SHA256 (600,000 iterations)** passphrase and can be purged from RAM (`LOCK`, `HTTP 423`) while `DECLASSIFIED` views remain queryable. Role-based access control (`ADMIN`, `ANALYST`, `AUDITOR`, `CONTRACTOR`) isolates external contractors inside the `DECLASSIFIED` boundary (`HTTP 403` + `RBAC_DENIED` entries in `audit_log`).

## Customer & Document IDs in Tables

Enable the **Document Number / ID** category. Redactor inspects adjacent cells in all four cardinal directions around recognized field labels. On scanned tables, an auxiliary OCR pass runs on a grid-line-suppressed copy. Verify masks manually whenever multiple numbers appear in close proximity. [Supported labels and evaluation results](../../evaluation/small-qwen/SPATIAL.md).

## Custom Dictionaries

Enable the target text category in the Search Profile, select that category under **Dictionaries**, and enter terms and exceptions one per line, then click **Apply**. Session lists persist until the browser tab reloads; adding an exception does not retroactively remove masks already placed. [Examples and invoice evaluation](../../evaluation/small-qwen/DICTIONARY.md).

## Indirect Quasi-Identifiers

Enable **Other Sensitive Data** in the Search Profile. When an age or birth year co-occurs near a job title and location or organization mention, Redactor flags the combination for operator review. Check the box to mask the age/birth-year span and inspect surrounding context before export. [Examples, limitations, and BRREG evaluation](../../evaluation/small-qwen/INDIRECT.md).

## Fuzzy Name Variants on Scans and Photos

Under **Dictionaries**, select **Full Name**, add known names, and enable **Suggest Similar Names on Scans**. Cross-check every suggestion against the original image and confirm the required masks. [Matching conditions and BRREG name evaluation](../../evaluation/small-qwen/VARIANTS.md).

When no name is detected on a photo and variant checking is enabled, Redactor may propose a two-line light-on-dark caption region for review. Compare the suggestion against the original photo before exporting. [Examples and limitations](../../evaluation/small-qwen/PHOTO_NAMES.md).

On light-background JPG and PNG forms, a secondary pass checks for names on a line- and dot-suppressed copy. Enable name suggestions and confirm valid boxes. [Export evaluation on XFUND forms](../../evaluation/small-qwen/XFUND.md).

For small printed names on photos, inspect lateral mask edges; Redactor can extend tight boxes along connected glyph strokes. [Calibration and multilingual evaluation](../../evaluation/small-qwen/MARGINS.md).
