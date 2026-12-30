"""Local paired field inference on a fixed native subset. No raw text outputs."""

import sys, os

sys.path.append(os.environ["SAAP_SITE"])
from evaluate import *
from shadow import suggestion
from arbitration import metadata, policy, KINDS
import gpu, re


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
            fields.append((part, v, box in covered))
            boxes.append(box)
    return fields, boxes


def run():
    output = BASE / "gpu_holdout.json"
    assert not output.exists()
    rows = []
    start = clock()
    cpu = process_time()
    for d, r, rank in load():
        if rank > 2:
            continue
        payload = base_data(d)
        with pdf.open(stream=payload, filetype="pdf") as doc:
            p = doc[0]
            im = forms.gray(p)
            t = clock()
            lines, failed, m, _ = baseline(p, False)
            fields, boxes = fields_from(lines, m)
            ss = list(dict.fromkeys(s for s, v, c in fields if not c))
            common = clock() - t
            t = clock()
            a = gpu.predict(gpu.small, ss)
            small = clock() - t
            sel = [s for s in ss if policy.escalate(s, a[s])]
            t = clock()
            select = gpu.predict(gpu.medium, sel)
            select_sec = clock() - t
            t = clock()
            full = gpu.predict(gpu.medium, ss)
            full_sec = clock() - t
            methods = {}
            for mode in ("P1", "EA1", "EA2", "P4", "P6"):
                t = clock()
                extra = []
                review = 0
                for (s, v, c), box in zip(fields, boxes):
                    if c:
                        continue
                    x = policy.top(a[s])
                    y = policy.top(full[s])
                    label = (
                        policy.decide(s, a[s], select.get(s))
                        if mode == "P1"
                        else x or y
                    )
                    if mode == "EA2" and metadata(s):
                        label = 0
                    if not label:
                        continue
                    if (
                        mode in ("P4", "P6")
                        and suggestion(metadata(s), v, conflict=x != y) == "REVIEW"
                    ):
                        review += 1
                    extra.append(dict(page=0, box=box, kind=KINDS[label]))
                if mode == "P6":
                    extra += proposals(lines)
                z = merge(m, extra)
                arb = clock() - t
                sc = score(payload, z, im, d)
                sec = small + (select_sec if mode == "P1" else full_sec)
                calls = (len(ss) + 11) // 12 + (
                    (len(sel) if mode == "P1" else len(ss)) + 11
                ) // 12
                methods[mode] = dict(
                    sc,
                    review=bool(review or failed),
                    suggestions=review,
                    model_calls=calls,
                    infer_ms=sec * 1000,
                    stage_ms=arb * 1000,
                    ms=(common + sec + arb) * 1000 + sc["export_ms"] + sc["verify_ms"],
                )
            rows.append(
                dict(
                    id=r["id"],
                    family=d["family_id"],
                    source=d["source_id"],
                    categories=[e["category"] for e in d["entities"]],
                    methods=methods,
                )
            )
    save(
        output,
        dict(
            rows=rows,
            seconds=clock() - start,
            cpu_seconds=process_time() - cpu,
            ram=psutil.Process().memory_info().peak_wset / 2**20,
            vram=gpu.torch.cuda.max_memory_allocated() / 2**20,
            load_ms=gpu.load,
        ),
    )


if __name__ == "__main__":
    run()
