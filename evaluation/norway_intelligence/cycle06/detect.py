from common06 import *

check_pins()
sys.path.insert(0, str(lab / "rizzo-pii/src/app"))
from onnx_ner import OnnxTokenClassifier

model = OnnxTokenClassifier(str(folder), intra_op_threads=4)
for doc, path, lines in inputs():
    text = "\n".join(l for l, sp in lines.values())
    t = ms()
    if model.tokenizer.encode(text).overflowing:
        raise ValueError("truncation")
    pred = [
        [x["start"], x["end"], x["entity_group"], float(x["score"])]
        for x in model(text)
    ]
    save(
        work6 / (doc + ".pred"),
        dict(
            pred=pred,
            source=digest(path),
            layout=fingerprint(list(lines.items())),
            dt=ms() - t,
            ram=peak(),
        ),
    )
    print(doc, len(pred))
