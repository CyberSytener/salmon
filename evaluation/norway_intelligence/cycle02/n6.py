from paths import *
from choose import overlap
from fields import fields
import psutil

step, split, *modes = sys.argv[1:]
if step == "model":
    sys.path.insert(0, str(repo / "evaluation/small-qwen"))
    os.chdir(root / "small-qwen")
    hashes = read(base.parent / "weights.json")
    assert digest(Path("0.6B/model.safetensors")) == hashes["0.6B/model.safetensors"][0]
    assert (
        digest(Path("0.6B-adapter/adapter_model.safetensors"))
        == hashes["0.6B/adapter"][0]
    )
    sys.argv[1:] = ["0.6B"]
    import engine as e, policy
    from peft import PeftModel

    e.model = PeftModel.from_pretrained(
        e.model, "0.6B-adapter", is_trainable=False
    ).eval()
else:
    import server as s

    assert all(x["mode"] == "DISABLED" for x in s.saap_hooks.REGISTRY.status().values())
    packs = s.salmon_packs.load_builtin_packs()
for mode in modes:
    for i, d in inputs(split):
        source = read(local / (i + "." + mode))
        lines = {int(k): v for k, v in source["lines"].items()}
        f = local / (i + "." + mode + ".small")
        if step == "model":
            t = ms()
            rows = list(fields(lines))
            ss = list(dict.fromkeys(x for x, b in rows))
            tokens = [e.encode(x) for x in ss]
            with e.torch.inference_mode():
                scores = {
                    x: p
                    for j in range(0, len(ss), 16)
                    for x, p in zip(
                        ss[j : j + 16],
                        e.logits(tokens[j : j + 16]).softmax(-1).tolist(),
                    )
                }
            model = [
                [e.classes[policy.top(scores[x])], b, False]
                for x, b in rows
                if policy.top(scores[x])
            ]
            save(f, dict(dt=ms() - t, boxes=model))
            continue
        pred = read(f)
        t = ms()
        hits, _ = s.scan_page(
            0, lines, False, raster_text=mode != "native", review_indirect=True
        )
        hits.extend(
            s.salmon_packs.scan_lines_with_packs(
                lines, packs, categories=s.TEXT_CATEGORIES
            )
        )
        boxes = []
        for hit in hits:
            b = [hit["kind"], list(hit["box"]), False]
            if not hit.get("reviewOnly") and b not in boxes:
                boxes.append(b)
        for b in pred["boxes"]:
            if not any(overlap(b[1], v[1]) >= 0.98 for v in boxes):
                boxes.append(b)
        dt = ms() - t + pred["dt"]
        path = local / (i + (".pdf" if mode == "native" else ".scan"))
        data = path.read_bytes()
        t = ms()
        items = [dict(page=0, kind=k, box=b) for k, b, _ in boxes]
        out = s.export_pdf(data, items)
        s.pdf_verify.verify_exported_pdf(out, 1, s.masks_by_page(items, 1))
        (local / (i + "." + mode + ".export")).write_bytes(out)
        save(
            local / (i + "." + mode + ".n6"), dict(dt=dt, boxes=boxes, export=ms() - t)
        )
    print(mode, step, flush=True)
