# Fine-Tuning & Offline VM Acceptance

This pipeline downloads a pinned base checkpoint from `safetensors`, trains a QLoRA / PEFT adapter, merges the adapter on CPU in FP16, and exports a `Q4_K_M` GGUF artifact. Offline VM acceptance verifies unattended Redactor exports across the eight challenge fixtures. [Pinned DeepSeek Base Revision](https://huggingface.co/deepseek-ai/DeepSeek-R1-0528-Qwen3-8B/tree/6e8885a6ff5c1dc5201574c8fd700323f23c25fa)

## Environment & Training Data

The training host requires 64-bit Windows, Python 3.12, CUDA-enabled PyTorch for QLoRA, Node.js, and Git. Use matching `llama.cpp` sources and the `llama-quantize` binary from the same release tag. Adapter merging runs on CPU over unquantized FP16 weights; reserve roughly 32 GB RAM and 80 GB free disk space for base weights, intermediate checkpoints, and VM media. Required VRAM depends on model size, sequence length, and batch settings. [QLoRA Quickstart](https://huggingface.co/docs/bitsandbytes/quickstart) · [llama.cpp b13146](https://github.com/ggml-org/llama.cpp/releases/tag/b13146) · [PyTorch Wheels](https://pytorch.org/get-started/previous-versions/)

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
& $py -m pip install -r training/requirements.txt
git clone --depth 1 --branch b13146 https://github.com/ggml-org/llama.cpp.git training-runs/llama.cpp
& $py -m pip install -e training-runs/llama.cpp/gguf-py
npm ci --prefix work
```

Prepare two approved JSONL splits inside `training-data/`. Each record specifies numbered input lines presented to the model and the expected `matches` array. Every `quote` must appear verbatim on its referenced `line`; negative examples use `"matches": []`.

```jsonl
{"lines":{"1":"Contractor contact: sample@example.invalid","2":"Status - inspection required"},"matches":[{"line":1,"quote":"sample@example.invalid","kind":"contact"}]}
```

Training and validation files are passed explicitly. The pipeline rejects cross-split duplicates, known emails from the eight challenge acceptance files, and records exceeding the token budget. Approved training datasets and run checkpoints remain local.

To generate reproducible synthetic splits:

```powershell
& $py training/make_synthetic.py training-data --extra-verified verified-training.jsonl --overwrite
```

The generator builds 160 training and 40 validation multilingual examples (`EN` / `RU` / `NO`, including multi-line street addresses, `Leveringssted` tables, and Foundry business records with negative equipment-code controls such as `CH-204`), optionally merging human-confirmed (`VERIFIED`) exports from `/api/hub/dataset/training` via `--extra-verified`. The eight challenge files remain strictly isolated for final acceptance.

## Training, GGUF Export & Comparative Evaluation (`Qwen3-4B`)

```powershell
& $py training/pipeline.py fetch training-runs/qwen3-4b-base --preset qwen3-4b
& $py training/pipeline.py train --base training-runs/qwen3-4b-base --train-data training-data/train.jsonl --validation-data training-data/validation.jsonl --output training-runs/run-qwen3-4b
& $py training/pipeline.py export --base training-runs/qwen3-4b-base --run training-runs/run-qwen3-4b --llama-cpp training-runs/llama.cpp --quantizer work/llama/llama-quantize.exe --output training-runs/run-qwen3-4b/export
& $py training/eval_gguf.py --model work/models/Qwen3-4B-Q4_K_M.gguf --model training-runs/run-qwen3-4b/export/candidate.gguf --validation-data training-data/validation.jsonl
```

`training.json` records input SHA-256 digests and final validation loss. The export stage re-verifies base `safetensors` hashes, writes `candidate.gguf`, and records its byte size and SHA-256 in `candidate.json`. For a quick target-GPU smoke test, pass `--max-steps 1` and size `--max-length` to fit your annotated records.

## Offline Eight-Fixture VM Acceptance

Internet access on the build host is used only during toolchain setup prior to staging the candidate ISO. Acceptance runs inside a pre-provisioned air-gapped Windows pilot VM equipped with Microsoft Edge and the portable Redactor bundle on the guest desktop (`QEMU/WHPX`, `windows.qcow2`, `uefi-vars.fd`, and a `PILOTRES`-labeled `results.img` disk with virtual NIC disabled).

```powershell
$candidate = 'training-runs/run-01/export/candidate.gguf'
$vm = 'C:\path\to\windows-pilot'
& $py training/vm_media.py $candidate training-runs/run-01/candidate.iso
& .\training\start_vm.ps1 -VmDirectory $vm -Iso 'training-runs/run-01/candidate.iso'
```

Inside the Windows guest, run `Run-QA.cmd` from the mounted `SALMON_QA` volume. The guest script verifies the candidate GGUF SHA-256, launches an isolated CPU Redactor instance against the candidate model, drives Edge across four PDFs and four JPEGs, waits for automatic detection, and downloads unattended exports without manual mask edits. Shut down the guest cleanly so `results.img` can be mounted read-only on the host:

```powershell
& $py training/accept.py --model $candidate --results-disk "$vm\results.img" --output training-runs/run-01/acceptance
```

The acceptance script binds the guest run log to the candidate GGUF SHA-256, re-verifies all eight unattended exports, and emits `acceptance.json`, requiring full annotated email coverage plus preservation of both defect and status control lines (and the `Email:` field label on the 8° skewed photo).

## Pipeline Smoke Verification

Training, FP16 merge, and GGUF quantization were smoke-tested on a miniature Qwen3 checkpoint with a single CPU LoRA step, and the offline VM ISO-to-host acceptance harness was verified end-to-end against the baseline GGUF (**8/8** unattended exports accepted). [Baseline Acceptance Record](baseline-acceptance.json)

## Restoring & Packaging Salmon LoRA 4B v4

After `git lfs pull`, run `python weights/restore.py --model salmon-4b` to reassemble `work/models` and verify every part and final GGUF SHA-256. Trainable PEFT weights and configuration live in `weights/salmon-4b/adapter`; to resume training, pass that folder to `PeftModel.from_pretrained(base, adapter_dir, is_trainable=True)` after verifying the three `Qwen/Qwen3-4B` base shard digests listed in `weights/salmon-4b/training.json`.

Running `python outputs/redactor/package_windows.py --name "Salmon Windows v4"` bundles the GGUF, PEFT adapter, tokenizer, and training manifest (accepting `--resources` for an existing resource tree or `--model` for an alternate GGUF path). Digests are verified at build time and re-checked on every model launch.
