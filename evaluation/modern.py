"""Compare ONNX models and verify confirmed field links in an isolated knowledge store."""
from pathlib import Path
import sys, json, os
from tempfile import TemporaryDirectory

import numpy as np
from score_lines import evaluate, handwriting
import hub

def graph_test(root):
    os.environ["REDACTOR_EMBED_URL"]=""
    with np.load(root/"modern-test.npz") as data:
        labels = data["y"].tolist()
        results = handwriting.predict(data["x"],lines=True,norwegian=True)
    exact = [i for i,(text,_) in enumerate(results) if text==labels[i] and i%4==2]
    assert len(exact)>=2
    a,b = [results[i][0] for i in exact[:2]]
    def field(text):
        return dict(kind="contact",text=text,confirmed=True)
    with TemporaryDirectory() as tmp:
        db = Path(tmp)/"test.db"
        vault = hub.KnowledgeHub(db)
        try:
            try:
                vault.ingest_reviewed_form(b"sheet1",0,[dict(field(a),confirmed=False)])
                raise AssertionError("unconfirmed link")
            except ValueError:
                pass
            assert not vault.graph()["nodes"]
            def store(doc,value):
                return vault.ingest_reviewed_form(doc,0,[field(value)])["id"]
            id1 = store(b"sheet1",a)
            id2 = store(b"sheet2",a)
            assert id1!=id2 and id2==store(b"sheet2",a)
            graph = vault.graph()
            assert len([e for e in graph["edges"] if e["relation"]=="MENTIONED_IN"])==2
            assert any(n.get("sourceCount")==2 for n in graph["nodes"])
            assert a not in json.dumps(graph)
            exported = vault.export_sanitized_source(id1)[1]
            assert a.encode() not in exported and b"[CONTACT_" in exported
            assert store(b"sheet2",b)==id2
            assert not any(n.get("sourceCount")==2 for n in vault.graph()["nodes"])
        finally:
            vault.close()
        vault=hub.KnowledgeHub(db)
        try:
            nodes=vault.graph()["nodes"]
            assert len(nodes)==4
            assert a not in json.dumps(nodes) and b not in json.dumps(nodes)
        finally:
            vault.close()
        assert all(s.encode() not in db.read_bytes() for s in (a,b))
        return dict(documents=2,sharedBefore=1,sharedAfter=0,reopened=True,bytes=db.stat().st_size)

if __name__=="__main__":
    path=Path(sys.argv[1])
    report={}
    for model in ("baseline","modern"):
        report[model]={k:evaluate(file,True,norwegian=model=="modern") for k,file in {
            "modern":path/"modern-test.npz","NO":path.parent/"NO-test.npz","RU":path.parent/"RU-test.npz"}.items()}
        print(model, report[model],flush=True)
    report["graph"]=graph_test(path)
    print(report["graph"])
    (path/"scores.json").write_text(json.dumps(report,indent=2))
