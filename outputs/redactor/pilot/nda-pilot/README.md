# Salmon NDA Pilot — Norwegian Accounting (2 Isolated Matters)

Reproducible offline end-to-end client rehearsal spanning document ingestion through pixel-verified PDF redaction export.  
All fixtures are 100% synthetic, and the emitted JSON report contains zero PII.

## Scenario Composition
1. **`fjord-bygg-no` (Bokmål):**
   - EHF 3.0 UBL XML invoice (`125 000.00 NOK`, 20 days overdue, `Org.nr`, `KID`, `IBAN`).
   - Hybrid PDF (`oppdrag-nordlys.pdf`) containing an embedded `factur-x.xml` attachment (`4 800.00 EUR`), `Fødselsnummer`, `D-nummer`, `Kundenummer`, `Kontonummer`, an NDA project codename, and a quasi-identifier triple.
2. **`vestland-havbruk-no` (Nynorsk):**
   - Accounting memo / invoice (`87 500.00 NOK`, `Organisasjonsnummer`, `Kundenr.`, `Kontonummer`, and a distinct NDA codename).

## Running the Rehearsal
```bash
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/pilot/nda-pilot/run_pilot_rehearsal.py
```

To persist the redacted PDF and PII-free summary report to disk:
```bash
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/pilot/nda-pilot/run_pilot_rehearsal.py --out /tmp/salmon-pilot-out
```

## Verified Guarantees
- Zero plaintext PII stored in SQLite or FTS5.
- Exact local `Decimal` financial calculations with strict currency separation (`NOK` and `EUR` are never summed together).
- Cross-workspace RBAC isolation (`HTTP 403` across search, Gateway, pseudonym rehydration, and Redactor session tokens).
- Mandatory protection non-weakening even when all declarative `Community Packs` are disabled (`enabledPacks=[]`).
- Complete stripping of the embedded `factur-x.xml` attachment, PDF metadata, and text layer + native `(0, 0, 0)` pixel verification via [`pdf_verify.py`](../../pdf_verify.py).
- Tamper-evident `SHA-256` audit hash-chain integrity.

## Scope & Limitations
This rehearsal validates synthetic Norwegian accounting documents against the offline `mock` provider. It does not substitute for an independent external security review, real camera-captured document testing, or clean-room Windows portable VM acceptance.
