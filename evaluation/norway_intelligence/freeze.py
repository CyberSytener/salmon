from common import *
import random


def pin(f, value):
    if f.exists():
        assert read(f) == value
    else:
        save(f, value)


r = random.Random(901)
test = read(here / "test.json")
dev = read(here / "dev.json")
order = []
for scan in (False, True):
    for lang in ["nb", "nn", "en", "mixed"]:
        ids = [
            i for i, d in test.items() if d["language"] == lang and d["scan"] == scan
        ]
        r.shuffle(ids)
        order += ids[: 1 if scan else 4]
ids = list(test.keys() - set(order))
ids.sort()
r.shuffle(ids)
pin(
    here / "plan.json",
    dict(
        paired=order,
        order=order + list(dev) + ids,
        primary="missed PERSON, then documents with misses, then extras",
        hybrid="N0 union best of N1 N2 N5 by dev",
        threshold=0.5,
    ),
)
print(len(order), len(test), len(dev), sum(x["targets"] for x in test.values()))


def weights():
    w = {}
    for size in ["0.6B", "1.7B"]:
        folder = root / "small-qwen" / size
        for item in read(folder / "manifest.json")["siblings"]:
            n = item["rfilename"]
            if n.endswith(".safetensors"):
                f = folder / n
                assert digest(f) == item["lfs"]["sha256"]
                w[size + "/" + n] = [item["lfs"]["sha256"], f.stat().st_size]
        for f in (root / "small-qwen" / (size + "-adapter")).glob("*.safetensors"):
            w[size + "/adapter"] = [digest(f), f.stat().st_size]
    f = root / "repo/work/models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf"
    assert (
        digest(f) == "94af1faeffd21caeb806ec5c754682c9f5c0687cc219f46e6d0ea41fbd9891f3"
    )
    w["4B"] = [digest(f), f.stat().st_size]
    base = root / "norway-lab/Lib/site-packages/nb_core_news_sm/nb_core_news_sm-3.8.0"
    for f in sorted(base.rglob("*")):
        if f.is_file():
            w["ner/" + f.relative_to(base).as_posix()] = [digest(f), f.stat().st_size]
    pin(here / "weights.json", w)


weights()
