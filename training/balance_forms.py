"""Continue adaptation with multilingual batches to share batch normalization statistics."""
import sys
from pathlib import Path
import hashlib
import json
from time import perf_counter
import torch
from torch.nn import functional as F
from safetensors.torch import load_file, save_file

from train_forms import init_net, arrays, check, augment, LINE_WIDTH, LINE_ALPHABET


def train(root, old, epochs=5, modern=None, resume=None):
    torch.manual_seed(622)
    torch.set_num_threads(3)
    start = perf_counter()
    target = modern or root
    weights = root / ("balanced.safetensors" if modern else "lines.safetensors")
    if resume:
        weights = resume/'balanced.safetensors'
    model = init_net(old/"robust/reading.safetensors")
    model.load_state_dict(load_file(weights))
    datasets = [arrays(path) for path in (root/"NO-train.npz", root/"RU-train.npz", root/"fields.npz",
                                         old/"RU/train.npz", old/"EN/train.npz")]
    batch = [32,56,16,12,4]
    if modern:
        datasets.append(arrays(modern/"modern-train.npz"))
        batch = [40,32,8,12,4,24]
    if resume:
        datasets.append(arrays(resume/'modern-train.npz'))
        batch = [40,20,4,8,4,32,12]
    steps = len(datasets[0][0])//batch[0] if modern else len(datasets[1][0])//batch[1]
    opt = torch.optim.AdamW(model.parameters(), lr=.00023, fused=True)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps*epochs,eta_min=.00002)
    best = float("inf")
    for epoch in range(epochs):
        model.train()
        streams = []
        for (x,_,_), n in zip(datasets, batch):
            indices = torch.cat([torch.randperm(len(x)) for _ in range(1+steps*n//len(x))])
            streams.append(indices[:steps*n].split(n))
        for i, groups in enumerate(zip(*streams)):
            images, targets, lengths = [], [], []
            for (x,y,lens),ids in zip(datasets, groups):
                pixels = augment(x[ids].cuda().float()/255)
                images.append(F.pad(pixels,(0,LINE_WIDTH-x.size(3))))
                targets.append(F.pad(y[ids.cuda()],(0,LINE_WIDTH//8-y.size(1))))
                lengths.append(lens[ids])
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda",dtype=torch.bfloat16):
                z = model(torch.cat(images).contiguous(memory_format=torch.channels_last))
            logits = z.float().squeeze(2).permute(2,0,1).log_softmax(2)
            loss = F.ctc_loss(logits,torch.cat(targets),torch.full((sum(batch),),logits.size(0)),torch.cat(lengths))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),5.)
            opt.step()
            schedule.step()
            if i%400==0:
                print(epoch+1,i,round(loss.item(),4),round(perf_counter()-start,1),flush=True)
        val = {lang:check(model, root/(lang+"-validation.npz"),3) for lang in ("RU","NO")}
        val["notebook"] = check(model,old/"RU/val.npz",10)
        if modern:
            val["modern"] = check(model,modern/"modern-validation.npz")
        score = sum(v["cer"] for v in val.values())
        info = dict(epoch=epoch+1,validation=val,elapsed=round(perf_counter()-start,1),
                    batch=batch,steps=steps,initial_sha=hashlib.sha256(weights.read_bytes()).hexdigest())
        print(json.dumps(info),flush=True)
        if score < best:
            best = score
            save_file({k:v.cpu().contiguous() for k,v in model.state_dict().items()},
                      target/"balanced.safetensors", metadata={"alphabet":LINE_ALPHABET})
            (target/"balanced.json").write_text(json.dumps(info,indent=2))
    model.load_state_dict(load_file(target/"balanced.safetensors"))
    model.cpu().eval()
    torch.onnx.export(model,torch.zeros(1,1,32,LINE_WIDTH),str(target/"balanced.onnx"),opset_version=13,
                      input_names=["image"],output_names=["text"],dynamo=False,
                      dynamic_axes={"image":{0:"batch",3:"width"},"text":{0:"batch",3:"time"}})


if __name__=="__main__":
    if len(sys.argv)==4:
        train(Path(sys.argv[1]),Path(sys.argv[2]),epochs=4,modern=Path(sys.argv[3]))
    else:
        train(Path(sys.argv[1]),Path(sys.argv[2]))
