import torch, sys, json, random, time
from pathlib import Path
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import LoraConfig, get_peft_model

size = sys.argv[1]
torch.manual_seed(42)
rng = random.Random(42)

tok = AutoTokenizer.from_pretrained(size, local_files_only=True)
model = AutoModelForCausalLM.from_pretrained(
    size, torch_dtype=torch.bfloat16, device_map={"": "cuda"}, local_files_only=True
)
classes = "public name contact address identifier financial secret".split()
digits = [tok.encode(str(i), add_special_tokens=False)[0] for i in range(7)]
prefix = "Classify field for redaction. 0 public/status/date/amount, 1 person name, 2 phone/email, 3 address, 4 personal ID, 5 bank account/card, 6 password/key. Reply one digit.\n"


def encode(s):
    return tok.apply_chat_template(
        [dict(role="user", content=prefix + s)],
        tokenize=True,
        add_generation_prompt=True,
        enable_thinking=False,
    )[-112:]


def logits(batch):
    w = max(map(len, batch))
    x = torch.tensor(
        [[tok.pad_token_id] * (w - len(t)) + t for t in batch], device="cuda"
    )
    return (
        model(
            input_ids=x,
            attention_mask=x.ne(tok.pad_token_id).long(),
            use_cache=False,
            logits_to_keep=1,
        )
        .logits[:, 0, digits]
        .float()
    )


def score(docs, pred, mode):
    tp = fp = fn = miss = calls = 0
    for d in docs:
        g = set(map(tuple, d["gold"]))
        p = set(map(tuple, d["rules"])) if mode != "model" else set()
        for i, s, v, c in d["fields"]:
            if mode == "rules" or (mode == "hybrid" and c):
                continue
            calls += 1
            if pred[s]:
                p.add((i, v, classes[pred[s]]))
        tp += len(g & p)
        fp += len(p - g)
        fn += len(g - p)
        miss += sum(not any(i == j and q in a for j, a, _ in p) for i, q, _ in g)
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        uncovered=miss,
        f1=round(2 * tp / max(1, 2 * tp + fp + fn), 4),
        fields=calls,
    )
