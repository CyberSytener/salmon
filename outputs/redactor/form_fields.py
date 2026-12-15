"""Find handwritten value regions by their printed field labels. Never use a guessed name as a mask boundary."""
import re

import cv2
import numpy as np

import media
import handwriting


LABELS = {
    "name": ("фио", "ф и о", "фамилия", "имя", "полное имя", "заявитель", "получатель",
             "подпись", "navn", "fullt navn", "søker", "soker", "signatur", "underskrift", "name", "full name", "signature"),
    "address": ("адрес", "место жительства", "адрес проживания", "adresse", "postadresse",
                "bostedsadresse", "gateadresse", "address", "home address"),
    "contact": ("телефон", "тел", "мобильный", "эл почта", "почта", "telefon", "mobil", "tlf", "e post",
                "epost", "email", "phone", "mobile"),
    "identifier": ("паспорт", "номер паспорта", "номер клиента", "инн", "снилс", "идентификатор",
                   "fødselsnummer", "fodselsnummer", "personnummer", "kundenummer", "passnummer", "passport", "client id"),
    "financial": ("номер счета", "номер счёта", "счёт", "kontonummer", "kontonr", "bankkonto", "iban", "account number"),
}
LABEL_MAP = {key:kind for kind,names in LABELS.items() for key in names}


NORWEGIAN = {"navn","fullt navn","søker","soker","signatur","underskrift","adresse",
             "postadresse","bostedsadresse","gateadresse","telefon","mobil","tlf","e post","epost",
             "fødselsnummer","fodselsnummer","personnummer","kundenummer","passnummer",
             "kontonummer","kontonr","bankkonto"}


def label_key(text):
    return " ".join(re.findall(r"[^\W\d_]+", text.casefold()))


def labels(lines, categories):
    for text, spans in lines.values():
        if not spans or spans[0][2][0] > .58:
            continue
        for i in range(min(len(spans), 4), 0, -1):
            title = text[:spans[i-1][1]].strip()
            if any(c in title[:-1] for c in ":=") or any(c.isdigit() for c in title):
                continue
            kind = LABEL_MAP.get(label_key(title))
            if kind and kind in categories:
                boxes = [s[2] for s in spans[:i]]
                yield kind, label_key(title) in NORWEGIAN, (min(b[0] for b in boxes), min(b[1] for b in boxes),
                             max(b[2] for b in boxes), max(b[3] for b in boxes))
                break


def value_region(gray, label):
    """Locate ink on the same row, ignoring ruling lines and blank fields."""
    h, w = gray.shape
    x0, y0, x1, y1 = label
    # Tesseract can stretch a small label to the height of the adjacent handwriting.
    top, bottom = int(y0*h), int(y1*h)
    title = gray[top:bottom, int(x0*w):int(x1*w)]
    if min(title.shape) >= 6:
        dark = title < float(np.percentile(title, 80))-35
        rows = np.flatnonzero(dark.sum(axis=1) >= max(2, .025*title.shape[1]))
        if len(rows) >= 6:
            y0, y1 = (top+rows[0])/h, (top+rows[-1]+1)/h
    unit = max(9, (y1-y0)*h)
    left = int(x1*w+.42*unit)
    top = max(0, round(y0*h-1.15*unit))
    bottom = min(h, round(y1*h+1.15*unit))
    right = int(w*.985)
    crop = gray[top:bottom, left:right]
    if min(crop.shape) < 10:
        return None
    ink = cv2.adaptiveThreshold(crop, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 37, 15)
    rule = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1,max(40,int(unit*3))),np.uint8))
    ink = cv2.subtract(ink, rule)
    _,_,stats,_ = cv2.connectedComponentsWithStats(ink)
    accepted = []
    center = (y0+y1)*h/2 - top
    for x,y,dx,dy,area in stats[1:].tolist():
        if area < max(6, unit**2*.006) or dy >= .96*len(crop) or dx < 2:
            continue
        if abs(y+dy/2-center) <= 1.22*unit and dy < 2.8*unit:
            accepted.append((x,y,x+dx,y+dy))
    if not any(r[3]-r[1]>.30*unit and r[2]-r[0]>.10*unit for r in accepted):
        return None
    x,y = np.min(accepted, axis=0)[:2]
    u,v = np.max(accepted, axis=0)[2:]
    margin = max(3,round(unit*.24))
    # Tiny detached dots and final strokes can lie beyond the main components.
    side = max(6, round(unit*.85))
    bounds = (max(left,left+x-side), max(0,top+y-margin), min(w,left+u+side), min(h,top+v+margin))
    # Leave safety padding on the mask only. It dilutes thin handwriting at 32 px.
    return bounds, crop[y:v,x:u]


def address_lines(gray, label, bounds, first):
    """Extend a left-aligned address by up to two unlabelled lines."""
    x,y,u,v = bounds
    rows = [first]
    h,w = gray.shape
    size = len(first)
    start = max(0,int(label[0]*w)-4)
    if size < 10 or x-start < size:
        return bounds,rows
    bottom = min(h, v+round(size*4.6))
    page = gray[v:bottom, start:int(w*.985)]
    if min(page.shape)<12:
        return bounds,rows
    ink = cv2.adaptiveThreshold(page,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,37,15)
    ink = cv2.subtract(ink,cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,max(50,3*size)),np.uint8)))
    split = x-start
    active = np.flatnonzero(np.count_nonzero(ink[:,split:],axis=1)>=max(3,size*.08))
    if not len(active):
        return bounds,rows
    bands = np.split(active,np.flatnonzero(np.diff(active)>max(3,size*.16))+1)
    last = 0
    for band in bands:
        a,b = int(band[0]),int(band[-1])+1
        if b-a < .32*size:
            continue
        if a-last > .95*size or b-a > 1.55*size:
            break
        # Stop on any printed label, even when its category is disabled.
        if np.count_nonzero(ink[last:b,:split]) > size*size*.08:
            break
        cols = np.flatnonzero(np.count_nonzero(ink[a:b,split:],axis=0)>=2)
        if len(cols)<size*.5 or cols[0]>size*1.35:
            break
        left,right=x+int(cols[0]),x+int(cols[-1])+1
        rows.append(gray[v+a:v+b,left:right])
        u=max(u,min(w,right+size//2))
        last=b
        if len(rows)==3:
            break
    return (x,y,u,min(h,v+last+size//6) if last else v),rows


def field_labels(sheet, ocr, categories):
    lines, failed = ocr(sheet)
    found = list(labels(lines, categories))
    # A handwritten value may make the OCR engine drop a short printed label.
    # Retry the left column alone, keeping its original pixel scale.
    edge = round(sheet.width*.38)
    column = sheet.crop((0, 0, edge, sheet.height))
    extra, error = ocr(column)
    for kind,no,(x,y,u,v) in labels(extra, categories):
        same_row = any(abs(y+v-b[1]-b[3]) < max(v-y,b[3]-b[1]) for _, _, b in found)
        if u < .96 and not same_row:
            found.append((kind,no,(x*edge/sheet.width,y,u*edge/sheet.width,v)))
    return found, failed or error


def read(image, ocr, categories):
    aligned = media.flatten_sheet(image) or media.deskew_text(image)
    sheet, transform = aligned if aligned else (image,None)
    gray = np.asarray(sheet.convert("L"))
    w,h = sheet.size
    found, failed = field_labels(sheet, ocr, categories)
    regions = []
    for kind, no, label in found:
        region = value_region(gray, label)
        if region is None:
            continue
        bounds,crop = region
        crops = [crop]
        if kind=="address":
            bounds,crops = address_lines(gray,label,bounds,crop)
        x,y,u,v = bounds
        rect = [x/w,y/h,u/w,v/h]
        if any(media.overlap(rect, old[1]) > .5 for old in regions):
            continue
        regions.append((kind,rect,crops,no))
    candidates = regions[:100]
    readings = [None]*len(candidates)
    for use_no in (False,True):
        indices = [i for i,row in enumerate(candidates) if row[3]==use_no]
        crops = [crop for i in indices for crop in candidates[i][2]]
        values = iter(handwriting.read_lines(crops, norwegian=use_no))
        for i in indices:
            lines = [next(values) for _ in candidates[i][2]]
            readings[i] = (" ".join(t for t,_ in lines).strip(), min(s for _,s in lines))
    result = []
    for (kind, rect, crops, no), (text, score) in zip(candidates,readings):
        item = dict(kind=kind, lineCount=len(crops), reader="no" if no else "general", box=rect, text=text, uncertain=score<.90)
        if transform is not None:
            item["box"],item["polygon"] = media.project_box(rect, sheet.size, image.size, transform)
        box = item["box"]
        if box[0] < box[2] and box[1] < box[3]:
            result.append(item)
    return dict(words=result, truncated=len(regions)>100, ocrFailed=failed)
