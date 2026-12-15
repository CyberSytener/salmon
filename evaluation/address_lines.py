"""Check exported pixels on the continuation and neighbouring controls."""
import json,sys
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
import forms


def run(source,out):
    results=[]
    for lang in ("NO","RU"):
        with np.load(source/f"{lang}-validation.npz") as ds:
            crops=ds["x"][80:116]
        for i in range(9):
            template,style=i//3,("plain","tilt","perspective")[i%3]
            line=Image.new("L",(480,54))
            font=ImageFont.truetype("segoepr.ttf",36)
            text=("0123 Oslo" if lang=="NO" else "123456 Москва")
            ImageDraw.Draw(line).text((1,0),text,fill=255,font=font)
            payload,layers=forms.render(lang,template,style,i,crops,np.asarray(line))
            for kind in ("photo","pdf"):
                row=forms.check(payload,layers,kind,template)
                row["passed"]=row["passed"] and row["addressLines"]==2
                results.append(dict(lang=lang,style=style,kind=kind,template=template,**row))
                if not row["passed"]:
                    print(lang,i,kind,row,flush=True)
    (out/"addresses.json").write_text(json.dumps(results,indent=2))
    print(sum(x["passed"] for x in results),len(results))


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
