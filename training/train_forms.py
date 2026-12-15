"""Adapt the word recognizer to handwritten fields and Norwegian lines, using only training splits."""
import hashlib
import json
from pathlib import Path
import random
import sys
from time import perf_counter

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from rapidfuzz.distance import Levenshtein
from safetensors.torch import load_file, save_file

from train_reading import recognizer, augment
from handwriting import ALPHABET, LINE_ALPHABET, LINE_WIDTH


def init_net(weights):
    model = recognizer()
    model.load_state_dict(load_file(weights))
    head = nn.Conv2d(192, len(LINE_ALPHABET), 1)
    with torch.no_grad():
        head.weight[:len(ALPHABET)] = model[-1].weight
        head.bias[:len(ALPHABET)] = model[-1].bias
        head.bias[len(ALPHABET):] = -1.
    model[-1] = head
    return model.to("cuda", memory_format=torch.channels_last)


def arrays(file):
    with np.load(file) as ds:
        x, y = torch.from_numpy(ds["x"][:,None]), ds["y"].tolist()
    codes = {ch:i for i,ch in enumerate(LINE_ALPHABET)}
    longest = max(map(len, y))
    return (x, torch.tensor([[codes[c] for c in s.ljust(longest,"_")] for s in y],device="cuda"),
            torch.tensor(list(map(len, y))))


@torch.no_grad()
def check(model, file, step=1):
    model.eval()
    with np.load(file) as data:
        pixels, labels = data["x"][::step], data["y"][::step].tolist()
    distance = exact = 0
    for i in range(0,len(labels),64):
        data = torch.from_numpy(pixels[i:i+64,None]).float().cuda()/255
        rows = model(data).squeeze(2).argmax(1).cpu().numpy()
        for row, label in zip(rows,labels[i:i+64]):
            text = "".join(LINE_ALPHABET[k] for j,k in enumerate(row) if k and (not j or k!=row[j-1])).strip()
            distance += Levenshtein.distance(text, label)
            exact += text == label
    return dict(exact=exact, total=len(labels), cer=round(distance/sum(map(len,labels)),5))


def train(root, old, epochs=6):
    torch.manual_seed(506)
    torch.set_num_threads(3)
    rng = random.Random(506)
    weights = old/"robust/reading.safetensors"
    model = init_net(weights)
    corpora = [arrays(path) for path in (root/"RU-train.npz",root/"NO-train.npz",root/"fields.npz",
                                         old/"RU/train.npz",old/"EN/train.npz")]
    sizes = [160, 64, 160, 256, 256]
    counts = [len(data[0]) for data in corpora]
    counts[3] = min(60000,counts[3])
    counts[2] *= 2
    print("samples", counts, flush=True)
    steps = sum(c//b for c,b in zip(counts, sizes))
    opt = torch.optim.AdamW(model.parameters(), lr=.0005, fused=True)
    schedule = torch.optim.lr_scheduler.OneCycleLR(opt,.0008, total_steps=steps*epochs, pct_start=.1)
    start = perf_counter()
    best = float("inf")
    for epoch in range(epochs):
        model.train()
        batches = []
        for group, ((x,_,_), n, count) in enumerate(zip(corpora,sizes,counts)):
            ids = torch.randperm(count) % len(x) if count>=len(x) else torch.randperm(len(x))[:count]
            batches.extend((group, idx) for idx in ids[:count//n*n].split(n))
        rng.shuffle(batches)
        for i,(g,ids) in enumerate(batches):
            x, y, lens = corpora[g]
            pixels = augment(x[ids].cuda().float()/255)
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda",dtype=torch.bfloat16):
                z = model(pixels.contiguous(memory_format=torch.channels_last))
            logits = z.float().squeeze(2).permute(2,0,1).log_softmax(2)
            loss = F.ctc_loss(logits,y[ids.cuda()],torch.full((len(ids),),logits.size(0)),lens[ids],
                              zero_infinity=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),5.)
            opt.step()
            schedule.step()
            if i%300 == 0:
                print(epoch+1,i,g,round(loss.item(),4),round(perf_counter()-start,1),flush=True)
        val = {lang:check(model,root/(lang+"-validation.npz"),3) for lang in ("RU","NO")}
        val["notebook"] = check(model,old/"RU/val.npz",10)
        score = sum(v["cer"] for v in val.values())
        info = dict(epoch=epoch+1, validation=val, elapsed=round(perf_counter()-start,1),samples=counts,
                    initial_sha=hashlib.sha256(weights.read_bytes()).hexdigest())
        print(json.dumps(info),flush=True)
        if score < best:
            best = score
            save_file({k:v.cpu().contiguous() for k,v in model.state_dict().items()},
                      root/"lines.safetensors", metadata={"alphabet": LINE_ALPHABET})
            (root/"lines.json").write_text(json.dumps(info,indent=2))
    model.load_state_dict(load_file(root/"lines.safetensors"))
    model.cpu().eval()
    torch.onnx.export(model,torch.zeros(1,1,32,LINE_WIDTH),str(root/"lines.onnx"),opset_version=13,
                      input_names=["image"],output_names=["text"],dynamo=False,
                      dynamic_axes={"image":{0:"batch",3:"width"},"text":{0:"batch",3:"time"}})


if __name__=="__main__":
    train(Path(sys.argv[1]),Path(sys.argv[2]))
