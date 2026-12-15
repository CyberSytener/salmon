"""Ground truth acts as reviewer only in a disposable test vault."""
from pathlib import Path
import os, json, sys
from tempfile import TemporaryDirectory
import numpy as np
import forms
import hub


def run(root):
    os.environ["REDACTOR_EMBED_URL"] = ""
    with np.load(root/"modern-test.npz") as data:
        x,y = data["x"],data["y"]
    # Two separate forms per case, sharing a known contact (alternating phone and email).
    results, corrections = [], []
    with TemporaryDirectory() as tmp:
        db = Path(tmp)/"vault.db"
        vault = hub.KnowledgeHub(db)
        try:
            for pair in range(6):
                for variant in range(2):
                    i=2*pair+variant
                    ids=[4*i,4*i+1,8*pair+2+4*(pair%2),4*i+3]
                    sample=i%9
                    crops=x[:36].copy()
                    crops[sample*4:sample*4+4]=x[ids]
                    style=("plain","tilt","perspective")[i%3]
                    payload,layers=forms.render("NO",0 if not variant else 2,style,sample,crops)
                    im=forms.media.picture(payload)
                    words=forms.form_fields.read(im,forms.server.form_ocr,forms.server.TEXT_CATEGORIES)["words"]
                    fields=[]
                    correct=[]
                    for kind,index in zip(("name","address","contact","identifier"),ids):
                        matches=[w for w in words if w["kind"]==kind]
                        truth=str(y[index])
                        exact=len(matches)==1 and matches[0]["text"]==truth
                        correct.append(exact)
                        if exact:
                            fields.append(dict(kind=kind,text=truth,confirmed=True))
                    if fields:
                        vault.ingest_reviewed_form(payload,0,fields)
                    if not correct[2]:
                        corrections.append((payload,fields+[dict(kind="contact",text=str(y[ids[2]]),confirmed=True)]))
                    results.append(dict(pair=pair,variant=variant,style=style,fields=len(words),exact=correct))
            graph=vault.graph()
            linked=[n for n in graph["nodes"] if n.get("kind")=="contact" and n["sourceCount"]==2]
            expected=sum(results[i]["exact"][2] and results[i+1]["exact"][2] for i in range(0,12,2))
            assert len(linked)==expected
            assert not any(str(y[8*i+2+4*(i%2)]) in json.dumps(graph) for i in range(6))
            for payload,fields in corrections:
                vault.ingest_reviewed_form(payload,0,fields)
            reviewed=vault.graph()
            corrected=sum(n.get("kind")=="contact" and n.get("sourceCount")==2 for n in reviewed["nodes"])
            assert corrected==6
            report=dict(afterReview=corrected,correctedFields=len(corrections),forms=len(results),fields=sum(r["fields"] for r in results),
                        exact=sum(sum(r["exact"]) for r in results),linked=len(linked),possible=6,
                        byKind=np.sum([r["exact"] for r in results],axis=0).tolist())
            print(report)
            (root/"form-graph.json").write_text(json.dumps(dict(report=report,rows=results),indent=2))
        finally:
            vault.close()


if __name__=="__main__":
    run(Path(sys.argv[1]))
