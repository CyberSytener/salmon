import engine as e
from engine import torch, Path, encode, logits, json, size, time, sys
from peft import PeftModel

e.model = PeftModel.from_pretrained(
    e.model, size + "-adapter", is_trainable=False
).eval()
root = Path("cascade")
group = sys.argv[2]
docs = (
    json.loads(Path("parsed.json").read_bytes())["general"]
    if group == "dev"
    else json.loads((root / "cases.json").read_bytes())
)


@torch.inference_mode()
def predict(names):
    start = time.perf_counter()
    seq = {s: encode(s) for s in names}
    order = sorted(seq, key=lambda s: len(seq[s]))
    pred = {}
    for j in range(0, len(order), 12):
        batch = order[j : j + 12]
        prob = logits([seq[s] for s in batch]).softmax(-1).tolist()
        pred.update(zip(batch, prob))
    return dict(seconds=time.perf_counter() - start, pred=pred)


names = dict.fromkeys(s for d in docs for _, s, _, c in d["fields"] if not c)
predict(list(names)[:12])
if len(sys.argv) > 3:
    from policy import escalate

    first = json.loads((root / (group + "0.6B.json")).read_bytes())["pred"]
    names = [s for s in names if escalate(s, first[s])]
    group += "select"
r = predict(names)
print(group, size, len(names), r["seconds"])
(root / (group + size + ".json")).write_text(json.dumps(r))
