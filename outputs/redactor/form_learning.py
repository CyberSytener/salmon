"""Learn typed PDF fields and propose links without retaining raw values."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
import re
import statistics
import layout_modules as lm


def locate(page,label):
    """A repeated value needs an explicit occurrence (1-based, -1 for last)."""
    rank = None
    if isinstance(label,list) and len(label)==2:
        label,rank = label
        if type(rank)!=int or rank==0:
            raise ValueError("Укажите номер вхождения поля.")
    if not isinstance(label,str) or not 0<len(label.strip())<=256:
        raise ValueError("Нужно значение поля из разметки.")
    target = label.casefold().split()
    words = [w.text.casefold() for w in page]
    matches = [i for i,w in enumerate(words) if w==target[0] and words[i:i+len(target)]==target]
    if rank is None and len(matches)!=1:
        return []
    try:
        start = matches[0 if rank is None else rank-1 if rank>0 else rank]
    except IndexError:
        return []
    return list(range(start,start+len(target)))


def train(rows,allowed):
    seen = set()
    learning,checks = [],[]
    for split,values,lines in rows:
        if not isinstance(values,dict) or set(values)-lm.FIELD_TYPES.keys():
            raise ValueError("Проверьте типы полей в индексе.")
        page = lm.words(lines)
        digest = sha256(" ".join(w.text.casefold() for w in page).encode()).digest()
        if not page or digest in seen:
            raise ValueError("Повтор или пустая страница.")
        seen.add(digest)
        if split=="train":
            expected = {k:locate(page,v) for k,v in values.items()}
            if not expected or not all(expected.values()):
                raise ValueError("Значение обучения не найдено или неоднозначно. Уточните номер вхождения.")
            learning.append((page,expected))
        elif split=="check":
            checks.append((page,values))
        else:
            raise ValueError("Неизвестная часть выборки.")
    reports,layouts = [],[]
    for field in sorted(set().union(*(set(values) for _,values in learning))):
        examples = [(p,fields) for p,fields in learning if field in fields]
        report = dict(format=field,train=len(examples),positive=0,negative=0,errors=0,passed=False)
        reports.append(report)
        counts = Counter()
        zones = []
        for page,fields in examples:
            hidden = {i for ids in fields.values() for i in ids}
            counts.update({lm.token(w.text) for i,w in enumerate(page) if i not in hidden
                           and len(w.text)>2 and w.text.isalpha()})
            ids = fields[field]
            zones.append((page[ids[0]].box[0],page[ids[0]].y,page[ids[-1]].y))
        anchors = sorted((key for key,n in counts.items() if n==len(examples)))[:12]
        if len(examples)<3 or len(anchors)<5:
            continue
        xs,ys,ends = zip(*zones)
        region = [round(n,5) for n in (statistics.median(xs),statistics.median(ys),max(ends))]
        if not 0<=region[2]-region[1]<=.15:
            continue
        rule = dict(field=field,kind=lm.FIELD_TYPES[field],region=region)
        key = sha256(json.dumps([anchors,rule],sort_keys=True).encode()).hexdigest()[:12]
        item = dict(id=key,enabled=True,anchors=anchors,rules=[rule])
        lm.validate([item],allowed)

        def predict(page):
            return [i for _,ids in lm.run(item,page) for i in ids]

        if any(predict(page)!=values[field] for page,values in examples):
            report["errors"] += 1
            continue
        for page,values in checks:
            positive = field in values
            report["positive" if positive else "negative"] += 1
            expected = locate(page,values[field]) if positive else []
            if (positive and not expected) or predict(page)!=expected:
                report["errors"] += 1
        if report["positive"]>=3 and report["negative"]>=2 and not report["errors"]:
            layouts.append(item)
            report.update(passed=True,id=key)
    return dict(layouts=layouts,reports=reports)


def relationships(pages,layouts,*,memory=None,track=False,labels=None):
    """Only return document indices and evidence types, never matching values."""
    records = []
    identities = []
    requests = []
    for lines in pages:
        page = lm.words(lines)
        values = defaultdict(set)
        original = {}
        for item in layouts:
            if not item["enabled"]:
                continue
            field = item["rules"][0].get("field")
            if field not in {"name","address","iban","client"}:
                continue
            for _,ids in lm.run(item,page):
                text = " ".join(page[i].text for i in ids).casefold()
                if field=="address":
                    text = re.sub(r"\bave\b","avenue",text)
                norm = text if field=="client" else re.sub(r"\W+", " " if field=="name" else "", text).strip()
                if norm:
                    values[field].add(norm)
                    original[field] = text
        records.append({k:next(iter(v)) for k,v in values.items() if len(v)==1})
        trusted = {k:original[k] for k in records[-1]}
        requests.append(trusted)
        identity = memory.resolve(trusted) if memory and "name" in trusted and len(trusted)>=2 else {}
        identities.append(identity.get("org") if identity.get("review") is False else None)
    links = []
    for i,j in combinations(range(len(records)),2):
        a,b = records[i],records[j]
        same = {key for key in a.keys() & b.keys() if a[key]==b[key]}
        if identities[i] and identities[j]:
            if identities[i]!=identities[j]:
                continue
            if "name" not in same or len(same)<2:
                links.append(dict(left=i,right=j,evidence=["history"],review=True))
                continue
        if "name" not in same or len(same)<2:
            continue
        keys = {"iban","client"}
        conflicts = (a.keys() & b.keys() & keys)-same
        links.append(dict(left=i,right=j,evidence=sorted(same),
                          review=bool(conflicts or not same & keys)))
    if memory and track:
        existing = {(r["left"],r["right"]) for r in links}
        pairs = []
        for i,j in combinations(range(len(records)),2):
            if (i,j) in existing or (identities[i] and identities[j]):
                continue
            if all("name" in requests[k] and len(requests[k])>=2 for k in (i,j)):
                pairs.append([dict(label=labels[k],fields=requests[k]) for k in (i,j)])
        memory.track_pairs(pairs)
    return links
