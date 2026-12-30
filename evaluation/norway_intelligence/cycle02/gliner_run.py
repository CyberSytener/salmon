from paths import *

os.chdir(lab)
sys.path.insert(0, str(lab / "glpkgs"))
sys.path.append(str(lab / "env/Lib/site-packages"))
import torch, psutil

torch.set_num_threads(4)
from gliner import GLiNER
from detector import gliner_layer as l

model = GLiNER.from_pretrained(str(lab / "gliner_multi_pii-v1"), local_files_only=True)
l._model = model
for split in sys.argv[1:]:
    for i, d in inputs(split):
        text = d["text"]
        t = ms()
        a = model.predict_entities(
            text, ["person", "email", "phone number", "address"], threshold=0.5
        )
        save(
            local / (i + ".gliner"),
            dict(
                dt=ms() - t,
                pred=[[v["start"], v["end"], v["label"]] for v in a],
                ram=psutil.Process().memory_info().peak_wset,
            ),
        )
        t = ms()
        fuzzy = l.detect_gliner(text)
        save(
            local / (i + ".fuzzy"),
            dict(
                dt=ms() - t,
                pred=[[v.start, v.end, v.entity_type, v.score] for v in fuzzy],
            ),
        )
    print(split, "OK")
