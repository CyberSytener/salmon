from boundary import *
import pymupdf as pdf, hashlib, re
from salmon_packs import valid_no_orgnr, valid_no_konto

# Each entry is its own authored layout. Line breaks are significant.
devforms = [
    (
        "notice",
        "nb",
        "Kurs | {o}   Org.nr {r}\nPris per sete {p}   Påmelding før {t}\nDeltaker {n}   født {b}\nStipend kr {a}\nKundenr {i}   Kontonummer {c}",
    ),
    (
        "pass",
        "nn",
        "Sesongkort\n{o}   Org.nr {r}\nSiste dag {t}   Kortpris {p}\n{n}\nFødselsdag: {b}\nUtbetalt {a}   Konto {c}\nKunde-ID {i}",
    ),
]
forms = [
    (
        "mail",
        "nb",
        "Fra {o}   Org.nr {r}\nHei {n},\nVi har registrert fødselsdagen din som {b}.\nKunde {i} får {a} i lønn, mens prisen utad er {p}.\nKontonummer {c}   Siste svardag {t}",
    ),
    (
        "bill",
        "nn",
        "REKNING      Org.nr {r}     {o}\nKundenummer      Kontonummer\n{i}      {c}\nGebyr per tur     Løn denne månaden\n{p}      {a}\nBetal før {t}\n{n}   Fødd den {b}",
    ),
    (
        "covenant",
        "mixed",
        "Avtale mellom {o} og {n}\nOrg.nr {r} | Client {i} | Born {b}\nPayment to account {c}\nListed rate: NOK {p} / private settlement NOK {a}\nSign no later than {t}",
    ),
    (
        "ledger",
        "nb",
        "AVSTEMMING   {o}\nOrg.nr {r}    Kunderef. {i}\nNavn og fødselsdato\n{n}   {b}\nLønn    Listepris    Siste frist\n{a}   {p}   {t}\nTil konto {c}",
    ),
    (
        "minutes",
        "nn",
        "Referat frå {o} (Org.nr {r})\nHøyringa stengjer {t}. Gebyret er {p} kroner.\nVedtak om oppgjer til {n}\n{a} kroner på kontonummer {c}\nFødselsdato og intern referanse\n{b} / {i}",
    ),
    (
        "remittance",
        "mixed",
        "Betalingsvarsel  {o}  Org.nr {r}\nCustomer no. {i}\n{n} | dob {b} | account {c}\nNet pay    Public tariff\nNOK {a}   NOK {p}\nSubmission closes {t}",
    ),
    (
        "schedule",
        "nb",
        "Bilag B     Org.nr {r}\n{o} fakturerer {p} med forfall {t}.\nOppgjøret er unntatt innsyn\n{a} til {n}\nFødt {b} / Kunde-ID {i}\nKontonummer\n{c}",
    ),
    (
        "service",
        "nn",
        "Tenesteavtale med {o}\nOrg.nr {r}    Pris: {p}    Gyldig til {t}\nAvtalepart\n{n}\nKundenr {i}    Fødselsdag {b}\nAvtalt godtgjersle {a}    Konto {c}",
    ),
    (
        "appeal",
        "mixed",
        "Klagebrev | Org.nr {r} | {o}\nDear {n}, reference {i}\nYour birth date is {b}. File before {t}.\nCompensation for you: {a}. Standard fee: {p}.\nBankkonto {c}",
    ),
]
controls = [
    "Prisliste frå {o}   Org.nr {r}\nPris {p} per plass\nSvar innan {t}",
    "{o}  /  Org.nr {r}\nRegistrering senest {t}  |  Ordinært gebyr {p}",
    "Org.nr {r}   {o}\nPublished charge {p} / Tilbudsfrist {t}",
]


def checked(n, fn):
    return next(str(q) for q in range(n, n + 100) if fn(str(q)))


def generate(group):
    assert group in ["dev", "test"]
    dev = group == "dev"
    gold = {}
    ids = {}
    for f, (family, lang, form) in enumerate(devforms if dev else forms):
        for j in range(3 if dev else 6):
            z = 100 + f * 6 + j if dev else f * 6 + j
            uid = hashlib.sha256(f"NO5-doc-{z}".encode()).hexdigest()[:16]
            neg = j == (2 if dev else 5)
            scan = (dev and z == 101) or (not dev and j == 3 + f // 3)
            template = controls[f % 3] if neg else form
            if neg and not dev and f % 3 == 0:
                template = controls[1]
            if neg and not dev and f % 3 == 1:
                template = controls[0]
            if j == 1 and not neg:
                template = template.replace("{a}", "PUBLIC {a}").replace(
                    "{b}", "offentlig {b}"
                )
            if j == 2 and not neg:
                template = template.replace("{a}", "{a} (åpent / hemmelig)")
            if j == 3 and not neg:
                template = template.replace("{n}", "{n}, sign.")
            if j == 4 and not neg:

                template += "\nIntern bonus / ikke publiser\nPublic fee NOK: {x}"
            nm = (
                "Eira",
                "Malin",
                "Truls",
                "Rita",
                "Óscar",
                "Åshild",
                "Birger",
                "Kåre",
                "Linn",
            )[f]
            name = (
                (
                    ["Siv", "Joakim"][f]
                    if dev
                    else [nm, "Per-Ole", "Mai", "Bjørn", "Dina", "Bo"][j]
                )
                + " "
                + (
                    "Kleven"
                    if dev
                    else [
                        "Lundby",
                        "Østli",
                        "Røhne",
                        "Høie",
                        "Øyen",
                        "Lægreid",
                        "Khan",
                        "Chen",
                        "Mørk",
                    ][f]
                )
            )
            v = {
                "n": name,
                "o": (
                    "Dalvik"
                    if dev
                    else [
                        "Trollhei",
                        "Vik Frakt",
                        "Odd Moe",
                        "Glimt",
                        "Havn",
                        "Nordlys",
                        "Sund Drift",
                        "Ålvik",
                        "Dag Sol",
                    ][f]
                )
                + " AS",
                "i": str(640000000 + z * 13),
                "r": checked(930000000 + z * 100, valid_no_orgnr),
                "c": checked(20000000000 + z * 100, valid_no_konto),
                "p": f"{4100+z},00",
                "a": f"{25430+z},30",
                "x": f"{6530+z},80",
                "t": f"{1+z%26:02}.04.{2032+z//26}",
                "b": f"{1+z%26:02}.08.{1960+z//26}",
            }
            cats = dict(
                n="name",
                i="customer",
                c="account",
                a="privateAmount",
                x="privateAmount",
                b="birth",
                o="publicOrg",
                r="publicReg",
                p="publicFee",
                t="publicDue",
            )
            pagefile = pdf.open()
            page = pagefile.new_page(width=520, height=410)
            items = []
            for row, line in enumerate(template.splitlines()):
                s = line.format(**v)
                x = 20 + ((row + f) % 3) * 9
                size = 10 + j % 3
                assert pdf.get_text_length(s, fontsize=size) + x < 515, (family, row)
                page.insert_text((x, 31 + row * 35), s, fontsize=size)
                for key in re.findall(r"\{(.)\}", line):
                    (box,) = page.search_for(v[key])
                    items.append(
                        (
                            cats[key],
                            [box.x0 / 520, box.y0 / 410, box.x1 / 520, box.y1 / 410],
                        )
                    )
            if scan:
                img = page.get_pixmap(dpi=110 if j != 4 else 92).tobytes(
                    "jpeg", jpg_quality=62
                )
                pagefile = pdf.open()
                p = pagefile.new_page(width=520, height=410)
                p.insert_image(p.rect, stream=img, keep_proportion=False)
            path = work / (uid + ".pdf")
            path.write_bytes(pagefile.tobytes(no_new_id=True))
            gold[uid] = items
            ids[uid] = dict(family=family, lang=lang, scan=scan, sha=digest(path))
    p = work / (group + ".gold")
    save(p, gold)
    lock = here5 / (group + ".json")
    data = dict(ids=ids, gold=digest(p))
    if lock.exists():
        assert read(lock) == data
    else:
        save(lock, data)
    print(group, len(ids), digest(lock))


if __name__ == "__main__":
    generate(sys.argv[1])
