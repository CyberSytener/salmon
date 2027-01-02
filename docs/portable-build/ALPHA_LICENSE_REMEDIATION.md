# SALMON — Offline Alpha Licensing and Redistribution Remediation Plan

**Date:** 2027-01-02  
**Status:** PLANNED / distribution clearance pending; documentation only.  
**Frozen product and alpha baseline:** `52203d5d826c459045f7cbdf5fd9f093d06fe81d`  
**Research input:** [Gemini licensing and Windows alpha distribution audit](https://share.gemini.google/uPF7pCFn3Idq).  
**Related records:** [Dependency license inventory](../architecture/DEPENDENCY_LICENSE_AUDIT.md); [clean-machine acceptance checklist](WINDOWS_ALPHA_ACCEPTANCE_CHECKLIST.md).

## 1. Decision and scope

The objective is to clear a specific, downloadable Windows x64 offline alpha for external testing with fictional documents. Do not expand its feature set, enable Gateway external dispatch, enable experimental hooks, migrate the PDF engine, or merge Norway research into the release candidate.

The suggested licensing structure remains **AGPL-3.0 for the original SALMON core and Apache-2.0 for independently authored declarative Community Packs**. It is consistent with the project's free/open-source product direction and possible paid deployment and support services. It is not yet an owner-approved license grant. Confirm exact terms against the packaged dependency licenses and obtain owner approval before adding operative license texts. Retain existing third-party rights and attribution. Consult qualified counsel on unresolved legal interpretations, including model training-data rights, proprietary runtime redistribution, and future network-service obligations.

The existing candidate remains suitable for internal synthetic testing within its stated limits; no external distribution is authorized by this document. A no-charge or invitation-only alpha does not automatically waive redistribution conditions. Linux CI passing 22/22 regression and 4/4 detection checks is engineering evidence, not a licensing determination or Windows acceptance. No actual Windows bundle was inspected by Gemini.

### Evidence policy

Gemini investigated an inventory supplied in a prompt without repository access. Its 4 BLOCKED and 3 UNKNOWN classifications are useful risk flags, not verified findings of noncompliance in the actual bundle. Distinguish:

- **CONFIRMED:** exact repository code, artifact bytes, license text, version, hash, or reproducible binary inspection.
- **CONDITIONAL:** credible upstream evidence suggests a risk, but the exact shipped artifact or legal interpretation remains unverified.
- **UNKNOWN:** insufficient provenance or redistribution evidence.
- **CLEARED / EXCLUDED / HOLD:** a documented, reviewed release decision, not a result inferred from a package classifier.

Engineering work proceeds in three bounded checkpoints: inspect, minimally remediate, verify. Publish incremental checkpoints on a separate integration or licensing-readiness branch derived from the exact frozen SHA. Do not edit or fast-forward the frozen alpha/product branches without separate approval. Do not exchange proprietary training inputs or private documents with external research services.

## 2. Corrections from direct inspection of the pinned repository

The following findings are based on the actual source at the frozen SHA, not the research report's assumptions.

| Item | Direct evidence | Required follow-up |
|---|---|---|
| Tesseract | [package_windows.py](../../outputs/redactor/package_windows.py) lists `tessdata/{eng,nor,rus}.traineddata` in RESOURCE_FILES, not a standalone `tesseract.exe` or Tesseract DLL directory. [server.py](../../outputs/redactor/server.py) uses `page.get_textpage_ocr()`. | Inspect Tesseract/Leptonica and other native components within the exact PyMuPDF/MuPDF wheel. Do not build a standalone Tesseract distribution merely because the report assumed one exists. |
| YOLOX-tiny plate detector | The packager's notice already points to [Dominevo model revision 97525ec](https://huggingface.co/Dominevo/dominevo-models/tree/97525ec7338a110d4303f500e9314ded8a29fbaa/plateDetection/yolox-tiny-plate) and its [third-party attribution file](https://huggingface.co/Dominevo/dominevo-models/blob/97525ec7338a110d4303f500e9314ded8a29fbaa/THIRD_PARTY_MODELS.md). | Recover those exact notices, identify the actual `plates.onnx` digest and upstream weight/dataset chain, and confirm redistribution terms. The model source pointer is known; rights are not cleared. |
| YuNet | The packager pins the [OpenCV Zoo license revision 47534e2](https://github.com/opencv/opencv_zoo/tree/47534e27c9851bb1128ccc0102f1145e27f23f98/models/face_detection_yunet). | Verify the exact ONNX artifact against upstream, including the training-data provenance question. |
| Qwen3-4B Salmon LoRA v4 | [training.json](../../weights/salmon-4b/training.json) records three base shard SHA-256 values, source `Qwen/Qwen3-4B` at `main`, train and validation SHA-256 values, 164 train and 40 validation examples. [salmon-4b.json](../../outputs/redactor/salmon-4b.json) pins GGUF and adapter artifact hashes. [Training guide](../../training/README.md) documents synthetic generation of 160 train / 40 validation records and optional verified examples. | Match exact base files to immutable HF revision; prove provenance for the precise 164 training and 40 validation examples. Do not assume the extra four examples were synthetic or owner-cleared. Inspect actual local data under appropriate private access; publish compliance metadata, not protected raw data. |
| VC++ runtime | `find_vc_redist()` searches an installed Visual Studio `VC/Redist/MSVC` path and allows `-prerelease`; the packager also accepts an arbitrary `--vc-redist` source and copies three app-local DLLs. | Verify legitimate source, exact GA version, hashes, signatures and licensing eligibility; exclude non-redistributable or preview files. Do not claim arbitrary input directory is an authorized redistribution source. |
| FFmpeg | The packager copies locally staged `ffmpeg.exe` and `ffprobe.exe`; notices identify Gyan 9.1 Essentials (GPL-3.0, 74e4393595). | Obtain exact binaries, build configuration, complete corresponding source and notices or select a suitable replacement. Do not infer the CLI codec requirements until the code and real workflows are inspected. |
| Bundle manifest | `write_manifest()` hashes Python executable, resources and copied CRT files, not the complete installed wheel/native-file tree. | Produce a full release file manifest and reconciled SBOM; preserve existing model-hash guards. |

## 3. Checkpoint A — artifact and license evidence, read-only first (P0)

**Executor:** repository-enabled engineering agent. This is the first task; do not start compiling replacements before reporting verified findings.

1. Verify base SHA and worktree. Read the packager, runtime requirements, license audit, media/OCR code, training metadata, prior portable notices and actual resource staging manifests. Identify any tracked third-party files and weights, not just bundled ones.
2. Collect the exact CPython 3.12.10 embeddable x64 archive, Windows wheels and locally staged binaries/resources from authorized sources. Record URLs, version/revision, SHA-256, artifact filename, origin, file inventory, notice files, build metadata and linker/import evidence. Do not substitute a newer version silently or mark a Linux wheel as proof of a Windows wheel. If Windows execution or a local artifact is unavailable, record **UNKNOWN / next executor**.
3. Inspect the seven pinned wheels: `PyMuPDF==1.28.2`, `Pillow==12.3.0`, `numpy==2.4.4`, `opencv-python==5.0.0.93`, `cryptography==50.0.2`, `cffi==2.1.1`, `pycparser==3.12`. Extract `.dist-info` licenses, metadata, SBOMs where available, native binaries and DLL dependencies. Inspect exact PyMuPDF/MuPDF source pin, OpenCV IPP and bundled video DLL configuration, NumPy/OpenBLAS and any renamed CRT/quadmath components, Pillow/FreeType notices, cryptography/OpenSSL and Rust dependency notices, CFFI/libffi. Verify CPython's own bundled runtime notices. A source scanner alone cannot prove static linkage.
4. Inventory llama.cpp b13146 Vulkan/CPU, LLVM OpenMP, FFmpeg/FFprobe, VC++ DLL copies, all model artifacts and language data. Compare the staged paths to actual distributions and signatures/hashes. Inspect which OpenCV video APIs and FFmpeg encoders/filters are required by supported features.
5. Resolve model provenance using section 2 and local records. For every distributed model, capture license text, weight digest, original model version, base/derived chain, dataset terms and modification/quantization notice. Missing evidence is an explicit release hold for the affected artifact, not a guessed license. Inspect Community Packs for third-party copied rules or code and record their separability.
6. Output a per-artifact decision matrix with columns `component, exact artifact, digest, declared license, linked/bundled dependencies, evidence URI/path, obligations, uncertainty, disposition, next executor`. Include concise findings and a minimal next-patch plan. No final legal clearance in this checkpoint.

### Primary-source leads for verification

- [Artifex licensing](https://artifex.com/licensing) and [PyMuPDF licensing background](https://artifex.com/blog/pymupdf-acquired-by-artifex).
- [GNU AGPL text](https://www.gnu.org/licenses/agpl-3.0.html), especially sections 5, 6 and 13; distinguish AGPL-3.0-only from AGPL-3.0-or-later using the exact package.
- [FFmpeg licensing and compliance checklist](https://ffmpeg.org/legal.html) (LGPL/GPL configuration and corresponding source).
- [Microsoft Visual C++ redistribution documentation](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files).
- [Qwen3-4B base license](https://huggingface.co/Qwen/Qwen3-4B/blob/main/LICENSE) (Apache-2.0; pin actual base revision).
- [YuNet declared MIT license](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE) and [upstream provenance discussion #326](https://github.com/opencv/opencv_zoo/issues/326). The latter records an unresolved question about training data and weight redistribution; it does not establish that the declared MIT license is legally invalid.
- [OpenCV packaging](https://github.com/opencv/opencv-python), [BtbN FFmpeg builds](https://github.com/BtbN/FFmpeg-Builds), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Tesseract language data](https://github.com/tesseract-ocr/tessdata_fast).

Gemini's report is a research lead, not primary legal authority. Exact remote links and candidate replacement availability must be rechecked by the implementing agent.

## 4. Checkpoint B — smallest necessary remediation (conditional on A)

| Area | Recommended action if evidence requires it | Acceptance |
|---|---|---|
| Project license and notices | Obtain owner approval; add root LICENSE and pack license/NOTICE, an accessible offline About/Legal notice and source-access information. Keep the pack boundary declarative. Decide contribution policy before accepting external contributions. | Exact upstream license compatibility reviewed; notices visible offline; no claim that customer documents become AGPL. |
| PyMuPDF | Keep existing version if compatible under owner-approved AGPL approach. Obtain the exact PyMuPDF and MuPDF sources and necessary build inputs/notices. Do not rewrite the PDF engine merely to avoid copyleft. | Existing PDF verification and mandatory masks unchanged; applicable corresponding source is accessible. |
| FFmpeg | Prefer a supported LGPL shared build with clear matching sources and build provenance (BtbN is a candidate, not an approved artifact) if the current GPL build's obligations cannot be satisfied. Verify codec availability before selecting; keep current build only with substantiated compliance. | Exact version/build flags/source records, functional media tests, notices and applicable source delivery. LGPL is not an exemption from source/notice duties. |
| OpenCV / NumPy / runtime | Confirm risk before rebuilding. If exact OpenCV wheel embeds problematic IPP, consider a reproducible no-IPP wheel; if bundled OpenCV FFmpeg is unused, evaluate a no-FFmpeg build. Preserve image, DNN and media functionality. If CRT provenance is not suitable, use an officially sourced redistributable prerequisite under verified terms, or an alternate reviewed approach. Assess impact on true portable/no-admin startup. Resolve any NumPy renamed CRT or LGPL linkage with actual evidence and counsel if needed. | Reproducible binary inventory and applicable redistribution evidence; no change in acceptance results or mandatory protections. |
| OCR | Audit the native components of the existing PyMuPDF wheel and pin the tessdata files; a separate OCR build is out of scope unless inspection demonstrates it is actually needed. | Native-language and scan OCR regressions pass; exact source and notices included where applicable. |
| Models | Prefer clarifying existing artifact provenance rather than replacing proven components. For unresolvable LoRA provenance, consider an unmodified, separately licensed base model or rules-only alpha only after behavioral validation. For unclear face/plate detector rights, investigate independently cleared candidates or explicitly exclude the affected optional media workflow. Candidate model license alone does not prove training-data rights. | Exact artifact rights and attribution recorded, or artifact and unsupported capability completely absent. No silent fallbacks that export media without required privacy protection. |
| Distribution records | Build consolidated third-party notices, exact source archive or lawful equivalent source-access mechanism, per-model provenance records, build-input lock and complete output hashes. Generate a CycloneDX or SPDX SBOM and manually reconcile with native files and metadata. | Every shipped artifact accounted for; sources and notices match exact distributed bytes and versions; document unresolved questions. |

If a replacement or scope reduction is needed, present it as a proposed alternative with its effects on functionality, safety, portable UX and licensing. Obtain relevant owner/legal sign-off before adopting a release-affecting licensing decision. Do not add unnecessary dependencies, full installers, new services or architectural migrations. Changes require their own commit SHAs and re-verification.

## 5. Checkpoint C — release gate, test and package verification

- Build a **new candidate**, not a silently modified `52203d5` artifact. Preserve original branches. Record exact clean source commit, package digest, versioned build inputs, full inventory/SBOM, all applicable notices, source access, and exact model provenance/exclusions.
- Record actual Windows build and clean, isolated Windows 10/11 x64 acceptance. If an official CRT prerequisite is selected, explicitly record the installation step and resulting usability change; do not continue claiming zero prerequisite installation.
- Run `evaluation/run_ci.py --suite detection` and `--suite ci-regression` plus new focused artifact/packaging regressions, verify GitHub Actions on the new exact SHA. Confirm no regressions to `LOCAL_ONLY`, mandatory masks, pixel verification, workspace isolation, unresolved review holds, diagnostic privacy, and disabled experimental hooks/external dispatch.
- For each supported media/profile, run end-to-end tests with fictional documents, including scans, source verification and failed processing. Any omitted media capability must be visibly disabled and incapable of producing falsely verified exports.
- Confirm applicable corresponding source and build instructions are actually obtainable by recipients and match the distributed code/binaries. Ensure alpha terms do not restrict rights granted by the applicable open-source licenses. A complete source-only distribution with independently obtained dependencies can be evaluated as an interim option, not as a blanket exemption for tracked third-party materials, weights, license obligations or security review.
- Keep distribution gate `HOLD` until owner-approved license and redistribution decisions, exact artifact clearance/exclusion, and Windows synthetic acceptance are recorded. Record human sign-off and any outstanding legal review separately from automation results. Do not distribute real client data, enable external Gateway providers or claim production/regulated-sector readiness.

## 6. Deferred topics (not blockers for the bounded offline alpha)

Rizzo-PII, MiniLM, GLiNER, authenticated disclosure grants, advanced finance workflows, automatic external release, better OCR, server/mobile/chat, commercial dual licensing and enterprise integrations remain separate post-alpha decisions. Do not ship experimental weights or replace the core application to address their hypothetical terms. Decide whether contributor agreements are desired before accepting outside code, not as a reason to delay internal verification.

## 7. Handoff format

Each checkpoint report must contain: starting and final full SHA, verified remote ref, changed files, exact artifacts inspected, source evidence, confirmed vs conditional/unknown findings, proposed minimal changes with test gates, CI results on the exact revision, and the next executor (repository agent, Windows operator, owner, or legal counsel). Commit and push completed bounded stages before spending additional quota. Do not report completion until the relevant evidence and approvals exist.

**Current action:** assign checkpoint A only. Preserve the frozen alpha while distinguishing actual blockers from research assumptions.
