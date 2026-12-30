from paths import *
from score import coverage, norm, overlap, s, pdf, np, Image, io
from collections import Counter
from difflib import SequenceMatcher
import re

split, *modes = sys.argv[1:]
lock = read(base / "lock.json")[split]
gate = "stock adapted pasteguard privaite mini".split()
models = "presidio gliner opf rizzo".split()
seal = {}
for i, hs in lock["ids"].items():
    for ext, sha in zip(["input", "pdf", "scan"], hs):
        assert digest(local / (i + "." + ext)) == sha
    for ext in (
        gate
        + models
        + modes
        + [m + "." + e for m in modes for e in ["export", "n6", "small"]]
        + (["rizzo.pdf", "rreport"] if read(local / (i + ".rizzo"))["pred"] else [])
    ):
        p = local / (i + "." + ext)
        seal[p.name] = digest(p)
save(raw / (split + "-predictions.json"), seal)
p = local / (split + ".gold")
assert digest(p) == lock["labels"]
gold = read(p)
rows = []


def residual(text):
    t = norm(text)
    full = partial = 0
    for k, v, *_ in g:
        if norm(v) in t:
            full += 1
        elif any(
            norm(a) in t
            for a in (
                v.split("@")[:1]
                if k == "EMAIL"
                else [norm(v)[-6:]] if k == "PHONE" else v.split()
            )
            if len(a) >= 3
        ):
            partial += 1
    return dict(full=full, partial=partial, leak=int(full + partial > 0))


def track(m):
    z = get(m)
    lines = list(z["lines"].values())
    text = "\n".join(l for l, a in lines)
    pred = get(m + ".n6")
    boxes = pred["boxes"]
    coords = [(l[a:b], r) for l, sp in lines for a, b, r in sp]
    with pdf.open(local / (i + (".pdf" if m == "native" else ".scan"))) as doc:
        ink = np.asarray(s.page_image(doc[0], 2400).convert("L")) < 150
    with pdf.open(local / (i + "." + m + ".export")) as doc:
        img = np.asarray(
            Image.open(
                io.BytesIO(doc.extract_image(doc[0].get_images()[0][0])["image"])
            ).convert("RGB")
        )
    paint = np.zeros_like(ink)
    h, w = ink.shape
    pad = max(2, int(np.ceil(max(w / 520, h / 410))))
    for k, (x, y, u, v), _ in boxes:
        paint[
            max(0, int(y * h) - pad) : int(np.ceil(v * h)) + pad + 1,
            max(0, int(x * w) - pad) : int(np.ceil(u * w)) + pad + 1,
        ] = True
    result = Counter()
    for k, v, _, _, r in g:
        outcome = coverage(img, ink, r, paint)
        result[outcome] += 1
        result["personFull"] += int(k == "PERSON" and outcome == "full")
        hit = norm(v) in norm(text)
        result["textHit"] += int(hit)
        result["personHit"] += int(hit and k == "PERSON")
        result["located"] += int(
            norm(v) in norm(" ".join(word for word, b in coords if overlap(b, r) > 0.4))
        )
    publicWords = sum(
        any(overlap(b, mask) > 0.5 for _, mask, _ in boxes)
        and not any(overlap(b, a) > 0.3 for *_, a in g)
        for _, sp in get("native")["lines"].values()
        for _, _, b in sp
    )
    add(
        m,
        publicWords=publicWords,
        **result,
        clean=int(result["full"] == len(g)),
        similarity=SequenceMatcher(
            None, norm(d["text"]), norm(text), autojunk=False
        ).ratio(),
        off=sum(not any(overlap(a, b) > 0 for *_, a in g) for k, b, _ in boxes),
        ram=z["ram"],
        dt=z["dt"],
        pipeline=z["dt"] + pred["dt"] + pred["export"]
    )
    if m == "native":
        assert text == d["text"]
        offset = 0
        spans = []
        for l, sp in lines:
            for a, b, r in sp:
                for kind, mask, _ in boxes:
                    if overlap(r, mask) > 0.5:
                        label = {
                            "name": "PERSON",
                            "address": "ADDRESS",
                            "contact": "EMAIL" if "@" in l else "PHONE",
                        }[kind]
                        spans.append([offset + a, offset + b, label])
            offset += len(l) + 1
        detect("N6", dict(pred=spans, dt=pred["dt"]))


def detect(m, z):
    truth = []
    for k, v, line, pos, _ in g:
        a = sum(len(x) + 1 for x in d["text"].splitlines()[:line]) + pos
        assert d["text"][a : a + len(v)] == v
        truth.append(
            (k, set(j for j in range(a, a + len(v)) if not d["text"][j].isspace()))
        )
    labels = {
        "FULLNAME": "PERSON",
        "EMAIL_ADDRESS": "EMAIL",
        "TELEPHONENUM": "PHONE",
        "PHONE_NUMBER": "PHONE",
        "STREET": "ADDRESS",
        "LOCATION": "ADDRESS",
        "CITY": "ADDRESS",
        "BUILDINGNUM": "ADDRESS",
    }
    grouped = {}
    for a, b, label in z["pred"]:
        tag = label.upper().replace(" ", "_")
        grouped.setdefault(labels.get(tag, tag), set()).update(range(a, b))
    public = [
        set(range(*m.span()))
        for m in re.finditer(r"\S+", d["text"])
        if not any(set(range(*m.span())) & r for k, r in truth)
    ]
    for cat in ["PERSON", "PHONE", "EMAIL", "ADDRESS", "common", "all"]:
        if m == "presidio" and cat in ["ADDRESS", "all"]:
            continue
        ref = [
            r
            for k, r in truth
            if cat == "all" or (cat == "common" and k != "ADDRESS") or cat == k
        ]
        union = set().union(
            *(
                v
                for k, v in grouped.items()
                if cat == "all" or (cat == "common" and k != "ADDRESS") or cat == k
            )
        )
        tp = sum(r <= union for r in ref)
        fp = sum(bool(word & union) for word in public)
        actual = set().union(*ref)
        predicted = {j for j in union if not d["text"][j].isspace()}
        add(
            m,
            charTP=len(actual & predicted),
            charFN=len(actual - predicted),
            charFP=len(predicted - actual),
            category=cat,
            tp=tp,
            fn=len(ref) - tp,
            fp=fp,
            clean=int(tp == len(ref)),
            dt=z["dt"],
            ram=z.get("ram"),
        )


for i, d in inputs(split):
    g = gold[i]

    def get(ext):
        return read(local / (i + "." + ext))

    def add(method, **kw):
        rows.append(dict(id=i, lang=d["lang"], targets=len(g), method=method, **kw))

    for m in gate:
        z = get(m)
        packets = z.pop("packets")
        add(
            m,
            **z,
            count=len(packets),
            **residual(
                " ".join(json.dumps(json.loads(x), ensure_ascii=False) for x in packets)
            )
        )
    for m in models:
        detect(m, get(m))
    if get("rizzo")["pred"]:
        with pdf.open(local / (i + ".rizzo.pdf")) as doc:
            add("RizzoPDF", **get("rreport"), **residual(doc[0].get_text()))
    for m in modes:
        track(m)
save(raw / (split + ".json"), rows)
for m in gate + modes + ["RizzoPDF", "N6"] + models:
    a = [
        r for r in rows if r["method"] == m and r.get("category", "common") == "common"
    ]
    print(
        m,
        {
            k: sum(r.get(k, 0) for r in a)
            for k in "full partial clean off leak textHit personHit located tp fp fn".split()
            if any(k in r for r in a)
        },
        round(np.median([r["dt"] for r in a])),
    )
