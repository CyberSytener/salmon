import engine as e
from engine import torch, Path, encode, logits, classes, json, size, time, score
from peft import PeftModel

e.model = PeftModel.from_pretrained(
    e.model, size + "-adapter", is_trainable=False
).eval()
data = json.loads(Path("parsed.json").read_bytes())
data.pop("train")


def summarize(docs, pred):
    result = score(docs, pred, "hybrid")
    wrong = miss = leaky = 0
    by_kind = {}
    for d in docs:
        gold = {(i, q) for i, q, _ in d["gold"]}
        masked = {(i, q) for i, q, _ in d["rules"]} | {
            (i, v) for i, s, v, c in d["fields"] if not c and pred[s]
        }
        leaky += int(bool(gold - masked))
        for i, q, k in d["gold"]:
            counts = by_kind.setdefault(k, [0, 0])
            counts[0] += (i, q) not in masked
            counts[1] += 1
        wrong += len(masked - gold)
        miss += len(gold - masked)
    result.update(
        leaky_docs=leaky, missed_by_kind=by_kind, extra_masks=wrong, missed_exact=miss
    )
    return result


@torch.inference_mode()
def run(docs, hybrid=True):
    start = time.perf_counter()
    seq = {
        s: encode(s)
        for s in dict.fromkeys(
            s for d in docs for _, s, _, c in d["fields"] if not (c and hybrid)
        )
    }
    order = sorted(seq, key=lambda s: len(seq[s]))
    pred = {}
    for j in range(0, len(order), 12):
        names = order[j : j + 12]
        pred.update(zip(names, logits([seq[s] for s in names]).argmax(-1).tolist()))
    return pred, round(time.perf_counter() - start, 3)


run(data["roles"])
report = {}
for group, docs in data.items():
    pred, seconds = run(docs)
    row = summarize(docs, pred)
    row.update(
        unique=len(pred),
        seconds=seconds,
        batches=(len(pred) + 11) // 12,
        all_unique=len({s for d in docs for _, s, _, _ in d["fields"]}),
    )
    row["rules"] = score(docs, {}, "rules")
    row["docs_called"] = sum(any(not c for i, s, v, c in d["fields"]) for d in docs)
    report[group] = row
    print(group, row)
    Path(size + "-routed.json").write_text(json.dumps(report, indent=2))

with e.model.disable_adapter():
    for group, docs in data.items():
        pred, seconds = run(docs)
        row = summarize(docs, pred)
        row.update(seconds=seconds)
        report[group]["base"] = row
        print("base", group, row)
        Path(size + "-routed.json").write_text(json.dumps(report, indent=2))
