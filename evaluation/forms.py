"""Evaluate field redaction on synthetic forms containing held-out real handwriting."""
import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageFont, ImageDraw
import pymupdf

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"outputs/redactor"))
import server
import media
import form_fields

DESIGNS = {
    "RU": [("Заявление", "ФИО", "Адрес", "Телефон", "Паспорт", "Статус"),
           ("Договор", "Получатель", "Адрес проживания", "Эл. почта", "Номер счёта", "Сумма"),
           ("Анкета", "Фамилия", "Место жительства", "Мобильный", "Номер клиента", "Отдел")],
    "NO": [("Søknad", "Navn", "Adresse", "Telefon", "Fødselsnummer", "Status"),
           ("Avtale", "Fullt navn", "Postadresse", "E-post", "Kontonummer", "Pris"),
           ("Skjema", "Søker", "Gateadresse", "Mobil", "Kundenummer", "Avdeling")],
}


def render(lang, template, style, sample, crops, continuation=None):
    titles = DESIGNS[lang][template]
    width, height = 1460, 990
    masks = [Image.new("L",(width,height)) for _ in range(5)]
    font = ImageFont.truetype(("arial.ttf","calibri.ttf","times.ttf")[template], (33,37,36)[template])
    body = ImageDraw.Draw(masks[4])
    offset = 62+sample*14
    body.text((offset,46), titles[0]+"  /  2026", font=font, fill=255)
    for i,label in enumerate(titles[1:]):
        y = 174+i*142 + (78 if continuation is not None and i>=2 else 0)
        body.text((offset,y),label+":",font=font,fill=255)
        if template != 2 and not (continuation is not None and i==1):
            body.line((431,y+65,1350,y+65),fill=78,width=2)
        if i<4:
            value = crops[sample*4+i]
            yy,xx=np.where(value>30)
            value=value[yy.min():yy.max()+1,xx.min():xx.max()+1]
            size = (min(823,max(40,round(value.shape[1]*54/value.shape[0]))),54)
            masks[i].paste(Image.fromarray(value).resize(size),(459+sample*6,y-10))
            if i==1 and continuation is not None:
                masks[i].paste(Image.fromarray(continuation),(459+sample*6,y+66))
        else:
            body.text((464,y),"OK  2026 / 12",font=font,fill=255)
    body.text((offset,914 if continuation is not None else 885),"Email:" if lang=="RU" else "Telefon:",font=font,fill=255)
    body.line((431,943,1350,943),fill=78,width=2)
    source = np.float32([[0,0],[1459,0],[1459,989],[0,989]])
    if style=="tilt":
        dst=cv2.transform(source[None],cv2.getRotationMatrix2D((730,495), -8 if lang=="RU" else 9,1))[0]+[120,150]
    elif style=="perspective":
        dst=np.float32([[143,87],[1523,174],[1609,1111],[61,1188]])
    else:
        dst=source+[120,150]
    matrix=cv2.getPerspectiveTransform(source,dst.astype(np.float32))
    size=(1700,1290)
    layers=[cv2.warpPerspective(np.asarray(layer),matrix,size) for layer in masks]
    paper=cv2.warpPerspective(np.full((height,width),242,np.uint8),matrix,size,borderValue=72 if style=="perspective" else 242)
    gray=paper - np.maximum.reduce(layers)*(.46 if style=="perspective" else .79)
    gray+=np.random.default_rng(sample).normal(0,1.7,gray.shape)
    return cv2.imencode(".jpg",np.uint8(np.clip(gray,0,255)),[cv2.IMWRITE_JPEG_QUALITY,81])[1].tobytes(),layers


def check(payload,layers,kind,template,references=None):
    if kind=="pdf":
        with pymupdf.open() as pdf:
            page=pdf.new_page(width=680,height=516)
            page.insert_image(page.rect,stream=payload)
            original=pdf.tobytes()
            image=server.page_image(page,2600)
    else:
        image=media.picture(payload)
    result=form_fields.read(image,server.form_ocr,server.TEXT_CATEGORIES)
    items=json.loads(json.dumps([dict(item,page=0,effect="solid") for item in result["words"]]))
    if kind=="pdf":
        with pymupdf.open(stream=server.export_pdf(original,items),filetype="pdf") as pdf:
            after=server.page_image(pdf[0],2600)
    else:
        after=media.picture(media.export_photo(payload,items))
    a,b=np.array(image.convert("L")),np.array(after.convert("L"))
    hidden=[float((b[layer>=96]<48).mean()) for layer in layers[:4]]
    unchanged=float((np.abs(a.astype(int)-b)[layers[-1]>=120]<=15).mean())
    kinds=["name","address","contact","financial" if template==1 else "identifier"]
    correct=0
    errors=chars=exact=0
    for label,layer in zip(kinds,layers):
        y,x=np.where(layer>=96)
        cx,cy=x.mean()/a.shape[1],y.mean()/a.shape[0]
        match=next((m for m in items if m["kind"]==label and m["box"][0]<=cx<=m["box"][2]
                    and m["box"][1]<=cy<=m["box"][3]),None)
        correct+=int(match is not None)
        if references is not None:
            from rapidfuzz.distance import Levenshtein
            target=references[kinds.index(label)]
            reading=match["text"] if match else ""
            errors+=Levenshtein.distance(target,reading)
            chars+=len(target)
            exact+=int(target==reading)
    passed=correct==len(items)==4 and min(hidden)==1 and unchanged==1 and not result["ocrFailed"]
    return dict(fields=len(items),correct=correct,hidden=hidden,control=unchanged,passed=passed,
                errors=errors,chars=chars,exact=exact,addressLines=sum(m["lineCount"] for m in items if m["kind"]=="address"))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("--split",choices=["validation","test"],default="test")
    p.add_argument("--geometry-only",action="store_true")
    p.add_argument("--offset",type=int,default=0,help="Use the next block of 36 crops per language")
    args=p.parse_args()
    if args.geometry_only:
        import handwriting
        handwriting.read_lines=lambda crops, **kwargs:[("",0)]*len(crops)
    results=[]
    for lang in DESIGNS:
        with np.load(args.root/f"{lang}-{args.split}.npz") as ds:
            crops=ds["x"][args.offset:]
            labels=ds["y"][args.offset:].tolist()
            if args.offset<0 or len(labels)<36:
                p.error("Need 36 distinct samples per language")
        for template in range(3):
            for j,style in enumerate(["plain","tilt","perspective"]):
                data,layers=render(lang,template,style,template*3+j,crops)
                for kind in (["photo"] if args.geometry_only else ["photo","pdf"]):
                    start=(template*3+j)*4
                    row=check(data,layers,kind,template,None if args.geometry_only else labels[start:start+4])
                    results.append(dict(lang=lang,template=template,style=style,kind=kind,**row))
                    print(lang,template,style,kind,row,flush=True)
    suffix="-geometry" if args.geometry_only else ""
    if args.offset:
        suffix+=f"-{args.offset}"
    (args.root/f"forms-{args.split}{suffix}.json").write_text(json.dumps(results,indent=2))
