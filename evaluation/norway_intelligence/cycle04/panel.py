from common04 import *
import hashlib, pymupdf as pdf, server, random
from salmon_packs import valid_no_orgnr, valid_no_konto

group = sys.argv[1]
assert group in ["dev", "test"]
dev = group == "dev"
families = (
    ["Kursbevis", "Klubbnotat"]
    if dev
    else [
        "Reiserekning",
        "Skifteattest",
        "Anbod",
        "Skademelding",
        "Årsoppgåve",
        "Saksframlegg",
        "Forskot",
        "Stipendbrev",
        "Høyringsvar",
    ]
)
orders = (
    ["paDbiorc", "baopcrDi"]
    if dev
    else [
        "orapbDic",
        "ipbcroDa",
        "cbiaDopr",
        "obcpaiDr",
        "Diaorc bp".replace(" ", ""),
        "racpiobD",
        "prDiocba",
        "aiDrpbco",
        "irDabopc",
    ]
)


def checked(seed, fn):
    return next(str(n) for n in range(seed, seed + 100) if fn(str(n)))


ids = {}
gold = {}
for f, family in enumerate(families):
    for j in range(3 if dev else 6):
        n = (120 if dev else 0) + f * 6 + j
        i = hashlib.sha256(("norway04-" + str(n)).encode()).hexdigest()[:16]
        lang = (f + j) % 3

        def tr(*args):
            return args[lang]

        control = j == (2 if dev else 5)
        name = (
            "Una Eik"
            if dev
            else [
                "Ingvild Årnes",
                "Bjørk Høvik",
                "Ali Rahimi",
                "May-Liss Øye",
                "Sølve Myr",
                "Ada Tveit",
                "Dag Engen",
                "Gro Løvås",
                "Åge Haug",
            ][f]
        )
        if not dev and 0 < j < 5:
            name = ["Nora", "Eli", "Hans", "Håvard", "Ola"][j] + " " + name.split()[-1]
        org = (
            "Vintervik"
            if dev
            else [
                "Nordspor",
                "Lind & Kvist",
                "Åsmyr",
                "Liv Dahl",
                "Tindheim",
                "Sjøbris",
                "Eikvik",
                "Fjordtre",
                "Lyngdal",
            ][f]
        ) + " AS"
        priv = (
            tr("Årslønn", "Årsløn", "Salary")
            if j % 2 == 0
            else tr("Fortrolig oppgjør", "Fortruleg oppgjer", "Confidential settlement")
        )
        fee = (
            tr("Offentlig gebyr", "Offentleg gebyr", "Public fee")
            if f % 2 == 0
            else tr(
                "Publisert fakturatotal",
                "Publisert fakturasum",
                "Published invoice total",
            )
        )
        due = tr("Innleveringsfrist", "Leveringsfrist", "Filing deadline")
        birth = tr("Fødselsdato", "Fødd", "Date of birth")
        if j == 2:
            priv = tr("Beløp", "Beløp", "Amount")
            birth = tr("Dato", "Dato", "Date")
        if j == 3:
            priv = fee + " / " + priv
            birth = due + " / " + birth
        if j == 4:
            fee = tr("Pris etter sats", "Fastsett pris", "Tariff")
            due = tr("Svar innen", "Svar innan", "Respond by")
        prefix = tr("Offentlig virksomhet", "Offentleg verksemd", "Public company")
        if j == 1:
            prefix = tr("Part", "Part", "Party")
        if j == 3:
            prefix = (
                tr("Privatperson", "Privatperson", "Private person") + " / " + prefix
            )
        person = tr("Mottaker", "Mottakar", "Recipient") if j != 1 else ""
        fields = {
            "a": ("AMOUNT", priv + " NOK", f"{31000+n},25"),
            "p": ("PUBLIC_AMOUNT", fee + " NOK", f"{21000+n},95"),
            "b": ("DATE", birth, f"{n%25+1:02}.07.{1971+n//25}"),
            "D": ("PUBLIC_DATE", due, f"{n%25+1:02}.09.{2035+n//25}"),
            "o": ("PUBLIC_ORG", prefix, org),
            "r": ("PUBLIC_REG", "Org.nr", checked(890000000 + n * 100, valid_no_orgnr)),
            "i": ("PERSON", person, name),
            "c": (
                "ACCOUNT",
                "Kontonummer",
                checked(10000000000 + n * 100, valid_no_konto),
            ),
        }
        # ID-like controls use a deliberately invalid month, distinct from account checks.
        keys = list(orders[f])
        assert sorted(keys) == sorted(fields)
        if not control:
            fields["x"] = ("ID", "Fødselsnummer", f"{n%25+1:02}5078{75000+n}")
            keys.insert((n + 2) % 9, "x")
        doc = pdf.open()
        page = doc.new_page(width=520, height=410)
        rows = []
        items = []
        page.insert_text((25, 28), family, fontsize=12)
        rows.append(family)
        for k in keys:
            cat, label, val = fields[k]
            if control and not cat.startswith("PUBLIC"):
                continue
            pre = label + (": " if j % 2 == 0 else " - ") if label else ""
            s = pre + val
            x = 20 + ((f + len(rows)) % 4) * 11
            y = 28 + len(rows) * (34 + n % 4)
            page.insert_text((x, y), s, fontsize=10 + n % 3)
            (box,) = page.search_for(val)
            items.append(
                [
                    cat,
                    len("\n".join(rows)) + 1 + len(pre),
                    val,
                    [box.x0 / 520, box.y0 / 410, box.x1 / 520, box.y1 / 410],
                ]
            )
            rows.append(s)
        path = local / (i + ".pdf")
        path.write_bytes(doc.tobytes(no_new_id=True))
        with pdf.open(path) as source:
            lines, failed = server.page_lines(source[0])
        text = "\n".join(x[0] for x in lines.values())
        assert not failed and text == "\n".join(rows)
        for k, a, v, b in items:
            assert text[a : a + len(v)] == v
        (local / (i + ".txt")).write_bytes(text.encode())
        save(local / (i + ".lines"), list(lines.items()))
        ids[i] = dict(
            family=family,
            lang=["nb", "nn", "mixed"][lang],
            **{ext: digest(local / (i + "." + ext)) for ext in ["pdf", "txt", "lines"]},
        )
        gold[i] = items
p = local / (group + ".gold")
save(p, gold)
lock = here / (group + ".json")
manifest = dict(ids=ids, labels=digest(p))
if lock.exists():
    assert read(lock) == manifest
else:
    save(lock, manifest)
print(group, len(ids), digest(lock))
