import sys
import engine as e
from registry_audit import check_splits
from engine import torch, Path, json, classes, encode, logits, score, size, rng
from peft import PeftModel

root = Path("registry26")
data = json.loads((root / "dataset.json").read_bytes())
prior = json.loads(Path("parsed.json").read_bytes())
check_splits(data, prior["train"])
mixed = "--mixed" in sys.argv
suffix = "-mixed" if mixed else ""
bare = data.pop("train_bare")
if not mixed:
    data.pop("blind")
    data.pop("blind_bare")
train = {}
for d in prior["train"] + data.pop("train") + (bare if mixed else []):
    for i, s, v, c in d["fields"]:
        y = next((k for n, q, k in d["gold"] if i == n and v == q), None)
        if not y and any(n == i and (q in s or v in q) for n, q, k in d["gold"]):
            continue
        train[s] = classes.index(y or "public")
data.update({k: prior[k] for k in ["general", "roles"]})
out = root / (size + suffix + "-registry-adapter")
if out.exists():
    raise FileExistsError(out)
model = e.model = PeftModel.from_pretrained(
    e.model, size + "-adapter", is_trainable=True
)
results = {"unique_train": len(train)}


@torch.inference_mode()
def evaluate(stage):
    model.eval()
    results[stage] = {}
    for group, docs in data.items():
        seq = {s: encode(s) for d in docs for _, s, _, c in d["fields"] if not c}
        order = sorted(seq, key=lambda s: len(seq[s]))
        pred = {}
        for j in range(0, len(order), 12):
            batch = order[j : j + 12]
            pred.update(zip(batch, logits([seq[s] for s in batch]).argmax(-1).tolist()))
        row = score(docs, pred, "hybrid")
        missed = extra = bad = 0
        for d in docs:
            targets = {(i, v) for i, v, _ in d["gold"]}
            masks = {(i, v) for i, v, _ in d["rules"]} | {
                (i, v) for i, s, v, c in d["fields"] if not c and pred[s]
            }
            missed += len(targets - masks)
            bad += bool(targets - masks)
            extra += len(masks - targets)
        row.update(missed=missed, extra=extra, leaky_docs=bad)
        results[stage][group] = row
        print(stage, group, row, flush=True)


if not mixed:
    evaluate("before")
model.train()
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=3e-5)
samples = [(encode(s), label) for s, label in train.items()]
rng.shuffle(samples)
for j in range(0, len(samples), 12):
    opt.zero_grad(set_to_none=True)
    x, y = zip(*samples[j : j + 12])
    loss = torch.nn.functional.cross_entropy(logits(x), torch.tensor(y, device="cuda"))
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
    opt.step()
    if j % 240 == 0:
        print(j, len(samples), loss.item(), flush=True)
model.save_pretrained(out, save_embedding_layers=False)
evaluate("after")
if mixed:
    model.load_adapter(size + "-adapter", adapter_name="original")
    model.set_adapter("original")
    data = {k: v for k, v in data.items() if k.startswith("blind")}
    evaluate("before")
(root / (size + suffix + "-metrics.json")).write_text(json.dumps(results, indent=2))
