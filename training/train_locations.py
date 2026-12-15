"""Train an anchor-free word detector on the notebook patches."""
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from safetensors.torch import save_file
import torch
from torch import nn
import torch.nn.functional as F
from train_reading import Residual, block


class Locator(nn.Module):
    def __init__(self):
        super().__init__()
        self.local = nn.Sequential(block(1, 24, 2), block(24, 48, 2), Residual(48))
        self.context = nn.Sequential(block(48, 80, 2), Residual(80), block(80, 112, 2),
                                     Residual(112), Residual(112), block(112, 64),
                                     nn.Upsample(scale_factor=4, mode="nearest"))
        self.head = nn.Sequential(block(112, 64), Residual(64), nn.Conv2d(64, 5, 1))

    def forward(self, x):
        features = self.local(x)
        return self.head(torch.cat([features, self.context(features)], 1))


if __name__ == "__main__":
    torch.manual_seed(2017)
    root = Path(sys.argv[1])
    x = torch.from_numpy(np.fromfile(root/"loc-images.bin", np.uint8).reshape(-1, 1, 320, 320))
    y = torch.from_numpy(np.fromfile(root/"loc-targets.bin", np.uint8).reshape(-1, 5, 80, 80))
    assert len(x) == len(y)
    torch.set_num_threads(3)
    model = Locator().to("cuda", memory_format=torch.channels_last)
    n = 24
    epochs = 5
    opt = torch.optim.AdamW(model.parameters(), lr=.002, fused=True)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, .002, epochs=epochs, steps_per_epoch=len(x)//n, pct_start=.12)
    start = perf_counter()
    print("patches", len(x), flush=True)
    for epoch in range(epochs):
        for step, ids in enumerate(torch.randperm(len(x))[:len(x)//n*n].split(n)):
            image = x[ids].cuda().float()
            target = y[ids].cuda().float()/4
            if step%2:
                image = image.flip(3)
                target = target[:, [0,3,2,1,4]].flip(3)
            local = F.avg_pool2d(image, 17, stride=1, padding=8, count_include_pad=False)
            ink = ((local-image)/100).clamp(-.5, 1.6)
            ink = ink * (.7+torch.rand((n,1,1,1), device="cuda")*.65) + .02*torch.randn_like(ink)
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                output = model(ink.contiguous(memory_format=torch.channels_last)).float()
            mask = target[:,0]
            scores = output[:,0]
            weights = (mask-scores.sigmoid()).abs().square()
            focal = F.binary_cross_entropy_with_logits(scores, mask, reduction="none")*weights
            error = (output[:,1:] - torch.log(target[:,1:].clamp(min=.25))).abs()
            loss = ((focal+mask*error.mean(1)).sum() / mask.sum().clamp(min=1))
            loss.backward()
            opt.step()
            sched.step()
            if step%125 == 0:
                print(epoch+1, step, round(loss.item(),4), round(perf_counter()-start,2),flush=True)
        save_file({k:v.contiguous().cpu() for k,v in model.state_dict().items()},root/"locate.safetensors")
    model.eval().cpu()
    torch.onnx.export(model, torch.zeros(1,1,320,320), str(root/"locate.onnx"), opset_version=13,
                      input_names=["image"], output_names=["map"], dynamo=False,
                      dynamic_axes={"image":{2:"h",3:"w"},"map":{2:"rows",3:"cols"}})
