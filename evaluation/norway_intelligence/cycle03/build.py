from ctx import *
import pymupdf as pdf, re, hashlib, random

group = sys.argv[1]
assert group in ("dev", "test")
dev = group == "dev"
families = (
    ["club", "library"]
    if dev
    else "ledger refund payroll audit lease transfer consent minutes letter appeal permit grant".split()
)
# Symbolic fields. The local renderer never writes expanded text into the branch.
layouts = [
    "Postering {a}|{b} / {e}|{i}|{k}|{m}|{d}",
    "{a} > {e}|{k}|{b}|{d}|{i}|{m}",
    "{i}|{a}|{m}|{k}|{d}|{b} / {e}",
    "{b} : {a}|{k}|{m}|{i}|{e}|{d}",
    "{a} + {b}|{i}|{d}|{k}|{m}|{e}",
    "{d}|{a} / {e}|{m}|{b}|{k}|{i}",
    "{e}|{b}|{k}|{i}|{a}|{d}|{m}",
    "{d}|{a} - {b}|{m}|{i}|{e}|{k}",
    "{b},|{d}|{i}|{k}|{m}|{e}|{a}",
    "{a}|{d}|{m}|{k}|{e}|{i}|{b}",
    "{i}|{e}|{d}|{a}|{b}|{m}|{k}",
    "{m}|{a} / {b}|{d}|{i}|{k}|{e}",
]
titles = (
    ["Klubb", "Bibliotek"]
    if dev
    else [
        "Hovedbok",
        "Refusjon",
        "Lønsslipp",
        "Revisjonsnotat",
        "Leigekontrakt",
        "Overdragelse",
        "Samtykke",
        "Protokoll",
        "Brev",
        "Klage",
        "Søknad om løyve",
        "Tilskudd",
    ]
)
first = (
    "Leif Aud Ylva Georg Signe Trygve"
    if dev
    else "Odd Dag Liv Stein Rose Linn Anne-Mai Tor-Erik Øyvind Åse Bård Jørgen Mei Amina Jean-Luc Alva Håkon Rønnaug"
).split()
last = (
    "Frost Bjerke"
    if dev
    else "Røed Vik Ødegård Nygård Sætervik Bakke Strand Nilsen Iversen Mo Aas Elvestad Duong Osman Bergli Austad Hagen Borge"
).split()
ids = {}
gold = {}
for f, family in enumerate(families):
    for j in range(3 if dev else 6):
        n = f * 6 + j + (300 if dev else 0)
        uid = hashlib.sha256(f"NO03:{n}".encode()).hexdigest()[:16]
        rng = random.Random(n + 345)
        l = (j + f) % 3

        def tr(a, b, c):
            return (a, b, c)[l]

        negative = j == (2 if dev else 5)

        def person(q):
            return (
                first[q % len(first)]
                + " "
                + last[(q * 5 + q // len(first)) % len(last)]
            )

        values = dict(
            a=person(n),
            b=person(n + 91),
            e="case" + uid[:7] + "@example.invalid",
            i=f"{1+n%27:02}51{75+n%20:02}{61000+n}",
            k=f"0000.{10+n%80:02}.{32000+n}",
            m=f"{15000+n},75",
            d=f"{1+n%27:02}.{1+n//27:02}.1988",
            p=f"{45000+n},50",
            t=f"{1+n%27:02}.{1+n//27:02}.2031",
        )
        if dev:
            values["d"] = "03.09.1971"
            values["t"] = "11.10.2032"
        cats = dict(
            a="PERSON",
            b="PERSON",
            e="EMAIL",
            i="NO_ID",
            k="ACCOUNT",
            m="PRIVATE_AMOUNT",
            d="PRIVATE_DATE",
            p="PUBLIC_AMOUNT",
            t="PUBLIC_DATE",
        )
        public = (
            tr("Offentlig gebyr", "Offentleg gebyr", "Published fee")
            + " NOK {p} "
            + tr("Frist", "Frist", "Deadline")
            + " {t}"
        )
        labels = dict(
            k=tr("Konto", "Konto", "Norwegian account"),
            i=tr("Fødselsnr", "Fødselsnummer", "National ID"),
            d=tr("Født", "Fødd", "Born"),
            m=tr("Fortrolig beløp NOK", "Fortruleg sum NOK", "Confidential NOK"),
        )

        def tag(x):
            return labels.get(x, "") + " {" + x + "}" if x in labels else "{" + x + "}"

        if negative:
            lines = [
                tr("Dag og natt", "Dag og natt", "Rose and stone"),
                tr("Stein og tre", "Stein og tre", "Liv og helse"),
                tr("Åpent møte", "Ope møte", "Open meeting"),
            ]
        else:
            fmt = "{a}|{e}|{b}|{k}|{i}|{d}|{m}" if dev else layouts[f]
            lines = [re.sub(r"\{(.)\}", lambda x: tag(x[1]), z) for z in fmt.split("|")]
            if j % 2:
                lines = [
                    s.replace(
                        "{a}", tr("Signert av", "Signert av", "Signed by") + " {a}"
                    )
                    for s in lines
                ]
            if j % 3 == 1:
                lines = [
                    s.replace("{b}", tr("Kontakt", "Kontakt", "Contact") + " {b}")
                    for s in lines
                ]
        lines.insert((f + j) % (len(lines) + 1), public)
        lines.insert(0, titles[f] + " / " + tr("Utkast", "Framlegg", "For review"))
        free = (f + j // 3) % 2 == 1
        request = (
            tr("Sjekk fristen.", "Sjekk fristen.", "Check the deadline.") + " " + public
        )
        if not negative:
            request += (
                "\n"
                + tr("{a} skrev til {b}", "{a} skreiv til {b}", "{a} wrote to {b}")
                + " ({e}).\n"
                + ", ".join(tag(x) for x in rng.sample(list("ikmd"), 4))
            )
        doc = pdf.open()
        page = doc.new_page(width=520, height=410)
        meta = dict(
            lang=["nb", "nn", "mixed"][l],
            family=family,
            surface="free" if free else "derived",
        )
        record = {}
        for track, seq in [
            ("doc", lines),
            ("wire", request.splitlines() if free else lines),
        ]:
            text = ""
            items = []
            for ix, line in enumerate(seq):
                x = 24 + rng.randrange(4) * 9
                y = 28 + ix * 36
                size = 10 + n % 3
                s = line.format(**values)
                if track == "doc":
                    assert x + pdf.get_text_length(s, fontsize=size) < 519
                    page.insert_text((x, y), s, fontsize=size)
                if track == "doc":
                    chars = [
                        ch
                        for bl in page.get_text("rawdict")["blocks"]
                        for ln in bl["lines"]
                        for sp in ln["spans"]
                        for ch in sp["chars"]
                    ][-len(s) :]
                    assert "".join(ch["c"] for ch in chars) == s
                for key in re.findall(r"\{(.)\}", line):
                    v = values[key]
                    a = s.index(v)
                    box = [0, (y - size * 1.08) / 410, 0, (y + 0.29 * size) / 410]
                    if track == "doc":
                        box = [
                            chars[a]["bbox"][0] / 520,
                            box[1],
                            chars[a + len(v) - 1]["bbox"][2] / 520,
                            box[3],
                        ]
                    items.append(
                        [cats[key], len(text) + a, v, box if track == "doc" else None]
                    )
                text += s + "\n"
            record[track] = items
            save(work / (uid + "." + track), dict(text=text.rstrip()))
        assert page.get_text().strip() == read(work / (uid + ".doc"))["text"]
        (work / (uid + ".pdf")).write_bytes(doc.tobytes(no_new_id=True))
        gold[uid] = record
        ids[uid] = {
            **meta,
            **{k: digest(work / (uid + "." + k)) for k in ["doc", "wire", "pdf"]},
        }
p = work / (group + ".gold")
save(p, gold)
out = here / (group + ".json")
manifest = dict(ids=ids, labels=digest(p))
if out.exists():
    assert read(out) == manifest
else:
    save(out, manifest)
print(group, len(ids), digest(out))
