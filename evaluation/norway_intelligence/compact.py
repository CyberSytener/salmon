from fields import *
import psutil

sys.path.insert(0, str(here.parent / "small-qwen"))
os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1"
)
os.chdir(root / "small-qwen")
sys.argv[1:] = ["0.6B"]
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
assert (
    e.tok.get_vocab()
    == e.AutoTokenizer.from_pretrained("1.7B", local_files_only=True).get_vocab()
)


@torch.inference_mode()
def predict(model, ss):
    e.model = model
    tokens = [e.encode(s) for s in ss]
    return {
        s: p
        for j in range(0, len(ss), 16)
        for s, p in zip(
            ss[j : j + 16], e.logits(tokens[j : j + 16]).softmax(-1).tolist()
        )
    }


def run(lines, n):
    torch.cuda.reset_peak_memory_stats()
    t = ms()
    rows = list(fields(lines))
    ss = list(dict.fromkeys(s for s, b in rows))
    a = predict(medium if n == "N2" else small, ss)
    q = (
        predict(medium, [s for s in ss if policy.escalate(s, a[s])])
        if n == "N4"
        else {}
    )
    boxes = []
    for s, b in rows:
        k = policy.decide(s, a[s], q.get(s)) if n == "N4" else policy.top(a[s])
        if k:
            boxes.append([e.classes[k], b, False])
    torch.cuda.synchronize()
    return dict(
        dt=ms() - t,
        boxes=boxes,
        calls=len(ss) + len(q),
        ram=psutil.Process().memory_info().peak_wset,
        vram=torch.cuda.max_memory_allocated(),
    )


for j, i in enumerate(read(here / "plan.json")["order"]):
    lines = read(lab / (i + ".lines"))
    modes = ["N1", "N2", "N4"]
    for n in modes[j % 3 :] + modes[: j % 3]:
        save(lab / (i + "." + n), run(lines, n))
    if j % 20 == 0:
        print(j, flush=True)
