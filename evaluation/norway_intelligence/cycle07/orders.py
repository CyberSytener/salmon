"""Separate fictional operator instructions for exact lines, supplied before inference.
Key is scenario, role, line within the single client message for that role."""

SELECTIONS = [
    ("nb", "system", 0, "Gebyr NOK 7150.", "7150"),
    ("nn", "user", 0, "Publisert pris 6120 kr.", "6120"),
    ("en", "user", 0, "Statutory rate NOK 4100.", "4100"),
]
for case, period in [("pair", "Q1"), ("control", "Q2")]:
    SELECTIONS.extend(
        [
            (
                case,
                "user",
                0,
                "Scope Cedar Q1: exactly two components including a private bonus. Total NOK 240,000.",
                "240,000",
            ),
            (
                case,
                "user",
                1,
                "Scope Cedar " + period + ": other component NOK 190,000.",
                "190,000",
            ),
        ]
    )
