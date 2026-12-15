"""Measure matched pairs using the very same synthetic scans and segmentation for both readers."""
import hashlib, json, os, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np
import forms
import hub
import handwriting

KINDS=("name","address","contact","identifier")


def prepare(source,out):
    with np.load(source/"modern-test.npz") as data:
        x,y=data["x"],data["y"]
    rows=[]
    pixels=[]
    for i in range(128):
        pair=i//2
        ids=[4*i,4*i+1,8*pair+2+4*(pair%2),4*i+3]
        sample=i%9
        crops=x[:36].copy()
        crops[4*sample:4*sample+4]=x[ids]
        payload,_=forms.render("NO",0 if i%2==0 else 2,("plain","tilt","perspective")[i%3],sample,crops)
        def capture(values,*,norwegian):
            outputs=[]
            for crop in values:
                outputs.append((str(len(pixels)),1.))
                pixels.append(handwriting.word_pixels(crop,handwriting.LINE_WIDTH))
            return outputs
        with patch.object(handwriting,"read_lines",capture):
            items=forms.form_fields.read(forms.media.picture(payload),forms.server.form_ocr,
                                         forms.server.TEXT_CATEGORIES)["words"]
        rows.append(dict(doc=hashlib.sha256(payload).hexdigest(),truth=y[ids].tolist(),items=items))
        if i%16==15:
            print(i+1,flush=True)
    np.savez(out/"pair-input.npz",pixels=np.array(pixels),rows=json.dumps(rows))


def measure(rows,values):
    os.environ["REDACTOR_EMBED_URL"]=""
    exact=[0]*4
    corrections=[]
    predicted={}
    contacts={"phone":0,"email":0}
    source_ids={}
    start=perf_counter()
    with TemporaryDirectory() as tmp:
        db=Path(tmp)/"pairs.db"
        vault=hub.KnowledgeHub(db)
        try:
            for i,row in enumerate(rows):
                fields=[]
                doc=bytes.fromhex(row["doc"])
                for j,kind in enumerate(KINDS):
                    matches=[item for item in row["items"] if item["kind"]==kind]
                    if len(matches)!=1:
                        continue
                    text=" ".join(values[int(k)][0] for k in matches[0]["text"].split()).strip()
                    if j==2 and text:
                        predicted.setdefault(hub.canonical_key("contact",text),[]).append(i)
                    if text==row["truth"][j]:
                        if j==2:
                            contacts["email" if "@" in text else "phone"]+=1
                        fields.append(dict(kind=kind,text=text,confirmed=True))
                        exact[j]+=1
                if fields:
                    source_ids[vault.ingest_reviewed_form(doc,0,fields)["id"]]=i
                if not any(f["kind"]=="contact" for f in fields):
                    corrections.append((i,doc,fields+[dict(kind="contact",text=row["truth"][2],confirmed=True)]))
            def pairs():
                graph=vault.graph(max_entities=150)
                found=set()
                for node in graph["nodes"]:
                    if node["kind"]=="contact" and node["sourceCount"]>=2:
                        ids=sorted(source_ids[int(e["target"].split(":")[1])] for e in graph["edges"]
                                   if e["source"]==node["id"] and e["relation"]=="MENTIONED_IN")
                        assert len(ids)==2 and ids[0]%2==0 and ids[0]+1==ids[1]
                        found.add(ids[0]//2)
                return found
            links=pairs()
            for i,doc,fields in corrections:
                source_ids[vault.ingest_reviewed_form(doc,0,fields)["id"]]=i
            assert pairs()==set(range(64))
        finally:
            vault.close()
        size=db.stat().st_size
    raw_pairs=[(a,b) for group in predicted.values() for a in group for b in group if a<b]
    false=sum(a//2!=b//2 for a,b in raw_pairs)
    return dict(contactExact=contacts,rawMatched=len(raw_pairs)-false,rawFalse=false,documents=len(rows),detected=sum(len(r["items"]) for r in rows),exact=exact,
                pairs=len(links),phonePairs=sum(k%2==0 for k in links),emailPairs=sum(k%2 for k in links),
                corrected=len(corrections),after=64,bytes=size,storageSeconds=round(perf_counter()-start,3))


if __name__=="__main__":
    source,out=map(Path,sys.argv[1:3])
    if len(sys.argv)==3:
        prepare(source,out)
    else:
        with np.load(out/"pair-input.npz") as data:
            x,rows=data["pixels"],json.loads(str(data["rows"]))
        if sys.argv[3]=="previous":
            handwriting.MODEL=source/"Salmon Windows/app/reading.onnx"
            handwriting.NO_SHA="51ef95c867b1cc90ad8543e9aaef07606de722a04ca434fa6b9df3d1944ee4a1"
        elif sys.argv[3]=="candidate":
            handwriting.MODEL=out/"reading.onnx"
            handwriting.NO_SHA=hashlib.sha256((out/"norwegian.onnx").read_bytes()).hexdigest()
        result=measure(rows,handwriting.predict(x,lines=True,norwegian=True))
        print(result)
        (out/f"pairs-{sys.argv[3]}.json").write_text(json.dumps(result,indent=2))
