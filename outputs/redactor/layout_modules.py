"""Learn reviewed PDF fields from word spans. Templates store no literal field values."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from itertools import groupby
from functools import lru_cache
import math
import re


@dataclass(frozen=True)
class Word:
    text: str
    box: tuple
    line: int

    @property
    def x(self):
        return (self.box[0]+self.box[2])/2

    @property
    def y(self):
        return (self.box[1]+self.box[3])/2


def words(lines):
    result = []
    for line,(text,spans) in lines.items():
        for a,b,box in spans:
            value = text[a:b]
            if (len(result)>=2 and result[-2].line==line and result[-1].text=="/"
                    and re.fullmatch(r"\d{7}",result[-2].text) and re.fullmatch(r"\d{4}",value)
                    and 0<=box[0]-result[-2].box[2]<.05):
                result.pop()
                left = result.pop()
                value = left.text+"/"+value
                box = (left.box[0],min(left.box[1],box[1]),box[2],max(left.box[3],box[3]))
            result.append(Word(value,box,line))
    return result


def token(text):
    normalized = re.sub(r"[^\w]", "", text.casefold()) or text
    return sha256(normalized.encode()).hexdigest()[:24]


def shape(text):
    return "".join("A" if c.isalpha() else "9" if c.isdecimal() else c for c in text)


FIELD_TYPES = {"name":"name", "address":"address", "date":"other",
               "amount":"financial", "iban":"financial", "client":"identifier"}


def valid_value(field,value):
    if field=="iban":
        compact = re.sub(r"[\s-]+","",value).upper()
        if not re.fullmatch("[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}",compact):
            return False
        digits = "".join(str(int(c,36)) for c in compact[4:]+compact[:4])
        return int(digits)%97==1
    if field=="date":
        from datetime import datetime
        for fmt in ("%m/%d/%Y","%d/%m/%Y","%d.%m.%Y","%Y-%m-%d"):
            try:
                datetime.strptime(value,fmt)
                return True
            except ValueError:
                continue
        return False
    if field=="amount":
        return bool(re.fullmatch(r"(?:[A-Z]{3}|[$€£])?\s*-?\d[\d ,.'\u00a0]*[.,]\d{2}(?:\s*(?:[A-Z]{3}|[$€£]))?",value))
    if field=="client":
        return bool(re.fullmatch(r"[A-Za-z0-9.-]{3,32}",value) and any(c.isdigit() for c in value))
    return len(value)<=240 and any(c.isalpha() for c in value)


def field_indices(rule,page):
    x,y,end = rule["region"]
    rows = []
    for _,group in groupby(range(len(page)),key=lambda i:page[i].line):
        ids = list(group)
        start = page[ids[0]]
        if not any(any(c.isalnum() for c in page[i].text) for i in ids):
            continue
        if abs(start.box[0]-x)<=.023 and y-.007<=start.y<=end+.007:
            rows.append((start.y,ids))
    rows.sort()
    if not rows or abs(rows[0][0]-y)>.007 or len(rows)>6:
        return []
    if rule["field"]!="address" and len(rows)>1:
        return []
    ids = [i for _,row in rows for i in row]
    value = " ".join(page[i].text for i in ids)
    return ids if valid_value(rule["field"],value) else []


def validate(layouts, allowed):
    if not isinstance(layouts,list) or len(layouts)>24:
        raise ValueError("Допускается до 24 шаблонов страниц.")
    for layout in layouts:
        if not isinstance(layout,dict) or set(layout)!={"id","anchors","rules","enabled"}:
            raise ValueError("Неверный шаблон страницы.")
        rules,anchors = layout["rules"],layout["anchors"]
        if (not isinstance(layout["id"],str) or not re.fullmatch("[a-f0-9]{12}",layout["id"])
                or type(layout["enabled"]) is not bool or not isinstance(rules,list) or not 1<=len(rules)<=24
                or not isinstance(anchors,list) or not 5<=len(anchors)<=24):
            raise ValueError("Проверьте размер и формат шаблона.")
        fingerprints = anchors.copy()
        for rule in rules:
            if not isinstance(rule,dict) or not isinstance(rule.get("kind"),str) or rule["kind"] not in allowed:
                raise ValueError("Неверная категория поля.")
            if set(rule)=={"kind","field","region"}:
                zone = rule["region"]
                if (len(rules)!=1 or not isinstance(rule["field"],str)
                        or FIELD_TYPES.get(rule["field"])!=rule["kind"]
                        or not isinstance(zone,list) or len(zone)!=3
                        or not all(type(v) in (float,int) and 0<=v<=1 for v in zone)
                        or not 0<=zone[2]-zone[1]<=.15):
                    raise ValueError("Некорректная область поля.")
            elif set(rule)=={"kind","prefixes","format"}:
                prefixes = rule["prefixes"]
                if (rule["kind"]!="identifier" or not isinstance(prefixes,list) or not 1<=len(prefixes)<=8
                        or not isinstance(rule["format"],str) or not re.fullmatch(r"9{1,12}[-/]9{1,12}",rule["format"])):
                    raise ValueError("Проверьте формат идентификатора.")
                fingerprints.extend(prefixes)
            elif set(rule)=={"kind","left","right"}:
                for side in ("left","right"):
                    if not isinstance(rule[side],list) or len(rule[side])!=2:
                        raise ValueError("Нужны границы поля.")
                    fingerprints.extend(rule[side])
            elif set(rule)-{"heading"}=={"kind","shape","x","y","column"}:
                if "heading" in rule:
                    fingerprints.append(rule["heading"])
                    if not rule["column"]:
                        raise ValueError("Заголовок применим только к столбцу.")
                if (not isinstance(rule["shape"],str) or not re.fullmatch(r"[A9./-]{1,64}",rule["shape"])
                        or type(rule["column"]) is not bool
                        or any(type(rule[k]) not in (int,float) or not 0<=rule[k]<=1 for k in ("x","y"))):
                    raise ValueError("Неверное положение поля.")
            else:
                raise ValueError("Неизвестный тип поля.")
        if not all(isinstance(x,str) and re.fullmatch("[a-f0-9]{24}",x) for x in fingerprints):
            raise ValueError("Неверные признаки страницы.")
        if len(set(anchors))!=len(anchors):
            raise ValueError("Повтор признаков страницы.")
    if len({layout["id"] for layout in layouts}) != len(layouts):
        raise ValueError("Идентификаторы шаблонов должны быть уникальными.")
    return layouts


def code(text):
    value = text.strip("().,;:").replace(".", "/")
    if re.fullmatch(r"\d{7}/\d{2}",value):
        return value[:-2]+"20"+value[-2:]
    return value


def select(rule, page, hashes):
    if "field" in rule:
        return field_indices(rule,page)
    if "prefixes" in rule:
        values = set()
        for i in range(1,min(len(page),90)):
            prefix = page[i-1].text.rstrip(".:").casefold()
            if not (hashes[i-1] in rule["prefixes"]
                    or (prefix=="numbers" and token("number") in rule["prefixes"])
                    or (i>=2 and prefix in {"no","nr","number"} and hashes[i-2] in rule["prefixes"])):
                continue
            if shape(code(page[i].text))!=rule["format"]:
                continue
            values.add(code(page[i].text))
            # Lists of case IDs may span lines. Stop at the first unrelated word.
            if prefix in {"number","numbers","no","nr"}:
                for following in page[i+1:i+17]:
                    if following.text.casefold() in {"&","and",",","(formerly"}:
                        continue
                    number = code(following.text)
                    if shape(number)!=rule["format"]:
                        break
                    values.add(number)
        return [i for i,w in enumerate(page) if code(w.text) in values]
    if "left" in rule:
        spans = []
        for i in range(2,len(page)-1):
            if hashes[i-2:i]!=rule["left"]:
                continue
            for j in range(i+1,min(i+33,len(page)-1)):
                if hashes[j:j+2]==rule["right"]:
                    spans.append(list(range(i,j)))
                    break
        if not spans:
            return []
        # A PDF can carry a searchable layer and a second OCR transcription.
        first = page[spans[0][0]]
        if any(abs(page[span[0]].x-first.x)>.025 or abs(page[span[0]].y-first.y)>.015 for span in spans[1:]):
            return []
        return spans[0]
    if "heading" in rule:
        headers = [w for w,h in zip(page,hashes) if h==rule["heading"]
                   and abs(w.x-rule["x"])<.09 and rule["y"]-.23<w.y<rule["y"]+.03]
        if len(headers)!=1:
            return []
        head = headers[0]
        return [i for i,w in enumerate(page) if w.y>head.y+.008
                and abs(w.x-head.x)<.019 and shape(w.text)==rule["shape"]]
    indices = [i for i,w in enumerate(page)
               if abs(w.x-rule["x"])<=.018 and shape(w.text)==rule["shape"]
               and (w.y>=rule["y"]-.035 if rule["column"] else abs(w.y-rule["y"])<=.024)]
    return indices if rule["column"] or len(indices)==1 else []


def run(layout, page, hashes=None, *, matched=False, selections=None):
    if hashes is None:
        hashes = [token(w.text) for w in page]
    if not matched and len(set(layout["anchors"]).intersection(hashes))<math.ceil(.75*len(layout["anchors"])):
        return []
    groups = []
    used = set()
    for rule in layout["rules"]:
        if selections is None:
            indices = select(rule,page,hashes)
        else:
            key = tuple((k,tuple(v) if isinstance(v,list) else v) for k,v in sorted(rule.items()))
            if key not in selections:
                selections[key] = select(rule,page,hashes)
            indices = selections[key]
        if not indices or used.intersection(indices):
            return []
        used.update(indices)
        if "prefixes" in rule:
            groups.extend((rule["kind"],[i]) for i in indices)
            continue
        groups.append((rule["kind"],indices))
        if "left" in rule and len(indices)>=2:
            # A name defined in the preamble can recur in the signature block.
            phrase = [hashes[i] for i in indices]
            seen = [page[indices[0]]]
            for start in range(len(page)-len(phrase)+1):
                if hashes[start:start+len(phrase)]!=phrase:
                    continue
                word = page[start]
                if any(abs(word.x-w.x)<.025 and abs(word.y-w.y)<.015 for w in seen):
                    continue
                seen.append(word)
                groups.append((rule["kind"],list(range(start,start+len(phrase)))))
    return groups


def learn(lines, masks, allowed):
    page = words(lines)
    selected = {}
    for box,kind in masks:
        if kind not in allowed:
            raise ValueError("Неверная категория.")
        indices = [i for i,w in enumerate(page) if box[0]<=w.x<=box[2] and box[1]<=w.y<=box[3]]
        if not indices or len(indices)>32:
            raise ValueError("Обведите только значение поля, без подписи.")
        for i in indices:
            selected[i]=kind
    hashes = [token(w.text) for w in page]
    anchors = list(dict.fromkeys(hashes[i] for i,w in enumerate(page)
                                if i not in selected and w.text.isalpha() and len(w.text)>2))[:24]
    header = list(dict.fromkeys(hashes[i] for i in range(min(selected,default=0))
                               if page[i].text.isalpha() and len(page[i].text)>2))
    if len(header)>=8:
        anchors = header[:24]
    rules = []
    codes = defaultdict(list)
    other = []
    for i,kind in sorted(selected.items()):
        w = page[i]
        if any(c.isdecimal() for c in w.text) and re.fullmatch(r"[A9./-]{1,64}",shape(w.text)):
            codes[kind,shape(w.text),round(w.x,2)].append(i)
        else:
            other.append(i)
    for (kind,fmt,x),ids in codes.items():
        column = len(ids)>1 and max(page[i].y for i in ids)-min(page[i].y for i in ids)>.012
        if not column and any((i-1 in selected or i+1 in selected) and
                              any(j in other for j in (i-1,i+1)) for i in ids):
            other.extend(ids)
            continue
        rule = dict(kind=kind,shape=fmt,x=x,y=min(page[i].y for i in ids),column=column)
        if column:
            headers = [w for w in page if w.text.isalpha() and len(w.text)>2
                       and abs(w.x-x)<.018 and .008<rule["y"]-w.y<.16]
            if headers:
                head = max(headers,key=lambda w:w.y)
                trial = dict(rule,heading=token(head.text))
                if set(ids).issubset(select(trial,page,hashes)):
                    rule = trial
        rules.append(rule)
    for _,group in groupby(enumerate(sorted(other)),lambda pair:(pair[1]-pair[0],selected[pair[1]])):
        span = [i for _,i in group]
        first,last = span[0],span[-1]
        if first<2 or last+2>=len(page):
            raise ValueError("Для текста нужны два слова до поля и после него.")
        rules.append(dict(kind=selected[first],left=hashes[first-2:first],right=hashes[last+1:last+3]))
    layout = dict(id=token(str((anchors,rules)))[:12],enabled=True,anchors=anchors,rules=rules)
    validate([layout],allowed)
    hits = run(layout,page)
    matched = {i:kind for kind,ids in hits for i in ids}
    if any(matched.get(i)!=kind for i,kind in selected.items()) or not matched:
        raise ValueError("Шаблон не воспроизвёл все маски. Проверьте границы полей.")
    if run(layout,[]) or run(layout,[page[i] for i in selected]):
        raise ValueError("Шаблон срабатывает без структуры документа.")
    return layout,len(matched)


def priority(layout, stats):
    """A smoothed share of accepted masks, with a small runtime penalty."""
    history = stats.get(layout["id"], {})
    if not isinstance(history,dict):
        raise ValueError("Некорректная статистика шаблона.")
    good, bad, ms = (history.get(k,0) for k in ("good","bad","ms"))
    if any(type(v) not in (int,float) or not 0<=v<=1e9 for v in (good,bad,ms)):
        raise ValueError("Некорректная статистика шаблона.")
    return (good+2)/(good+bad+3) - .05*ms/(1+ms)


@lru_cache(maxsize=64)
def compile_groups(signatures):
    """Keep only template fingerprints across requests. Never cache PDF words."""
    clusters = []
    for index in sorted(range(len(signatures)),key=signatures.__getitem__):
        anchors = frozenset(signatures[index])
        for cluster in clusters:
            if all(5*len(anchors & other) >= 4*len(anchors | other) for _,other in cluster):
                cluster.append((index,anchors))
                break
        else:
            clusters.append([(index,anchors)])
    plan = []
    for cluster in clusters:
        shared = frozenset.intersection(*(anchors for _,anchors in cluster))
        plan.append((shared,tuple((i,anchors-shared) for i,anchors in cluster)))
    return tuple(plan)


def plan_for(layouts):
    return compile_groups(tuple(tuple(sorted(item["anchors"])) for item in layouts))


def library_groups(layouts):
    active = [item for item in layouts if item["enabled"]]
    return [[active[i]["id"] for i,_ in members] for _,members in plan_for(active)]


def route(lines, layouts, categories, number, labels, stats=None):
    """Run compatible modules once and fall back on conflicting spans."""
    from time import perf_counter_ns
    if stats is None:
        stats = {}
    if not isinstance(stats,dict):
        raise ValueError("Некорректная статистика шаблонов.")
    active = [item for item in layouts if item["enabled"]
              and all(r["kind"] in categories for r in item["rules"])]
    if not active:
        return [],{},False
    page = words(lines)
    tokens = {}
    hashes = []
    for word in page:
        if word.text not in tokens:
            tokens[word.text] = token(word.text)
        hashes.append(tokens[word.text])
    available = set(hashes)
    candidates = []
    for shared,members in plan_for(active):
        common = len(shared & available)
        for index,extra in members:
            layout = active[index]
            overlap = (common + len(extra & available))/len(layout["anchors"])
            if overlap>=.75:
                candidates.append((priority(layout,stats),overlap,layout))
    selections = {} if len(candidates)>1 else None
    candidates.sort(key=lambda row:(-row[0],-row[1],row[2]["id"]))
    occupied = {}
    chosen = []
    timings = {}
    resolved = []
    uncertain = False
    for quality, _, layout in candidates:
        key = layout["id"]
        if quality<.4:
            uncertain = True
            continue
        if all(rule in resolved for rule in layout["rules"]):
            continue
        start = perf_counter_ns()
        groups = run(layout,page,hashes,matched=True,selections=selections)
        timings[key] = round((perf_counter_ns()-start)/1e6,5)
        if not groups:
            uncertain = True
            continue
        for kind,indices in groups:
            signature = (kind,tuple(indices))
            if any(i in occupied and occupied[i]!=signature for i in indices):
                return [],timings,False
            if indices[0] in occupied:
                continue
            for i in indices:
                occupied[i] = signature
            chosen.append((kind,indices,key))
        # An identifier detector never certifies coverage of other fields.
        if any("prefixes" in rule or "field" in rule for rule in layout["rules"]):
            uncertain = True
        resolved.extend(layout["rules"])
    result = []
    for kind,indices,key in chosen:
        for _,group in groupby(indices,lambda i:page[i].line):
            tokens = [page[i] for i in group]
            boxes = [w.box for w in tokens]
            bounds = [min(b[0] for b in boxes),min(b[1] for b in boxes),
                      max(b[2] for b in boxes),max(b[3] for b in boxes)]
            result.append(dict(page=number,kind=kind,label=labels[kind],source="Шаблон документа",
                               layoutId=key,text=" ".join(w.text for w in tokens),box=bounds))
    return result,timings,bool(result and not uncertain)


def apply(lines, layouts, categories, number, labels):
    return route(lines,layouts,categories,number,labels)[0]
