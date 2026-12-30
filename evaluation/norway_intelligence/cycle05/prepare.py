from boundary import *

group, step = sys.argv[1:]
manifest = read(here5 / (group + ".json"))
if step == "extract":
    import server, pymupdf
elif step == "detect":
    check_pins()
    sys.path.insert(0, str(lab / "rizzo-pii/src/app"))
    from onnx_ner import OnnxTokenClassifier

    model = OnnxTokenClassifier(str(folder), intra_op_threads=4)
else:
    raise ValueError(step)
for i, info in manifest["ids"].items():
    path = work / (i + ".pdf")
    assert digest(path) == info["sha"]
    src = work / (i + ".lines")
    t = ms()
    if step == "extract":
        with pymupdf.open(path) as doc:
            lines, failed = server.page_lines(doc[0])
        save(
            src,
            dict(
                lines=list(lines.items()),
                failed=failed or not lines,
                dt=ms() - t,
                ram=peak(),
            ),
        )
    else:
        z = read(src)
        text = "\n".join(l for j, (l, sp) in z["lines"])
        pred = None
        if not z["failed"] and not model.tokenizer.encode(text).overflowing:
            try:
                pred = [
                    [x["start"], x["end"], x["entity_group"], float(x["score"])]
                    for x in model(text)
                ]
            except Exception:
                pred = None
        save(
            work / (i + ".pred"),
            dict(pred=pred, dt=ms() - t, ram=peak(), source=digest(src)),
        )
print(group, step, peak())
