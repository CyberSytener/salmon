"""Train a supervised adapter on a safetensors checkpoint and export a standalone GGUF."""
import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
from model_contract import SYSTEM_PROMPT

BASE = "deepseek-ai/DeepSeek-R1-0528-Qwen3-8B"
REVISION = "6e8885a6ff5c1dc5201574c8fd700323f23c25fa"
PRESETS = {
    "qwen3-4b": ("Qwen/Qwen3-4B", "main"),
    "deepseek-8b": (BASE, REVISION),
}
KINDS = ("name", "address", "contact", "identifier", "financial", "secret", "other")
PILOT_EMAIL = re.compile(r"(?:pdf|photo)\.(?:small|skew|faded|mixed)@example\.test", re.IGNORECASE)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_examples(path):
    examples, fingerprints = [], set()
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
            if not isinstance(row, dict) or row.keys() != {"lines", "matches"}:
                raise ValueError("expected lines and matches")
            lines, matches = row["lines"], row["matches"]
            if not isinstance(lines, dict) or not lines or any(
                not re.fullmatch(r"[1-9]\d*", key) or not isinstance(line, str) or not line.strip()
                for key, line in lines.items()
            ) or not isinstance(matches, list):
                raise ValueError("invalid lines or matches")
            if any(PILOT_EMAIL.search(line) for line in lines.values()):
                raise ValueError("offline pilot examples are held out")
            for match in matches:
                if (not isinstance(match, dict) or match.keys() != {"line", "quote", "kind"}
                        or type(match["line"]) is not int or str(match["line"]) not in lines
                        or not isinstance(match["quote"], str) or not match["quote"].strip()
                        or match["quote"] not in lines[str(match["line"])] or match["kind"] not in KINDS):
                    raise ValueError("each match must quote the numbered line exactly")
            fingerprint = hashlib.sha256(json.dumps(
                [" ".join(line.split()).casefold() for line in lines.values()],
                ensure_ascii=False,
            ).encode()).hexdigest()
            if fingerprint in fingerprints:
                raise ValueError("duplicate input")
            fingerprints.add(fingerprint)
            examples.append(row)
        except (ValueError, TypeError) as error:
            raise ValueError(f"{path.name}, row {number}: {error}") from None
    if not examples:
        raise ValueError(f"{path.name} contains no examples")
    return examples, fingerprints


def fetch(args):
    from huggingface_hub import snapshot_download

    if args.output.exists():
        raise FileExistsError(args.output)
    default_repo, default_rev = PRESETS[args.preset]
    repo = args.repo or default_repo
    revision = args.revision or default_rev
    pending = args.output.with_name(args.output.name + ".partial")
    snapshot_download(repo, revision=revision, local_dir=pending,
                      allow_patterns=["*.safetensors", "*.json", "*.model", "*.jinja", "LICENSE"])
    write_json(pending / "salmon-base.json", {"repo": repo, "revision": revision, "preset": args.preset})
    pending.rename(args.output)


def checkpoint_hashes(base):
    files = sorted(base.glob("*.safetensors"))
    if not files:
        raise ValueError("The base directory must contain safetensors weights")
    return {path.name: sha256(path) for path in files}


def apply_template(tokenizer, messages, *, add_generation_prompt):
    try:
        out = tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=add_generation_prompt, enable_thinking=False
        )
    except TypeError:
        out = tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=add_generation_prompt
        )
    if isinstance(out, dict):
        return list(out["input_ids"])
    if hasattr(out, "input_ids"):
        return list(out.input_ids)
    return list(out)


def tokenize(row, tokenizer, max_length):
    prompt = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(row["lines"], ensure_ascii=False)},
    ]
    answer_text = json.dumps({"matches": row["matches"]}, ensure_ascii=False)
    return completion_tokens(prompt,answer_text,tokenizer,max_length)


def completion_tokens(prompt,answer_text,tokenizer,max_length):
    answer = {"role": "assistant", "content": answer_text}
    prefix = apply_template(tokenizer, prompt, add_generation_prompt=True)
    full = apply_template(tokenizer, [*prompt, answer], add_generation_prompt=False)
    if full[:len(prefix)] != prefix or len(full) <= len(prefix):
        eos = tokenizer.eos_token or "<|im_end|>"
        suffix = tokenizer.encode(f"{answer_text}{eos}\n", add_special_tokens=False)
        if not suffix:
            raise ValueError("The tokenizer template does not expose a stable assistant completion")
        full = prefix + suffix
    if len(full) > max_length:
        raise ValueError(f"{len(full)} tokens exceed --max-length {max_length}. Split the record without losing labels.")
    return {"input_ids": full, "attention_mask": [1] * len(full),
            "labels": [-100] * len(prefix) + full[len(prefix):]}


def train(args):
    reader,encoder=read_examples,tokenize
    if getattr(args,"link_task",False):
        from link_examples import read, messages
        reader=read
        def encoder(row,tokenizer,max_length):
            tokens=completion_tokens(messages(row),str(row["gold"]),tokenizer,max_length)
            # The constrained decoder predicts exactly one digit.
            pos=next(i for i,x in enumerate(tokens["labels"]) if x!=-100)
            if tokenizer.decode([tokens["labels"][pos]])!=str(row["gold"]):
                raise ValueError("Assistant digit does not align with prompt")
            return {k:v[:pos+1] for k,v in tokens.items()}
    train_rows, train_ids = reader(args.train_data)
    val_rows, val_ids = reader(args.validation_data)
    if train_ids & val_ids:
        raise ValueError("An input occurs in both training and validation")
    if args.output.exists():
        raise FileExistsError(args.output)
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig,
                              DataCollatorForSeq2Seq, Trainer, TrainingArguments, set_seed)

    cuda = args.device == "cuda"
    if cuda and not torch.cuda.is_available():
        raise ValueError("CUDA training requires a CUDA-enabled PyTorch installation")
    set_seed(42)
    tokenizer = AutoTokenizer.from_pretrained(args.base, local_files_only=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    training = [encoder(row, tokenizer, args.max_length) for row in train_rows]
    validation = [encoder(row, tokenizer, args.max_length) for row in val_rows]
    hashes = checkpoint_hashes(args.base)
    initializer = None
    if args.init_run:
        prior = json.loads((args.init_run / "training.json").read_text(encoding="utf-8"))
        if prior["base_files"] != hashes:
            raise ValueError("Initial adapter uses a different base checkpoint")
        adapter = args.init_run / "adapter"
        initializer = {"adapter_sha256": sha256(adapter / "adapter_model.safetensors"),
                       "config_sha256": sha256(adapter / "adapter_config.json")}
    options = {"use_safetensors": True, "local_files_only": True, "attn_implementation": "sdpa"}
    dtype = torch.bfloat16 if cuda and torch.cuda.is_bf16_supported() else torch.float16
    if cuda:
        options.update(device_map={"": 0}, torch_dtype=dtype, quantization_config=BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=dtype,
        ))
    model = AutoModelForCausalLM.from_pretrained(args.base, **options)
    if cuda:
        # Keep frozen embeddings and the output head in the load dtype on small GPUs.
        model.requires_grad_(False)
    model.config.use_cache = False
    if args.init_run:
        model = PeftModel.from_pretrained(model, adapter, is_trainable=True)
    else:
        model = get_peft_model(model, LoraConfig(
            r=args.lora_r, lora_alpha=args.lora_r * 2, lora_dropout=0.05,
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj"], task_type="CAUSAL_LM",
        ))
    args.output.mkdir(parents=True)
    trainer = Trainer(model=model, train_dataset=training, eval_dataset=validation,
                      data_collator=DataCollatorForSeq2Seq(tokenizer, pad_to_multiple_of=8),
                      args=TrainingArguments(
                          output_dir=str(args.output / "trainer"), num_train_epochs=args.epochs,
                          max_steps=args.max_steps, per_device_train_batch_size=getattr(args,"batch_size",1),
                          per_device_eval_batch_size=1, gradient_accumulation_steps=args.accumulate,
                          learning_rate=args.learning_rate, eval_strategy="no", save_strategy="no",
                          gradient_checkpointing=cuda, gradient_checkpointing_kwargs={"use_reentrant": False},
                          optim="adamw_torch",
                          bf16=cuda and dtype == torch.bfloat16, fp16=cuda and dtype == torch.float16,
                          use_cpu=not cuda, report_to=[], logging_steps=1, seed=42, label_names=["labels"],
                      ))
    trained = trainer.train()
    evaluated = trainer.evaluate()
    if not math.isfinite(evaluated["eval_loss"]):
        raise ValueError("Validation loss is not finite")
    model.save_pretrained(args.output / "adapter", safe_serialization=True)
    tokenizer.save_pretrained(args.output / "adapter")
    source = args.base / "salmon-base.json"
    write_json(args.output / "training.json", {
        "task":"link" if getattr(args,"link_task",False) else "redaction",
        "batch_size":getattr(args,"batch_size",1),
        "initial_adapter": initializer,
        "base_files": hashes, "base_source": json.loads(source.read_text()) if source.exists() else None,
        "train_sha256": sha256(args.train_data), "validation_sha256": sha256(args.validation_data),
        "train_examples": len(training), "validation_examples": len(validation), "device": args.device,
        "learning_rate": args.learning_rate, "accumulate": args.accumulate, "steps": trained.global_step,
        "eval_loss": evaluated["eval_loss"], "max_length": args.max_length, "seed": 42,
    })


def export(args):
    import shutil

    provenance = json.loads((args.run / "training.json").read_text(encoding="utf-8"))
    if checkpoint_hashes(args.base) != provenance["base_files"]:
        raise ValueError("Base checkpoint differs from the one used to train the adapter")
    args.output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(dir=args.output) as scratch:
        tmp = Path(scratch).resolve()
        merge_code = (
            "import sys, pathlib, torch; "
            "from peft import PeftModel; "
            "from transformers import AutoModelForCausalLM, AutoTokenizer; "
            "base, adapter, out = map(pathlib.Path, sys.argv[1:4]); "
            "m = AutoModelForCausalLM.from_pretrained(base, use_safetensors=True, local_files_only=True, "
            "torch_dtype=torch.float16, low_cpu_mem_usage=True); "
            "m = PeftModel.from_pretrained(m, adapter).merge_and_unload(safe_merge=True); "
            "m.save_pretrained(out, safe_serialization=True, max_shard_size='4GB'); "
            "AutoTokenizer.from_pretrained(adapter, local_files_only=True).save_pretrained(out)"
        )
        subprocess.run([sys.executable, "-c", merge_code, args.base, args.run / "adapter", tmp / "merged"], check=True)
        f16 = tmp / "merged-f16.gguf"
        subprocess.run([sys.executable, args.llama_cpp / "convert_hf_to_gguf.py", tmp / "merged",
                        "--outtype", "f16", "--outfile", f16], check=True)
        shutil.rmtree(tmp / "merged", ignore_errors=True)
        quantized = tmp / "candidate.gguf"
        subprocess.run([args.quantizer.resolve(), f16, quantized, "Q4_K_M"], check=True)
        f16.unlink(missing_ok=True)
        with quantized.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise ValueError("The quantizer did not produce a GGUF")
        write_json(args.output / "candidate.json", {"sha256": sha256(quantized), "bytes": quantized.stat().st_size,
                                                    "quantization": "Q4_K_M", "training": provenance})
        quantized.rename(args.output / "candidate.gguf")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser("fetch")
    command.add_argument("output", type=Path)
    command.add_argument("--preset", choices=tuple(PRESETS), default="qwen3-4b",
                         help="Recommended base model preset (qwen3-4b or deepseek-8b)")
    command.add_argument("--repo", help="Override Hugging Face model repository")
    command.add_argument("--revision", help="Override Hugging Face git revision")
    command.set_defaults(run_command=fetch)
    command = commands.add_parser("train")
    for option in ("base", "train-data", "validation-data", "output"):
        command.add_argument("--" + option, required=True, type=Path)
    command.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    command.add_argument("--max-length", default=1024, type=int)
    command.add_argument("--init-run", type=Path, help="Continue an adapter from a previous run on the same base")
    command.add_argument("--lora-r", default=16, type=int)
    command.add_argument("--epochs", default=1, type=int)
    command.add_argument("--max-steps", default=-1, type=int)
    command.add_argument("--accumulate", default=8, type=int)
    command.add_argument("--learning-rate", default=2e-4, type=float)
    command.add_argument("--link-task",action="store_true")
    command.add_argument("--batch-size",type=int,default=1)
    command.set_defaults(run_command=train)
    command = commands.add_parser("export")
    for option in ("base", "run", "llama-cpp", "quantizer", "output"):
        command.add_argument("--" + option, required=True, type=Path)
    command.set_defaults(run_command=export)
    args = parser.parse_args()
    if args.run_command is train and (min(args.max_length, args.epochs, args.accumulate,args.batch_size) < 1
                                      or not math.isfinite(args.learning_rate) or args.learning_rate <= 0
                                      or args.max_steps < -1 or args.max_steps == 0):
        parser.error("training lengths and batch settings must be positive")
    args.run_command(args)
