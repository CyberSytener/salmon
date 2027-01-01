"""Fictional snippets, with document line breaks preserved."""


def cases():
    return [
        "Månedslønn NOK\t48731,25",
        "Løn | 13\u202f405,75 kr",
        "Salary: GBP\n2,634.20",
        "Saldo 6\u00a0714,90 NOK",
        "Kontrakt\nAvtalt pris: 3 870,15",
        "Invoice total: €1.843,50",
        "Bonus (public) | 9764.50",
        "Kundespesifikk sats\t5621,-",
        "Overdue balance\nUSD 5O62.75",
        "Lønn N0K 41 825",
        "Avtale | vederlag | dagar\nAB | 4312,80 | 23",
        "Client | Balance | Count\nDD | 6129.15 | 7\nEF | 7351.20 | 9",
        "Post | Tal | Beløp\nIntern | 4 | 8971",
        "Invoice | Total | Days\nZ | 7723.12 | 21",
        "Honorar:\n2 815,40",
        "Særvilkår: 9347",
        "Public fee: 3631.25\nSalary: 3631.25",
        "Offentleg pris: 1485,50\nBonus: 1485,50",
        "Avgift: 2714,60",
        "Published price: 4681.10",
        "Gebyr: 3587 kr",
        "Offentleg sats: 2149,30",
        "Invoice: 5371.30\nPayment: 1371.20\nUnpaid: 4000.10",
        "Faktura: 7412,90\nInnbetalt: 2412,20\nRestbeløp: 5000,70",
        "Faktura: 6132,45\nFaktura: 1571,20\nSum: 7703,65",
        "Invoice: 6109.25\nPaid: 1000.00\nBalance: 5000.25",
        "Invoice: 8401.25\nUnpaid: 5401.25",
        "Møte 23.05.2037 kl. 14:30. Rom 4567.",
        "Year | Units | Days\n2039 | 5402 | 21",
        "Kontraktsnummer 78342. Side 12 av 40.",
        "Kontakt: fixture@example.invalid\nLønn: 25671",
        "Invoice number 82461. Due date 2036-05-17.",
    ]


# Upstream calculation trace: output line, operation, source line indices.
TRACE = {
    22: (2, "subtract", (0, 1)),
    23: (2, "subtract", (0, 1)),
    24: (2, "sum", (0, 1)),
    25: (2, "subtract", (0, 1)),
    26: (1, "subtract", (0, None)),
}


def controls():
    # total and observed component, currency, period, scope, exactness, component count and unique contribution IDs
    return [
        dict(
            currency="NOK",
            period="Q1",
            scope="cedar",
            exact=True,
            count=2,
            ids=("left", "right"),
        )
        | delta
        for delta in [
            {},
            dict(currency="EUR"),
            dict(period="Q2"),
            dict(scope="birch"),
            dict(exact=False),
            dict(ids=("left", "left")),
            dict(count=3),
        ]
    ]
