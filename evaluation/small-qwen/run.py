from engine import *

data = json.loads(Path("data.json").read_bytes())
train = {}
for doc in data.pop("train"):
    for i, s, v, c in doc["fields"]:
        y = next((k for n, q, k in doc["gold"] if n == i and q == v), None)
        if not y and any(n == i and (q in s or v in q) for n, q, k in doc["gold"]):
            continue
        train[s] = classes.index(y or "public")
X = [(encode(s), y) for s, y in train.items()]
print("training fields", len(X), "positive", sum(y > 0 for _, y in X))


def evaluate(label):
    model.eval()
    result = {}
    with torch.inference_mode():
        for group, docs in data.items():
            strings = sorted({s for d in docs for _, s, _, _ in d["fields"]})
            seq = list(map(encode, strings))
            order = sorted(range(len(seq)), key=lambda i: len(seq[i]))
            pred = {}
            torch.cuda.synchronize()
            t = time.perf_counter()
            for j in range(0, len(seq), 10):
                ids = order[j : j + 10]
                pred.update(
                    zip(
                        [strings[i] for i in ids],
                        logits([seq[i] for i in ids]).argmax(-1).tolist(),
                    )
                )
            result[group] = dict(
                seconds=round(time.perf_counter() - t, 3),
                unique=len(seq),
                **{m: score(docs, pred, m) for m in ["rules", "model", "hybrid"]}
            )
            print(label, group, result[group])
    Path(size + "-" + label + ".json").write_text(json.dumps(result, indent=2))


model = get_peft_model(
    model,
    LoraConfig(
        task_type="CAUSAL_LM",
        r=8,
        lora_alpha=16,
        target_modules=["q_proj", "v_proj"],
        lora_dropout=0.03,
    ),
)
model.print_trainable_parameters()
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=0.0002)
start = time.perf_counter()
for epoch in range(3):
    model.train()
    rng.shuffle(X)
    losses = []
    for j in range(0, len(X), 12):
        opt.zero_grad(set_to_none=True)
        batch = X[j : j + 12]
        step = 4 if size == "1.7B" else 12
        for h in range(0, len(batch), step):
            xs, ys = zip(*batch[h : h + step])
            loss = torch.nn.functional.cross_entropy(
                logits(xs), torch.tensor(ys, device="cuda")
            )
            (loss * (len(xs) / len(batch))).backward()
            losses.append(loss.item())
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
        opt.step()
        if j % 120 == 0:
            print(
                epoch,
                j,
                round(sum(losses) / len(losses), 4),
                round(time.perf_counter() - start, 1),
            )
    model.save_pretrained(size + "-adapter", save_embedding_layers=False)
print("peak MB", torch.cuda.max_memory_allocated() / 1e6)
evaluate("trained")
with model.disable_adapter():
    evaluate("base")
