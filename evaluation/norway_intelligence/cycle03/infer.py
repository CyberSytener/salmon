from ctx import *
import types

mode, g = sys.argv[1:]
docs = g + "-doc"
wire = g + "-wire"


def replay(name, split, changes):
    code = (old / (name + ".py")).read_text(encoding="utf-8-sig")
    for a, b in changes:
        assert a in code
        code = code.replace(a, b)
    sys.argv = [name, split]
    exec(compile(code, name, "exec"), {"__name__": "__main__"})


if mode == "extract":
    for i, d in inputs(docs):
        assert (
            digest(work / (i + ".pdf")) == read(here / (g + ".json"))["ids"][i]["pdf"]
        )
    original("ocr", "native", docs)
elif mode == "n6":
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    import torch

    torch.set_num_threads(4)
    os.chdir(root / "small-qwen")
    sys.argv = ["engine", "0.6B"]
    engine = sys.modules["engine"] = types.ModuleType("engine")
    code = (repo / "evaluation/small-qwen/engine.py").read_text(encoding="utf8")
    assert code.count('"cuda"') == 2
    exec(
        code.replace('"cuda"', '"cpu"').replace("torch.bfloat16", "torch.float32"),
        vars(engine),
    )
    original("n6", "model", docs, "native")
elif mode == "gliner":
    pin("gliner_multi_pii-v1")
    pin("microsoft")
    original("gliner_run", docs)
elif mode == "rizzo":
    pin("rizzo-pii-0.3B")
    sys.path.insert(0, str(lab / "rizzo-pii/src/app"))
    from onnx_ner import OnnxTokenClassifier

    model = OnnxTokenClassifier(str(lab / "rizzo-pii-0.3B"), intra_op_threads=4)
    for i, d in inputs(docs):
        t = ms()
        spans = model(d["text"])
        save(
            work / (i + ".rizzo"),
            dict(
                dt=ms() - t,
                pred=[[x["start"], x["end"], x["entity_group"]] for x in spans],
            ),
        )
elif mode == "mini":
    pin("privaite-pii-minilm")
    original("mini", wire)
elif mode == "opf":
    pin("privacy-filter")
    replay(
        "competitors",
        wire,
        [
            ("for i, d in inputs(split):", "for i, d in inputs(split):"),
            ('text = d["text"]\n        f =', "break\n        f ="),
            ("hits = await pf.detect(text)", "hits = []"),
            ('if split == "free":', "if True:"),
        ],
    )
elif mode == "4b":
    replay("gateway", wire, [('["stock", "adapted"]', '["adapted"]')])
else:
    raise ValueError(mode)
save(work / (g + "." + mode + ".peak"), peak())
print(g, mode, peak())
