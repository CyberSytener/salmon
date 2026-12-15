"""A/B comparison on held-out crops with fixed boundaries."""
import sys
import json
import hashlib
from pathlib import Path
import numpy as np
from rapidfuzz.distance import Levenshtein
from score_lines import handwriting


def run(source,out):
    report={}
    for key,path in [("previous",source/"Salmon Windows/app/norwegian.onnx"),("candidate",out/"norwegian.onnx")]:
        handwriting.MODEL=path.with_name("reading.onnx")
        handwriting.NO_SHA=hashlib.sha256(path.read_bytes()).hexdigest()
        metrics={}
        for file in (source/"modern-test.npz",source.parent/"NO-test.npz"):
            with np.load(file) as data:
                x,y=data["x"],data["y"].tolist()
            values=handwriting.predict(x,lines=True,norwegian=True)
            for i,(t,_) in enumerate(values):
                category="historical" if file.name=="NO-test.npz" else ("name","address","phone","identifier","name","address","email","identifier")[i%8]
                m=metrics.setdefault(category,dict(total=0,exact=0,errors=0,chars=0))
                m["total"]+=1
                m["exact"]+=int(t==y[i])
                m["errors"]+=Levenshtein.distance(t,y[i])
                m["chars"]+=len(y[i])
        report[key]=metrics
        print(key,{k:v["exact"] for k,v in metrics.items()})
    (out/"contacts.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
