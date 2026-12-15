"""Offline discovery of header identifier families from independently indexed PDFs."""
from collections import Counter, defaultdict
from hashlib import sha256
import io
import json
import re
import zipfile

import layout_modules as lm
import form_learning


def header_codes(page):
    for i in range(1,min(90,len(page))):
        value = lm.code(page[i].text)
        if (re.fullmatch(r"\d{1,12}[-/]\d{1,12}",value) and len(value)>=6
                and page[i-1].text.rstrip(":.").isalpha()):
            yield i,value


def unfamiliar(lines,layouts):
    page = lm.words(lines)
    # A date plus a row suffix is common in statement tables.
    if not any(not re.fullmatch(r"(?:19|20)\d{6}-\d{1,2}",ref) for _,ref in header_codes(page)):
        return False
    return not any(item["enabled"] and lm.run(item,page) for item in layouts)


def read_pack(data, extract):
    """Read bounded PDF members in memory. No extraction to disk."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            if (not 2<=len(names)<=81 or len(set(names))!=len(names) or "index.json" not in names
                    or z.getinfo("index.json").file_size>65536
                    or sum(f.file_size for f in z.infolist())>64*1024**2):
                raise ValueError("Нужен ZIP с index.json и максимум 80 PDF до 64 МБ в сумме.")
            rows = json.loads(z.read("index.json"))
            if not isinstance(rows,list) or len(rows)!=len(names)-1:
                raise ValueError("Проверьте состав index.json.")
            used = set()
            samples = []
            for row in rows:
                if (not isinstance(row,dict) or not isinstance(row.get("file"),str)
                        or row["file"] not in names or row["file"] in used
                        or not row["file"].lower().endswith(".pdf")
                        or row.get("split") not in ("train","check")
                        or ("fields" in row)==("reference" in row)
                        or not (isinstance(row.get("reference"),str) or isinstance(row.get("fields"),dict))):
                    raise ValueError("Нужны file, split (train/check) и reference или fields для каждого PDF.")
                used.add(row["file"])
                samples.append((row["split"],row.get("fields",row.get("reference")),extract(z.read(row["file"]))))
            return samples
    except (zipfile.BadZipFile,RuntimeError,UnicodeError,json.JSONDecodeError) as exc:
        raise ValueError("Не удалось прочитать пакет PDF и index.json.") from exc


def discover(samples,allowed):
    if any(isinstance(ref,dict) for _,ref,_ in samples):
        return form_learning.train(samples,allowed)
    train = defaultdict(list)
    checks = []
    seen = set()
    refs = set()
    for split,ref,lines in samples:
        page = lm.words(lines)
        fingerprint = sha256(" ".join(w.text.casefold() for w in page).encode()).digest()
        values = [lm.code(v) for v in ref.split()]
        if not page or fingerprint in seen or refs.intersection(values) or len(set(values))!=len(values):
            raise ValueError("Повтор страницы или номера. Для проверки нужны независимые документы.")
        seen.add(fingerprint)
        refs.update(values)
        if any(not re.fullmatch(r"\d{1,12}[-/]\d{1,12}",v) for v in values):
            raise ValueError("Нужен номер из двух групп цифр через дефис или дробь.")
        if split=="check":
            checks.append((page,values))
        elif split=="train" and len(values)==1:
            value = values[0]
            train[lm.shape(value)].append((page,value))
        else:
            raise ValueError("Для обучения нужен номер из реестра.")
    approved = []
    reports = []
    for fmt,examples in sorted(train.items()):
        report = dict(format=fmt,train=len(examples),positive=0,negative=0,errors=0,passed=False)
        reports.append(report)
        counts = Counter()
        prefixes = set()
        for page,ref in examples:
            pos = next((i for i,value in header_codes(page) if value==ref),None)
            if pos is None:
                break
            prefixes.add(lm.token(page[pos-1].text))
            counts.update({lm.token(w.text.rstrip(":.")) for w in page[:90]
                           if len(w.text.rstrip(":."))>=4 and w.text.rstrip(":.").isalpha()})
        else:
            anchors = sorted((h for h,n in counts.items() if n>=.7*len(examples)),
                             key=lambda h:(-counts[h],h))[:5]
            if len(examples)<3 or len(anchors)<5 or len(prefixes)>8:
                continue
            rule = dict(kind="identifier",format=fmt,prefixes=sorted(prefixes))
            key = sha256(json.dumps([anchors,rule],sort_keys=True).encode()).hexdigest()[:12]
            candidate = dict(id=key,enabled=True,anchors=anchors,rules=[rule])
            lm.validate([candidate],allowed)
            if any({i for _,ids in lm.run(candidate,page) for i in ids} !=
                   {i for i,w in enumerate(page) if lm.code(w.text)==ref} for page,ref in examples):
                continue
            # The candidate is frozen before any check page is scored.
            for page,labels in checks:
                targets = {v for v in labels if lm.shape(v)==fmt}
                positive = bool(targets)
                report["positive" if positive else "negative"] += 1
                expected = {i for i,w in enumerate(page) if lm.code(w.text) in targets}
                actual = {i for _,ids in lm.run(candidate,page) for i in ids}
                if {lm.code(page[i].text) for i in expected}!=targets or expected!=actual:
                    report["errors"] += 1
            if report["positive"]>=3 and report["negative"]>=2 and not report["errors"]:
                approved.append(candidate)
                report.update(passed=True,id=key)
    return dict(layouts=approved,reports=reports)



def review(lines,masks,pending):
    """Compare frozen templates to independently drawn boxes, before learning."""
    page = lm.words(lines)
    tokens = [lm.token(w.text) for w in page]
    available = set(tokens)
    expected = set()
    for (a,b,c,d),kind in masks:
        ids = [(i,kind) for i,w in enumerate(page) if a<=w.x<=c and b<=w.y<=d]
        if not ids:
            raise ValueError("Маска не содержит слов.")
        expected.update(ids)
    checked = {}
    for item in pending:
        if len(available.intersection(item["anchors"]))<.75*len(item["anchors"]):
            continue
        actual = {(i,kind) for kind,ids in lm.run(item,page,tokens) for i in ids}
        checked[item["id"]] = actual==expected
    return dict(checked=checked,content=sha256(" ".join(tokens).encode()).hexdigest())
