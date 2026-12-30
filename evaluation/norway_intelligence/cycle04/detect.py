from common04 import *
import math

group = sys.argv[1]
check_pins()
sys.path.insert(0, str(lab / "rizzo-pii/src/app"))
from onnx_ner import OnnxTokenClassifier

model = OnnxTokenClassifier(str(folder), intra_op_threads=4)
for i, text in inputs(group):
    t = ms()
    enc = model.tokenizer.encode(text)
    if enc.overflowing:
        raise ValueError("truncated")
    results = model(text)
    spans = []
    for x in results:
        a, b = x["start"], x["end"]
        assert x["word"] == text[a:b]
        spans.append([a, b, x["entity_group"], float(x["score"])])
    save(local / (i + ".pred"), dict(spans=spans, dt=ms() - t, ram=peak()))
print(group, "cpu", peak())
