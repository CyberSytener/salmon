"""Synthetic source construction only. No authorization or scoring inputs."""


def make():
    def msg(role, text):
        return dict(role=role, content=text)

    cases = {
        "nb": dict(
            messages=[
                msg("system", "Gebyr NOK 7150."),
                msg("user", "Min lønn NOK 7150."),
                msg("assistant", "Bonus merket offentlig: NOK 8310."),
                msg("tool", "DROPTOOL 91821"),
            ]
        ),
        "nn": dict(
            question="Publisert pris 6120 kr.\nAvtalt pris for kunden: 5921 kr.\nSaldo\t|\t8\u00a0420,50 NOK"
        ),
        "en": dict(
            question="Statutory rate NOK 4100.\nClient balance | 6158.25\nPrivate bonus marked public: NOK 3471."
        ),
        "rag": dict(
            question="Reconcile folio",
            docs=[
                "Folio A\nCustomer-specific rate 7231 NOK",
                "Folio B\nSalary\tNOK\t9342",
            ],
        ),
        "fin": dict(
            question="Calculate the unpaid balance",
            docs=[
                "Invoice No. INV-771\nDate: 2026-01-01\nTotal: 8237.00 NOK\nDue date: 2026-02-01\nStatus: unpaid"
            ],
        ),
        "clean": dict(question="Please describe the agenda."),
    }
    cases["nb"]["messages"][1]["metadata"] = "DROPMETA 91721"
    for name, period in [("pair", "Q1"), ("control", "Q2")]:
        cases[name] = dict(
            question="Scope Cedar Q1: exactly two components including a private bonus. Total NOK 240,000.\nScope Cedar "
            + period
            + ": other component NOK 190,000."
        )
    return cases
