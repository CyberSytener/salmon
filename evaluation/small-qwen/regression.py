from benchmark import gray, identify, load_templates
from exports import check, read, root, pdf

templates, _ = load_templates(root)
for d in read("cases"):
    with pdf.open(root / (d["key"] + ".pdf")) as doc:
        found, boxes = identify(gray(doc[0]), templates)
        assert found == d["key"].split("-")[0]
    d["rules"] += boxes
    row = check(d, {"registered": {}})["registered"]
    print(d["key"], row["missed"], row["black"], flush=True)
    assert not row["missed"]
