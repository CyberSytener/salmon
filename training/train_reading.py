"""Train a compact bilingual CTC recognizer. Test labels are never used here."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from rapidfuzz.distance import Levenshtein
from safetensors.torch import save_file, load_file
import torch
from torch import nn
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
from handwriting import ALPHABET, HEIGHT, WIDTH


def block(a, b, stride=1, kernel=(3, 3)):
    return nn.Sequential(nn.Conv2d(a, b, kernel, stride, tuple(k//2 for k in kernel), bias=False),
                         nn.BatchNorm2d(b), nn.ReLU())


class Residual(nn.Module):
    def __init__(self, channels, kernel=(3, 3)):
        super().__init__()
        self.conv = nn.Sequential(block(channels, channels, kernel=kernel),
                                  nn.Conv2d(channels, channels, kernel, padding=tuple(k//2 for k in kernel), bias=False),
                                  nn.BatchNorm2d(channels))

    def forward(self, x):
        return F.relu(x + self.conv(x))


def recognizer():
    return nn.Sequential(block(1, 32, 2), block(32, 48), nn.MaxPool2d(2),
                         Residual(48), block(48, 96, (2, 1)), Residual(96),
                         block(96, 160, (2, 1)), Residual(160),
                         block(160, 192, (2, 1)), Residual(192, (1, 5)),
                         Residual(192, (1, 5)), nn.Dropout(0.15), nn.Conv2d(192, len(ALPHABET), 1))


def augment(x, strong=False):
    n = len(x)
    r = torch.rand((n, 6), device=x.device) * 2 - 1
    # Scale about the left edge, vary slant and rotation relative to the word centre.
    theta = torch.stack((1+.10*r[:, 0], .045*r[:, 1], .10*r[:, 0] + .018*r[:, 2],
                         .31*r[:, 3], 1+.12*r[:, 4], .11*r[:, 5]+.14*r[:, 3]), 1)
    if strong:
        # Rotate around each word centre, not the middle of its padded tensor.
        width = (x.amax(dim=2)[:, 0].flip(1) > .2).int().argmax(dim=1)
        centre = -width.float()/x.size(3)
        angle = .73*r[:, 3]
        theta[:, 3] = angle
        theta[:, 5] = .17*r[:, 5] - angle*centre
        theta[:, 4] += .09 * r[:, 3].abs()
    grid = F.affine_grid(theta.view(n, 2, 3), x.size(), align_corners=False)
    x = F.grid_sample(x, grid, align_corners=False)
    contrast = torch.rand((n, 1, 1, 1), device=x.device)*.6 + .66
    if strong:
        blurred = F.avg_pool2d(x, 3, stride=1, padding=1)
        x = torch.lerp(x, blurred, torch.rand_like(contrast)*.7)
    return (x*contrast + torch.randn_like(x)*(.075 if strong else .045)).clamp_(0, 1)


@torch.no_grad()
def evaluate(model, x, y):
    model.eval()
    errors = cases = 0
    for start in range(0, len(y), 256):
        indices = model(x[start:start+256].float()/255).squeeze(2).argmax(1).cpu().numpy()
        for row, target in zip(indices, y[start:start+256]):
            pred = "".join(ALPHABET[k] for i, k in enumerate(row) if k and (not i or k != row[i-1]))
            errors += Levenshtein.distance(pred, target)
            cases += pred == target
    return dict(cer=round(errors / sum(map(len, y)), 5), exact=round(cases / len(y), 5))


def export(folder):
    net = recognizer()
    net.load_state_dict(load_file(folder / "reading.safetensors"))
    net.eval()
    torch.onnx.export(net, torch.zeros(1, 1, HEIGHT, WIDTH), str(folder/"reading.onnx"), opset_version=13,
                      input_names=["pixels"], output_names=["logits"],
                      dynamic_axes={"pixels": {0: "batch"}, "logits": {0: "batch"}}, dynamo=False)


def train(args):
    torch.manual_seed(421)
    torch.set_num_threads(4)
    torch.backends.cudnn.allow_tf32 = True
    root = args.root
    train_images, targets, validation = [], [], {}
    for lang in ("RU", "EN"):
        with np.load(root / lang / "train.npz") as ds, np.load(root / lang / "val.npz") as val:
            assert not set(ds["pages"]) & set(val["pages"])
            train_images.append(torch.from_numpy(ds["x"][:, None]))
            targets.extend(ds["y"].tolist())
            validation[lang] = (torch.from_numpy(val["x"][::6, None]).cuda(), val["y"][::6].tolist())
    x = torch.cat(train_images)
    ru_size = len(train_images[0])
    del train_images
    ids = {ch:i for i, ch in enumerate(ALPHABET)}
    y = torch.tensor([[ids[c] for c in word.ljust(18, "_")] for word in targets], dtype=torch.long).cuda()
    lengths = torch.tensor(list(map(len, targets)))
    n = args.batch
    inp_len = torch.full((n,), WIDTH//4, dtype=torch.long)
    model = recognizer().to(device="cuda", memory_format=torch.channels_last)
    output = args.output or root
    output.mkdir(exist_ok=True, parents=True)
    if args.resume:
        model.load_state_dict(load_file(args.resume))
    opt = torch.optim.AdamW(model.parameters(), lr=.001, weight_decay=.008, fused=True)
    steps = (len(x) + 3*(len(x)-ru_size))//n
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=.0004 if args.resume else .002, pct_start=.12,
                                                 total_steps=steps*args.epochs)
    best = float("inf")
    t0 = perf_counter()
    print("train", len(x), "validation", {k:len(v[1]) for k,v in validation.items()}, "steps", steps, flush=True)
    for epoch in range(args.epochs):
        model.train()
        order = torch.cat([torch.arange(len(x)), torch.arange(ru_size, len(x)).repeat(3)])
        order = order[torch.randperm(len(order))][:n*steps]
        for idx, batch in enumerate(order.split(n)):
            opt.zero_grad(set_to_none=True)
            images = augment(x[batch].cuda().float()/255, strong=args.stress and idx % 2 == 0)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                logits = model(images.contiguous(memory_format=torch.channels_last))
            probs = logits.float().squeeze(2).permute(2, 0, 1).log_softmax(2)
            loss = F.ctc_loss(probs, y[batch.cuda()], inp_len, lengths[batch], zero_infinity=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.)
            opt.step()
            sched.step()
            if idx % 250 == 0:
                print(epoch+1, idx, round(loss.item(), 4), round(perf_counter()-t0, 1), flush=True)
        metrics = {lang:evaluate(model, *val) for lang, val in validation.items()}
        metrics.update(epoch=epoch+1, seconds=round(perf_counter()-t0, 2),
                       peak_mib=round(torch.cuda.max_memory_allocated()/2**20))
        score = metrics["RU"]["cer"] + metrics["EN"]["cer"]
        print(json.dumps(metrics), flush=True)
        if score < best:
            best = score
            save_file({k:v.contiguous().cpu() for k,v in model.state_dict().items()},
                      output/"reading.safetensors", metadata={"alphabet": ALPHABET})
            (output/"reading.json").write_text(json.dumps(metrics, indent=2))
    export(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--batch", type=int, default=256)
    parser.add_argument("--epochs", type=int, default=9)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--resume")
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--export-only", action="store_true")
    args = parser.parse_args()
    export(args.root) if args.export_only else train(args)
