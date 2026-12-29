"""Cache both adapter decisions for paired local experiments."""

from archive_router import fit, route, labels
import engine as e
from peft import PeftModel
from pathlib import Path
import json, hashlib

root = Path("archive26")
raw = (root / "cases.json").read_bytes()
docs = json.loads(raw)
e.model = PeftModel.from_pretrained(e.model, e.size + "-adapter")
e.model.load_adapter(
    "registry26/" + e.size + "-mixed-registry-adapter", adapter_name="registry"
)
profile = fit([(d["fields"], d["targets"]) for d in docs if d["group"] == "train"])
queues = {"default": {}, "registry": {}}
for d in docs:
    if d["group"] == "train":
        continue
    mode, _ = route(d["fields"], profile, d["width"], d["height"])
    for s, box in d["fields"]:
        queues["default"][s] = None
        if mode == "registry" and labels([(s, box)]):
            queues["registry"][s] = None

results = {"sha": hashlib.sha256(raw).hexdigest()}
with e.torch.inference_mode():
    for name in ("default", "registry"):
        seq = {s: e.encode(s) for s in queues[name]}
        order = sorted(seq, key=lambda s: len(seq[s]))
        e.model.set_adapter(name)
        e.model.eval()
        pred = {}
        for i in range(0, len(order), 12):
            batch = order[i : i + 12]
            pred.update(
                zip(batch, e.logits([seq[s] for s in batch]).argmax(-1).tolist())
            )
        results[name] = pred
        print(name, len(pred), sum(bool(v) for v in pred.values()), flush=True)
(root / "pred.json").write_text(json.dumps(results))
