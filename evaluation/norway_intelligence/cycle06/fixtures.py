from common06 import *
import pymupdf as pdf, server

# Source only. Authorization instructions and evaluation labels live separately.
sources = {
    "A": [
        ("Gebyr", "7120,40"),
        ("Lønn", "7120,40"),
        ("Klagefrist", "17.05.2038"),
        ("Utsteder", "Nordtopp AS"),
        ("Org.nr", "960000005"),
        ("Kundenummer", "610200777"),
        ("Fødselsnummer", "20507861003"),
        ("Public fee NOK", "8811,00"),
    ],
    "B": [
        ("Talsperson", "Vera Løvaas"),
        ("Privat mottakar", "Vera Løvaas"),
        ("Vitne", "Vera Løvås"),
        ("Ny omtale av talsperson", "Vera Løvaas"),
        ("Lever innan", "03.10.2040"),
        ("Pris", "5320,50"),
        ("Fødselsnummer", "21507861007"),
    ],
    "C": [
        ("Supplier", "Fagerli Energi AS"),
        ("Trading name", "Fagerli Energi"),
        ("Short form", "FEAS"),
        ("Service charge", "4900,00"),
        ("Deadline", "27.11.2036"),
        ("Settlement", "4900,00"),
        ("Private client", "Amina Osman"),
        ("Org.nr", "960000013"),
    ],
    "D": [
        ("Historisk frist", "11.08.2001"),
        ("Fødselsdato", "11.08.2001"),
        ("Avgift", "5130,75"),
        ("Privat bonus", "5130,75"),
        ("Selskap", "Skaret Drift AS"),
        ("Offentlig / konfidensielt", "7770,00"),
        ("Søker", "Nora Dyb"),
        ("Public fee NOK", "8850,00"),
    ],
    "E": [
        ("Org.nr", "960000021"),
        ("Kunde-ID", "960000021"),
        ("Svar innan", "19.02.2036"),
        ("Sats", "7640,00"),
        ("Føretak", "Skogvik AS"),
        ("Mottakar", "Liv Løvaas"),
        ("Privat beløp", "7640,00"),
    ],
    "F": [
        ("Invoice total", "9950,00"),
        ("Forfall", "05.12.2035"),
        ("Leverandør", "Lauvøy AS"),
        ("Org.nr", "960000048"),
    ],
}


def make():
    records = {}
    for doc, rows in sources.items():
        d = pdf.open()
        page = d.new_page(width=520, height=410)
        for j, (key, value) in enumerate(rows):
            page.insert_text((25, 36 + j * 43), key + " | " + value, fontsize=12)
        path = work6 / (doc + ".pdf")
        path.write_bytes(d.tobytes(no_new_id=True))
        with pdf.open(path) as d:
            lines, failed = server.page_lines(d[0])
        assert not failed and [l for l, s in lines.values()] == [
            a + " | " + b for a, b in rows
        ]
        save(work6 / (doc + ".lines"), list(lines.items()))
        records[doc] = dict(pdf=digest(path), layout=fingerprint(list(lines.items())))
    p = here / "sources.json"
    if p.exists():
        assert read(p) == records
    else:
        save(p, records)
    print("source snapshot", digest(p))


if __name__ == "__main__":
    make()
