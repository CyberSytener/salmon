"""Synthetic local financial working papers. Coordinates are original PDF points."""
import csv
import hashlib
import json
import os
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pymupdf as pdf

ROOT = Path(__file__).resolve().parent
HIST = ROOT.parent / "cycle09"
sys.path.insert(0, str(HIST))
import pilot

KEYS = pilot.KEYS
ALLOWED = {HIST/"packs"} | {ROOT/"panel"/s/r/"packs" for s in ("dev","holdout") for r in ("native","raster")}


class Hold(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Hold(reason)


def revision(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(folder):
    require(folder.parent in ALLOWED and folder.resolve() == folder, "workspace boundary")
    for path in folder.iterdir():
        require(path.resolve() == path and path.is_file() and not path.is_symlink(), "foreign source")
    scope=json.loads((folder/"scope.json").read_bytes())
    require(scope["entity"] == folder.name, "entity boundary")
    return scope


def strict(raw):
    require(re.fullmatch(r"-?(?:\d+|\d{1,3}(?:[. \u00a0\u202f]\d{3})+),\d{2}",raw),"unreadable numeric occurrence")
    return pilot.amount(raw)


def read_words(page):
    words=page.get_text("words")
    scan=not words
    if scan:
        layer=page.get_textpage_ocr(language="nor",dpi=180,full=True,tessdata=os.environ["C09_TESSDATA"])
        words=page.get_text("words",textpage=layer)
    return words,scan


def lines(words):
    groups=[]
    for word in sorted(words,key=lambda w:(w[1]+w[3])/2):
        center=(word[1]+word[3])/2
        if not groups or center-groups[-1][0]>6:
            groups.append((center,[]))
        groups[-1][1].append(word)
    return [sorted(row,key=lambda w:w[0]) for _,row in groups]


def evidence(path, page, words, field):
    box=pdf.Rect(words[0][:4])
    for word in words[1:]:
        box |= pdf.Rect(word[:4])
    return dict(file=path.name,sha256=revision(path),page=page.number+1,box=list(box),
                field=field,raw=" ".join(w[4] for w in words))


def labeled(path,page,rows):
    fields={}
    for row in rows:
        end=next((i for i,w in enumerate(row) if w[4].endswith(":")),None)
        if end is not None and row[end+1:]:
            key=" ".join(w[4] for w in row[:end+1]).rstrip(":").lower().replace("_"," ")
            require(key not in fields,"repeated field label")
            fields[key]=evidence(path,page,row[end+1:],key)
    return fields


def numeric(ev,page,scan,method,retries):
    raw=ev["raw"]
    if scan and method=="C" and (not re.fullmatch(r"\d+,\d{2}",raw) or " " in raw):
        clip=(pdf.Rect(ev["box"])+(-3,-3,3,3)) & page.rect
        pix=page.get_pixmap(matrix=pdf.Matrix(3,3),clip=clip)
        with pdf.open() as temp:
            patch=temp.new_page(width=clip.width+16,height=clip.height+16)
            patch.insert_image(pdf.Rect(8,8,clip.width+8,clip.height+8),pixmap=pix)
            layer=patch.get_textpage_ocr(full=True,dpi=240,language="nor",tessdata=os.environ["C09_TESSDATA"])
            second=" ".join(patch.get_text(textpage=layer).split())
        retries.append(dict(file=ev["file"],page=ev["page"],box=list(clip),first=raw,second=second))
        require(strict(raw)==strict(second),"numeric retry disagreed")
    value=strict(raw)
    ev["normalized"]=str(value)
    return value


def ledger(folder,s,refs):
    flow=s["workflow"]
    p=folder/("ledger.csv" if flow=="cutoff" else "trial.csv")
    with p.open(encoding="utf8",newline="") as f:
        bound=[(n,r) for n,r in enumerate(csv.DictReader(f,delimiter=";"),2) if all(r[k]==s[k] for k in KEYS)]
    require(len(bound)==1,"missing or ambiguous ledger occurrence")
    n,row=bound[0]
    refs.append(dict(file=p.name,sha256=revision(p),row=n,field="amount",raw=row["amount"],
                     normalized=str(strict(row["amount"])),posted=row["posted"],binding={k:row[k] for k in KEYS}))
    return strict(row["amount"]),date.fromisoformat(row["posted"])


def grid(path,page,rows,s,refs):
    columns={"bank":["Konto","Referanse","Valuta","Saldo","Gebyr"],
             "loan":["Konto","Referanse","Valuta","Forfall","Avdrag","Rente"],
             "cutoff":["Konto","Referanse","Valuta","Fakturadato","Frå","Til","Sum"]}[s["workflow"]]
    headers=[i for i,r in enumerate(rows) if sorted(w[4] for w in r)==sorted(columns)]
    require(len(headers)==1,"unresolved table header")
    i=headers[0]
    starts=[(w[0],w[4]) for w in rows[i]]
    selected=[]
    for words in rows[i+1:]:
        cells={}
        for w in words:
            eligible=[key for x,key in starts if x<=w[0]+5]
            require(eligible,"unbound table token")
            cells.setdefault(eligible[-1],[]).append(w)
        require(all(k in cells for k in columns),"missing or misaligned table cell")
        record={k:evidence(path,page,ws,k) for k,ws in cells.items()}
        if all(record[k]["raw"]==s[v] for k,v in [("Konto","account"),("Referanse","ref"),("Valuta","currency")]):
            selected.append(record)
            refs.extend(record.values())
    require(selected,"no matching document occurrence")
    return selected


def agrees(fields,mapping,refs):
    for key,val in mapping.items():
        require(key in fields and fields[key]["raw"]==val,"unresolved identity or period: "+key)
        refs.append(fields[key])


def cutoff(s,issued,begin,end,posted,amount,recorded):
    close=date.fromisoformat(s["close"])
    first,last,issued=map(date.fromisoformat,(begin,end,issued))
    require(date.fromisoformat(s["start"])<=first<=last<=issued and posted>=date.fromisoformat(s["start"])
            and not first<=close<last,"uncertain cutoff allocation")
    return (amount if last<=close else Decimal(0)),(recorded if posted<=close else Decimal(0))


def compare(folder,s,method,out):
    refs=out["regions"]
    recorded,posted=ledger(folder,s,refs)
    close=date.fromisoformat(s["close"])
    if s["workflow"]!="cutoff":
        require(posted==close,"ledger close differs")
    amounts=[]
    agreement=[]
    plan=[]
    for path in sorted(folder.glob("*.pdf")):
        with pdf.open(path) as doc:
            require(len(doc)==1,"unmapped page layout")
            page=doc[0]
            words,scan=read_words(page)
            out["scan"] |= scan
            grouped=lines(words)
            fields=labeled(path,page,grouped)
            def value(ev):
                return numeric(ev,page,scan,method,out["retries"])
            if folder.parent==HIST/"packs":
                agrees(fields,{k:s[k] for k in KEYS},refs)
                refs.extend(e for k,e in fields.items() if k not in KEYS)
                if s["workflow"]=="bank":
                    amounts.append(value(fields["saldo"]))
                elif s["workflow"]=="cutoff":
                    exp,recorded=cutoff(s,*[fields[k]["raw"] for k in ("invoice date","service start","service end")],
                                        posted,value(fields["total"]),recorded)
                    amounts.append(exp)
                else:
                    raise Hold("unexpected historical scan profile")
                continue
            company="føretak" if "føretak" in fields else "foretak"
            agrees(fields,{company:s["entity"],"periode":s["close"]},refs)
            if "instrument" in fields:
                agrees(fields,{"instrument":s["ref"],"konto":s["account"],"valuta":s["currency"]},refs)
                refs.append(fields["plan"])
                agreement.append(fields["plan"]["raw"])
                continue
            selected=grid(path,page,grouped,s,refs)
            flow=s["workflow"]
            if flow=="loan":
                refs.append(fields["plan"])
                plan.append(fields["plan"]["raw"])
                dates=set()
                for row in selected:
                    due=date.fromisoformat(row["Forfall"]["raw"])
                    require(due not in dates,"duplicate installment")
                    dates.add(due)
                    if close<due<=date.fromisoformat(s["next_end"]):
                        amounts.append(value(row["Avdrag"]))
            else:
                require(len(selected)==1,"multiple candidate rows")
                row=selected[0]
                if flow=="bank":
                    amounts.append(value(row["Saldo"]))
                else:
                    exp,recorded=cutoff(s,*[row[k]["raw"] for k in ("Fakturadato","Frå","Til")],
                                        posted,value(row["Sum"]),recorded)
                    amounts.append(exp)
    if s["workflow"]=="loan":
        require(len(agreement)==1 and agreement==plan,"agreement/schedule binding unresolved")
    require(amounts and (s["workflow"]=="loan" or len(amounts)==1),"incomplete or conflicting operands")
    expected=sum(amounts,Decimal(0))
    delta=expected-recorded
    out.update(expected=f"{expected:.2f}",recorded=f"{recorded:.2f}",delta=f"{delta:.2f}",currency=s["currency"],
               status="REVIEW_REQUIRED" if out["scan"] else ("DISCREPANCY" if delta else "MATCH"),
               reason="scanned operands require visual review" if out["scan"] else "explicitly bound native operands")


def run_case(folder,method):
    scope=validate(folder)
    out=dict(scope=scope,status="REVIEW_REQUIRED",reason="",delta=None,expected=None,recorded=None,currency=None,
             scan=False,regions=[],retries=[])
    legacy=folder.parent==HIST/"packs"
    native=True
    if legacy and method!="A":
        for p in folder.glob("*.pdf"):
            with pdf.open(p) as d:
                native &= bool(d[0].get_text("words"))
    if method=="A" or (legacy and native):
        pilot.ROOT=folder.parent.parent
        original=pilot.inspect_pack(folder)
        out.update({k:original[k] for k in ("status","reason","currency","delta")})
        out["scan"]=bool(original["scans"])
        for loc,digest in original["citations"].items():
            name,pos=loc.split("@")
            ev=dict(file=name,sha256=digest)
            if pos.startswith("p"):
                with pdf.open(folder/name) as doc:
                    page=doc[int(pos[1:])-1]
                    ev.update(page=page.number+1,box=list(page.rect))
            elif pos.startswith("r"):
                ev["row"]=int(pos[1:])
            else:
                ev["field"]=pos
            out["regions"].append(ev)
        return out
    try:
        compare(folder,scope,method,out)
    except (Hold,KeyError,ValueError,RuntimeError) as exc:
        out["reason"]=str(exc)
    return out

