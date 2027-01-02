"""Bounded native table assignment from printed rules. No OCR or model calls."""
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
ELEVEN=ROOT.parent/"cycle11"
sys.path.insert(0,str(ELEVEN))
import research as prior

old,pdf,need=prior.old,prior.pdf,prior.need
ROOTS=prior.ROOTS | {ROOT/"panel/packs",ROOT/"dev/packs"}
COLUMNS={"bank":set("Konto Referanse Valuta Saldo Gebyr".split()),
         "loan":set("Konto Referanse Valuta Forfall Avdrag Rente".split())}


def rules(page):
    vertical={}
    horizontal=[]
    for path in page.get_drawings():
        for item in path["items"]:
            if item[0]!="l":
                continue
            a,b=item[1:3]
            if abs(a.x-b.x)<.25 and abs(a.y-b.y)>28:
                bounds=tuple(round(v,1) for v in sorted((a.y,b.y)))
                vertical.setdefault(bounds,set()).add(round(a.x,1))
            if abs(a.y-b.y)<.25 and abs(a.x-b.x)>8:
                horizontal.append((min(a.x,b.x),max(a.x,b.x),round(a.y,1)))
    blocks=[(top,bottom,sorted(xs)) for (top,bottom),xs in sorted(vertical.items()) if len(xs)>=4]
    return blocks,horizontal


def assignments(edges,n):
    """Enumerate at most two complete assignments, retaining competing row choices."""
    opts=[]
    steps=0
    def walk(mapping,used):
        nonlocal steps
        steps+=1
        need(steps<=4096,"assignment search budget")
        if len(mapping)==n:
            opts.append(dict(mapping))
            return
        remain=[i for i in range(n) if i not in mapping]
        i=min(remain,key=lambda j:len(set(edges[j])-used))
        for row in sorted(set(edges[i])-used):
            walk({**mapping,i:row},used|{row})
            if len(opts)>=2:
                break
    if len(edges)==n:
        walk({},set())
    return opts


def items(path,page,words,key):
    if not words:
        return []
    rows=old.lines(words)
    if key=="Referanse" and len(rows)==2 and rows[0][-1][4].endswith("-"):
        ev=old.evidence(path,page,rows[0]+rows[1],key)
        ev["joined"]="".join(w[4] for r in rows for w in r)
        return [ev]
    result=[]
    for line in rows:
        # A decimal may contain grouping spaces. Overlapping text runs cannot
        # form a single numeric string or a single identifier.
        if any(b[0]<a[2]-1 for a,b in zip(line,line[1:])):
            for word in line:
                result.append(old.evidence(path,page,[word],key))
        else:
            result.append(old.evidence(path,page,line,key))
    return result


def block_records(path,page,words,block,hr,scope,details):
    top,bottom,xs=block
    need(len(xs)<=16,"column limit")
    def edges(left,right):
        x=(left+right)/2
        return sorted({y for a,b,y in hr if a-.25<=x<=b+.25 and top<=y<=bottom+.25})
    columns={}
    for left,right in zip(xs,xs[1:]):
        ys=edges(left,right)
        need(len(ys)>=2 and abs(ys[-1]-bottom)<.5,"incomplete column boundary")
        contained=[w for w in words if left<=w[0] and w[2]<=right and top<prior.midpoint(w)<bottom]
        head=[w[4] for w in contained if prior.midpoint(w)<ys[0]]
        need(len(head)==1 and head[0] not in columns,"nonunique column heading")
        columns[head[0]]=(ys,contained)
    need(set(columns)==COLUMNS[scope["workflow"]],"unrecognized semantic header")
    anchors=columns["Konto"][0]
    bands=list(zip(anchors,anchors[1:]))
    need(0<len(bands)<=48,"row count outside profile")
    records=[{} for _ in bands]
    for key,(ys,words_in_column) in columns.items():
        occurrences=[]
        compat=[]
        for a,b in zip(ys,ys[1:]):
            slots=[i for i,(lo,hi) in enumerate(bands) if a<=lo+.25 and hi<=b+.25]
            need(slots,"incompatible account and field boundaries")
            cell=[w for w in words_in_column if a<prior.midpoint(w)<b]
            tokens=items(path,page,cell,key)
            if key=="Valuta" and len(slots)>1:
                need(len(tokens)==1,"unresolved shared currency")
                for row in slots:
                    records[row][key]=dict(tokens[0],shared_rows=slots)
                continue
            occurrences.extend(tokens)
            compat.extend([slots]*len(tokens))
        active=[i for i,r in enumerate(records) if key not in r]
        edges=[[active.index(i) for i in choices if i in active] for choices in compat]
        solutions=assignments(edges,len(active))
        details.append(dict(file=path.name,page=page.number+1,header=key,top=top,edges=compat,
                            feasible=min(2,len(solutions)),alternatives=[{i:active[j] for i,j in sol.items()} for sol in solutions]))
        need(len(solutions)==1,"competing assignments" if solutions else "incomplete occurrence cover")
        for i,j in solutions[0].items():
            records[active[j]][key]=occurrences[i]
    return records


def baseline(folder):
    return prior.predict(folder,"G")


def process(folder,method):
    need(folder.resolve()==folder and folder.parent in ROOTS,"workspace")
    with patch.object(prior,"ROOTS",ROOTS),patch.object(old,"ALLOWED",ROOTS):
        scope=old.validate(folder)
        if method=="G":
            return baseline(folder)
        ruled=False
        if scope["workflow"] in COLUMNS:
            for path in sorted(folder.glob("*.pdf")):
                with pdf.open(path) as doc:
                    ruled |= any(bool(rules(pg)[0]) for pg in doc)
        if not ruled:
            return baseline(folder)
        refs=[]
        detail=[]
        out=dict(scope=scope,regions=refs,graphs=detail,delta=None,expected=None,recorded=None,currency=None,
                 candidate=None,status="REVIEW_REQUIRED",reviewer_confirmation=None,queue=True)
        try:
            recorded,posted=old.ledger(folder,scope,refs)
            close=date.fromisoformat(scope["close"])
            need(posted==close,"ledger period")
            agreements=[]
            sources=[]
            amounts=[]
            due_dates=set()
            schedules=set()
            for path in sorted(folder.glob("*.pdf")):
                with pdf.open(path) as doc:
                    need(1<=len(doc)<=12,"page limit")
                    for pg in doc:
                        words=prior.visible_text(pg)
                        blocks,hr=rules(pg)
                        metadata=[w for w in words if not blocks or prior.midpoint(w)<blocks[0][0]]
                        if blocks:
                            need(all(w in metadata or any(t<prior.midpoint(w)<b and
                                     xs[0]<=w[0] and w[2]<=xs[-1] for t,b,xs in blocks)
                                     for w in words),"unmapped text outside table")
                        fields=old.labeled(path,pg,old.lines(metadata))
                        old.agrees(fields,{"føretak" if "føretak" in fields else "foretak":scope["entity"],
                                           "periode":scope["close"]},refs)
                        if not blocks:
                            need(scope["workflow"]=="loan" and len(doc)==1,"unbound continuation page")
                            old.agrees(fields,{"instrument":scope["ref"],"konto":scope["account"],"valuta":scope["currency"]},refs)
                            refs.append(fields["plan"])
                            agreements.append(fields["plan"]["raw"])
                            continue
                        if path.name not in sources:
                            sources.append(path.name)
                        need(len(sources)==1,"competing table revisions")
                        if scope["workflow"]=="loan":
                            refs.append(fields["plan"])
                            schedules.add(fields["plan"]["raw"])
                        for block in blocks:
                            for row in block_records(path,pg,words,block,hr,scope,detail):
                                ref=row["Referanse"].get("joined",row["Referanse"]["raw"])
                                if row["Konto"]["raw"]!=scope["account"] or ref!=scope["ref"]:
                                    continue
                                need(row["Valuta"]["raw"]==scope["currency"],"document currency mismatch")
                                refs.extend(row.values())
                                key="Saldo"
                                if scope["workflow"]=="loan":
                                    due=date.fromisoformat(row["Forfall"]["raw"])
                                    need(due not in due_dates,"duplicate installment date")
                                    due_dates.add(due)
                                    if not close<due<=date.fromisoformat(scope["next_end"]):
                                        continue
                                    key="Avdrag"
                                value=old.strict(row[key]["raw"])
                                row[key]["normalized"]=str(value)
                                amounts.append(value)
            need(len(sources)==1 and amounts,"no scoped operands")
            if scope["workflow"]=="loan":
                need(len(agreements)==1 and schedules==set(agreements),"agreement and schedule mismatch")
            else:
                need(len(amounts)==1,"competing bank balances")
            expected=sum(amounts,Decimal(0))
            delta=expected-recorded
            status="DISCREPANCY" if delta else "MATCH"
            out.update(candidate=status,status=status,reason="unique structural cover",queue=bool(delta),
                       expected=f"{expected:.2f}",recorded=f"{recorded:.2f}",delta=f"{delta:.2f}",currency=scope["currency"])
        except (ValueError,KeyError,RuntimeError) as exc:
            out["reason"]=str(exc)
        return out
