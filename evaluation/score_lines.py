"""Measure greedy ONNX reading and optional spelling suggestions on isolated handwritten crops."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from rapidfuzz.distance import Levenshtein

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"outputs/redactor"))
import handwriting


def evaluate(path, lines, *, norwegian=False):
    with np.load(path) as data:
        x, labels = data["x"], data["y"].tolist()
    suggestions = None if lines else []
    start = perf_counter()
    outputs = handwriting.predict(x,lines=lines,suggestions=suggestions,norwegian=norwegian)
    seconds = round(perf_counter()-start,2)
    raw = [t for t,_ in outputs]
    assert len(outputs)==len(labels)

    def score(values):
        errors = sum(Levenshtein.distance(t,r) for t,r in zip(values,labels))
        return dict(exact=sum(t==r for t,r in zip(values,labels)),errors=errors,
                    cer=round(errors/sum(map(len,labels)),6))

    report = dict(samples=len(labels), chars=sum(map(len,labels)),seconds=seconds,raw=score(raw))
    if suggestions is not None:
        assert len(suggestions)==len(labels)
        report.update(suggested=sum(map(bool,suggestions)),
                      fixed=sum(t==r for t,r in zip(suggestions,labels) if t),
                      spoiled=sum(t==r for t,r,s in zip(raw,labels,suggestions) if s),
                      if_accepted=score([s or t for s,t in zip(suggestions,raw)]))
    return report


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("--notebooks",type=Path)
    parser.add_argument("--split",choices=["validation","test"],default="test")
    args = parser.parse_args()
    if args.notebooks:
        split = "val" if args.split=="validation" else args.split
        report = {"notebook":evaluate(args.notebooks/"RU"/(split+".npz"),False)}
        prefix = "suggestions"
    else:
        report = {lang:evaluate(args.root/f"{lang}-{args.split}.npz",True) for lang in ("RU","NO")}
        prefix = "transcription"
    result = json.dumps(report,indent=2)
    print(result)
    (args.root/f"{prefix}-{args.split}.json").write_text(result)
