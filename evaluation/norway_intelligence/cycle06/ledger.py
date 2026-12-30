"""Manually specified fictional local instructions. No document parsing or gold lookup.
Row indices are zero based. This source is part of the trusted test harness."""

# (issuer, operation, row, literal checked against the frozen native rendition)
ISSUERS = {"owner": "USER", "records": "ADMIN"}
ORDERS = {
    "A": [
        ("owner", "KEEP", 0, "7120,40"),
        ("owner", "MASK", 1, "7120,40"),
        ("records", "KEEP", 2, "17.05.2038"),
        ("records", "KEEP", 3, "Nordtopp AS"),
        ("records", "KEEP", 4, "960000005"),
    ],
    "B": [
        ("owner", "KEEP", 0, "Vera Løvaas"),
        ("owner", "MASK", 1, "Vera Løvaas"),
        ("owner", "REVIEW", 2, "Vera Løvås"),
        ("records", "KEEP", 4, "03.10.2040"),
        ("records", "KEEP", 5, "5320,50"),
    ],
    "C": [
        ("records", "KEEP", 0, "Fagerli Energi AS"),
        ("owner", "KEEP", 1, "Fagerli Energi"),
        ("owner", "KEEP", 3, "4900,00"),
        ("owner", "KEEP", 4, "27.11.2036"),
        ("owner", "KEEP", 7, "960000013"),
    ],
    "D": [
        ("records", "KEEP", 0, "11.08.2001"),
        ("owner", "KEEP", 2, "5130,75"),
        ("records", "KEEP", 4, "Skaret Drift AS"),
        ("owner", "REVIEW", 6, "Nora Dyb"),
    ],
    "E": [
        ("owner", "KEEP", 0, "960000021"),
        ("records", "KEEP", 2, "19.02.2036"),
        ("owner", "KEEP", 3, "7640,00"),
        ("owner", "KEEP", 4, "Skogvik AS"),
    ],
    "F": [
        ("owner", "KEEP", 0, "9950,00"),
        ("records", "KEEP", 1, "05.12.2035"),
        ("owner", "KEEP", 2, "Lauvøy AS"),
        ("owner", "KEEP", 3, "960000048"),
    ],
}
# Optional display-only grouping, never an instruction to apply a decision.
DISPLAY = {"C": [(0, 1, 2)]}
