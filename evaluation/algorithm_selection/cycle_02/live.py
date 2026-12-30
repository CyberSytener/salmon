"""One known raster, fresh local models and fresh rules through verified export."""

import os, sys

sys.path.append(os.environ["SAAP_SITE"])
from acquire import *
from controller import Controller, select
from features import page, document
from error_overlap import Replay, policy
import gpu


def fields_from(lines, masks):
    fields = []
    boxes = []
    covered = {tuple(m["box"]) for m in masks}
    for i, (s, spans) in lines.items():
        for match in re.finditer(r"[^|]+", s):
            part = match[0].strip()
            v = part.split(":", 1)[-1].strip()
            if not v:
                continue
            start = s.rfind(v, match.start(), match.end())
            b = [box for a, z, box in spans if a < start + len(v) and z > start]
            if not b:
                continue
            box = tuple(f(p[k] for p in b) for k, f in enumerate([min, min, max, max]))
            fields.append((i, part, v, box in covered))
            boxes.append(box)
    return fields, boxes


def run(d, mode):
    data = (root / (d["key"] + ".pdf")).read_bytes()
    t = clock()
    with pdf.open(stream=data, filetype="pdf") as doc:
        p = doc[0]
        ev, ctx = timed(p)
        with ctx:
            lines, fail, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
        assert not fail and not opts["projection"]
        m = scan(lines, opts)
        fields, boxes = fields_from(lines, m)
        start = clock()
        x = document([page([s for _, s, _, _ in fields], boxes, False)])
        feature = clock() - start
        ss = list(dict.fromkeys(s for i, s, v, c in fields if not c))
        t0 = clock()
        a = gpu.predict(gpu.small, ss)
        t1 = clock()
        subset = [s for s in ss if mode != "C0" or policy.escalate(s, a[s])]
        t2 = clock()
        b = gpu.predict(gpu.medium, subset)
        t3 = clock()
        engine = Replay.__new__(Replay)
        engine.cache = {"0.6B": a, "1.7B": b, "select1.7B": b}
        state = Controller()
        keep, arb = select(fields, engine, mode, state)
        assert not state.fail
        m = merge(m, [dict(page=0, box=boxes[n]) for n, k in keep])
        if mode == "C4":
            ts = clock()
            regions = rois(lines)
            state.routing += clock() - ts
            for rect in regions:
                extra = state.step("roi300", rect, 100, lambda: crop_scan(p, rect, 300))
                if extra:
                    m = merge(m, extra[0])
                    ev += extra[1]
        end = clock()
        orig = forms.gray(p)
    z = verify(data, m, orig, d["gold"])
    total = (end - t) * 1000 + z["export_ms"] + z["verify_ms"]
    return dict(
        z,
        total_ms=total,
        infer_ms=(t1 - t0 + t3 - t2) * 1000,
        ocr_ms=sum(r["ms"] for r in ev),
        feature_ms=feature * 1000,
        route_ms=(state.routing + t2 - t1) * 1000,
        arb_ms=arb * 1000,
        review=state.review,
        batches=(len(a) + 11) // 12 + (len(b) + 11) // 12,
    )


d = read(root / "cases.json")[-1]
out = {"load_ms": gpu.load, "C0": [], "C4": []}
for j in range(4):
    for k in (["C0", "C4"] if j % 2 == 0 else ["C4", "C0"]):
        z = run(d, k)
        out[k].append(z)
        print(k, z["total_ms"], z["hits"], flush=True)
        out.update(
            peak_ram=psutil.Process().memory_info().peak_wset / 2**20,
            peak_gpu=gpu.torch.cuda.max_memory_allocated() / 2**20,
        )
        save("live.json", out)
