"""Local LoRA field pipeline. Run with existing training-cuda interpreter."""

from time import perf_counter as clock
import os, sys, psutil, json, re
from pathlib import Path
import numpy as np

os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1"
)
here = Path(__file__).resolve().parent
root = here.parents[3] / "small-qwen"
sys.path.insert(0, str(here.parents[1] / "small-qwen"))
os.chdir(root)
sys.argv[1:] = ["0.6B"]
t = clock()
import engine as e, policy
from peft import PeftModel

torch = e.torch
small = PeftModel.from_pretrained(e.model, "0.6B-adapter", is_trainable=False).eval()
medium = PeftModel.from_pretrained(
    e.AutoModelForCausalLM.from_pretrained(
        "1.7B",
        torch_dtype=torch.bfloat16,
        device_map={"": "cuda"},
        local_files_only=True,
    ),
    "1.7B-adapter",
    is_trainable=False,
).eval()
tok = e.AutoTokenizer.from_pretrained("1.7B", local_files_only=True)
assert tok.get_vocab() == e.tok.get_vocab()
torch.cuda.synchronize()
load = (clock() - t) * 1000


@torch.inference_mode()
def predict(model, ss):
    e.model = model
    tokens = [e.encode(s) for s in ss]
    return {
        s: p
        for i in range(0, len(ss), 12)
        for s, p in zip(
            ss[i : i + 12], e.logits(tokens[i : i + 12]).softmax(-1).tolist()
        )
    }


def run(d, mode):
    start = clock()
    fields = d["fields"]
    masks = {(i, v): k for i, v, k in d["rules"]}
    ss = list(dict.fromkeys(s for i, s, v, c in fields if not c))
    a = predict(small, ss)
    b = predict(medium, [s for s in ss if mode != "B" or policy.escalate(s, a[s])])
    t = clock()
    for i, s, v, c in fields:
        if c:
            continue
        label = (
            policy.decide(s, a[s], b.get(s))
            if mode == "B"
            else policy.top(a[s]) or policy.top(b[s])
        )
        if mode == "A2" and (
            policy.metadata(s) or re.match(r"^инструкция\s*:", s, re.I)
        ):
            continue
        if label:
            masks.setdefault((i, v), e.classes[label])
    stop = clock()
    gold = {(i, v) for i, v, k in d["gold"]}
    return [
        (stop - start) * 1000,
        (t - start) * 1000,
        (stop - t) * 1000,
        len(gold - masks.keys()),
        len(masks.keys() - gold),
    ]


if __name__ == "__main__":
    docs = json.loads((root / "parsed.json").read_bytes())["general"][:24]
    out = dict(load_ms=load, cold={}, warm={})
    modes = ["B", "C", "A2"]
    for k in modes:
        out["cold"][k] = run(docs[0], k)
    samples = {k: [] for k in modes}
    for j in range(3):
        for i, d in enumerate(docs):
            for n in range(3):
                k = modes[(i + j + n) % 3]
                samples[k].append(run(d, k))
    for k, a in samples.items():
        out["warm"][k] = dict(
            p50_p95=np.percentile(np.array(a)[:, :3], [50, 95], axis=0).tolist(),
            fn_fp=np.array(a)[:, 3:].reshape(3, -1, 2).sum(1).tolist(),
        )
    ss = [
        "Manual: Example Person",
        "Status: Jane Example",
        "Manual: 12 Example Street",
        "Status: 202-555-0101",
    ]
    out["negative_control_optional_only"] = [
        sum(policy.top(p) > 0 for p in predict(m, ss).values()) for m in (small, medium)
    ]
    out.update(
        peak_ram=psutil.Process().memory_info().peak_wset / 2**20,
        peak_cuda_allocated=torch.cuda.max_memory_allocated() / 2**20,
        peak_cuda_reserved=torch.cuda.max_memory_reserved() / 2**20,
    )
    (here / "gpu.json").write_text(json.dumps(out, indent=2))
    print(out)
