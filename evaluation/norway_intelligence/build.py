from common import *
import pymupdf as pdf, numpy as np, random, re, io
from PIL import Image
from collections import Counter

cache = root / "norway-data"
rng = random.Random(731)
pdf.TOOLS.mupdf_display_errors(False)
pdf.TOOLS.mupdf_display_warnings(False)
out = lab / "inputs"
out.mkdir(exist_ok=True)


def candidates():
    seen = set()
    for f in sorted(cache.glob("*.pdf.json")):
        for rec in read(f):
            h = rec["sha"]
            if h in seen:
                continue
            seen.add(h)
            b = (cache / sha(rec["url"].encode())).read_bytes()
            assert sha(b) == h
            try:
                d = pdf.open(stream=b, filetype="pdf")
                if d.needs_pass or d.embfile_count():
                    continue
                p = d[0]
                s = p.get_text().lower()
                if (
                    p.rotation
                    or len(s) < 100
                    or re.search(r"©|copyright|all rights reserved|\b\d{11}\b", s)
                ):
                    continue
                if any(w.field_type == 7 and w.field_value for w in p.widgets()):
                    continue
                lang = max(
                    ("nb", "nn", "en"),
                    key=lambda k: sum(
                        s.split().count(v)
                        for v in {
                            "nb": "og eller skal som til navn ikke av for er".split(),
                            "nn": "ikkje namn frå søknadsskjemaet kva eg ein dei adressefelt dykk".split(),
                            "en": "the of or and for name to is in".split(),
                        }[k]
                    ),
                )
                if re.search(
                    r"\b(ikkje|frå|eg|namn|fødselsnummeret ditt|kva|dykk)\b", s
                ):
                    lang = "nn"
                if not re.search(r"\b(og|the|namn|som|and|til|of|eller)\b", s):
                    continue
                yield rec, d, lang
            except Exception:
                continue


def signature(p):
    pix = p.get_pixmap(colorspace=pdf.csGRAY)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    sig = np.asarray(Image.fromarray(a).resize((48, 64)), float)
    return a, sig


def slots(a):
    # Ink-free horizontal runs, excluding page borders
    ys, xs = a.shape
    result = []
    for y in range(28, ys - 24, 2):
        if result and result[-1][1] + 16 > y:
            continue
        row = a[y - 11 : y + 4].min(axis=0) > 226
        row[:18] = False
        row[-18:] = False
        runs = np.flatnonzero(np.diff(row)).reshape(-1, 2)
        if len(runs):
            start, end = max(runs, key=lambda t: t[1] - t[0])
            if end - start > 133:
                result.append((int(start) + 4, y))
    return result


names = [
    ["Eirik", "Kari", "Jan-Ole", "Nora", "Ida", "Omar", "Per", "Maja"],
    [
        "Åse",
        "Øyvind",
        "Lærke",
        "Anne-Lise",
        "Søren",
        "Zoë",
        "Amina",
        "Li",
        "Jean-Luc",
        "Márta",
        "Bjørn",
        "Sævar",
    ],
]
surnames = [
    ["Havnes", "Fjordmo", "Skareng", "Dalvik"],
    [
        "Østli",
        "Åsheim",
        "Næss",
        "Nguyen",
        "García",
        "Lind-Ås",
        "Kowalski",
        "Haddad",
        "Yu",
        "Olsen",
        "Berg",
        "Ahmed",
        "Høvik",
        "Sætre",
    ],
]


def create(fam, lang, dev, src=None, rec=None, spots=None):
    i = len(gold)
    ident = sha(("no01-v1-" + str(i)).encode())[:18]
    d = pdf.open()
    syn = src is None
    if syn:
        p = d.new_page(width=595, height=842)
        heads = {
            "invoice": "Faktura / Invoice",
            "agreement": "Avtale om oppdrag",
            "letter": "Melding om ny kontakt",
            "ledger": "Rekneskap og utbetaling",
            "memo": "Internal review",
            "order": "Bestilling og levering",
        }
        p.insert_text((36, 48), heads[fam], fontsize=17)
        spots = [
            (
                (
                    35 + (j % 2) * 270
                    if fam in ["invoice", "ledger", "order"]
                    else 38 + rng.randrange(3) * 14
                ),
                98 + j * rng.randrange(30, 33),
            )
            for j in range(17)
        ]
        spots = [(x, 92 + j * (29 + i % 9)) for j, (x, y) in enumerate(spots)]
        if fam in ["invoice", "ledger", "order"]:
            for x, y in spots:
                p.draw_line((x, y + 5), (x + 222, y + 5), color=(0.65,) * 3)
    else:
        p = d.new_page(width=src[0].rect.width, height=src[0].rect.height)
        p.show_pdf_page(p.rect, src, 0)
        spots = sorted(rng.sample(spots, min(17, len(spots))), key=lambda t: t[1])
    positive = i % 13 != 4
    kinds = [
        "name",
        "contact",
        "name",
        "address",
        "contact",
        "name",
        "contact",
        "address",
        "name",
        "contact",
        "name",
        "address",
        "contact",
        "name",
        "contact",
    ]
    n = min(len(spots), 11 + i % 5) if positive else 0
    rows = []
    for j, (x, y) in enumerate(spots[: max(n, 4)]):
        k = kinds[j] if positive else "public"
        number = int(not dev) * 400000 + i * 20 + j
        name = (
            rng.choice(names[int(not dev)]) + " " + rng.choice(surnames[int(not dev)])
        )
        val = {
            "name": name,
            "contact": (
                f"p{number}@t.invalid" if j % 2 else f"+47 {80000000+number:08d}"
            ),
            "address": ("Skoglia " if dev else "Månevegen ") + str(number),
            "public": ["Status OK", "Total NOK 500", "Oslo kommune", "April 2026"][
                j % 4
            ],
        }[k]
        tag = {
            "name": {"nb": "Navn", "nn": "Namn", "en": "Name", "mixed": "Navn"}[lang],
            "contact": "Kontakt" if lang in ("nb", "nn") else "Contact",
            "address": "Adresse" if lang != "en" else "Address",
            "public": "",
        }[k]
        label = tag + ": " if tag and (i + j) % 3 else ""
        suffix = ""
        if syn and fam in ("letter", "memo") and k == "name":
            label, suffix = (
                ("Please ask ", " for details.")
                if lang in ("en", "mixed")
                else ("Ta kontakt med ", " om saka.")
            )
        size = min(
            11 if syn else 8.5,
            (218 if syn else 126)
            / pdf.get_text_length(label + val + suffix, fontsize=1),
        )
        p.insert_text((x, y), label + val + suffix, fontsize=size)
        if positive:
            left = x + pdf.get_text_length(label, fontsize=size)
            rows.append(
                [
                    k,
                    val,
                    [
                        left / p.rect.width,
                        (y - size * 1.08) / p.rect.height,
                        (left + pdf.get_text_length(val, fontsize=size)) / p.rect.width,
                        (y + size * 0.30) / p.rect.height,
                    ],
                    bool(label),
                ]
            )
    scan = i % 11 == 1
    if scan:
        pix = p.get_pixmap(dpi=105 + i % 3 * 25)
        img = pix.tobytes("jpeg", jpg_quality=47 + i % 4 * 12)
        d = pdf.open()
        q = d.new_page(width=p.rect.width, height=p.rect.height)
        q.insert_image(q.rect, stream=img)
    b = d.tobytes(garbage=4, deflate=True, no_new_id=True)
    (out / (ident + ".pdf")).write_bytes(b)
    gold[ident] = rows
    roster[ident] = dict(
        split="dev" if dev else "test",
        family=fam,
        language=lang,
        scan=scan,
        source=rec["src"] if rec else "synthetic",
        original=rec["sha"] if rec else None,
        content=sha(b),
        targets=len(rows),
    )


def build():
    sigs = []
    for rec, d, lang in candidates():
        a, s = signature(d[0])
        spots = slots(a)
        if len(spots) < 9 or any(np.mean(abs(s - u)) < 7 for u in sigs):
            continue
        sigs.append(s)
        f = rec["src"]
        create(f, lang, f in ("brreg", "trondheim", "veg", "ntnu"), d, rec, spots)
        if len(sigs) >= 155:
            break
    for f in ["invoice", "agreement", "letter", "ledger", "memo", "order"]:
        for j in range(6):
            create(
                f,
                ["nb", "nn", "en", "mixed", "nn", "nb"][j],
                f in ["invoice", "letter"],
            )
    print(
        len(roster),
        sum(map(len, gold.values())),
        Counter(v["source"] for v in roster.values()),
        Counter(v["language"] for v in roster.values()),
    )
    for key in ["dev", "test"]:
        ids = [i for i, r in roster.items() if r["split"] == key]
        save(lab / (key + ".gold"), {i: gold[i] for i in ids})
        save(here / (key + ".json"), {i: roster[i] for i in ids})
    save(
        here / "seal.json",
        {
            k: [digest(here / (k + ".json")), digest(lab / (k + ".gold"))]
            for k in ["dev", "test"]
        },
    )


if __name__ == "__main__":
    gold = {}
    roster = {}
    assert not (here / "seal.json").exists()
    build()
