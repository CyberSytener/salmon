"""Build fictional packs once. Replay uses committed PDF bytes."""
import csv
import hashlib
import json
import shutil
from pathlib import Path

import pymupdf as pdf

ROOT = Path(__file__).parent


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(columns)
        writer.writerows(rows)


def document(path, title, fields, scan=False):
    doc = pdf.open()
    page = doc.new_page()
    page.insert_text((54, 64), title + "\n\n" + "\n".join(
        f"{key}: {value}" for key, value in fields.items()), fontsize=13)
    if scan:
        pix = page.get_pixmap(matrix=pdf.Matrix(1.4, 1.4))
        doc = pdf.open()
        doc.new_page().insert_image(page.rect, pixmap=pix)
    doc.save(path, no_new_id=True, deflate=True)


def build(i):
    entity = f"TEST-{i:02}"
    folder = ROOT / "packs" / entity
    folder.mkdir(parents=True, exist_ok=False)
    flow = "bank" if i <= 5 else "loan" if i <= 8 else "cutoff"
    account = {"bank": "1920", "loan": "2291", "cutoff": "6790"}[flow]
    cur = "EUR" if i in (4, 7, 11) else "NOK"
    year = 2025 if i in (4, 7, 11) else 2026
    close = f"{year}-12-31"
    nxt = str(year + 1)
    ref = {"bank": "B-01", "loan": "L-01", "cutoff": "INV-01"}[flow]
    binding = dict(entity=entity, account=account, currency=cur, close=close, ref=ref)
    scope = dict(**binding, workflow=flow, start=f"{year}-01-01",
                 next_end=nxt + "-12-31")
    (folder / "scope.json").write_text(json.dumps(scope, indent=2), encoding="utf8")
    if flow == "bank":
        ledger = "912\u202f450,00" if i in (1, 5) else "915.200,00"
        fields = dict(**binding, saldo="915 200,00")
        document(folder / "statement.pdf", "Kontoutskrift - utgåande saldo", fields, i == 5)
        if i == 2:
            shutil.copyfile(folder / "statement.pdf", folder / "copy.pdf")
        if i == 3:
            document(folder / "revised.pdf", "Kontoutskrift", dict(fields, saldo="915 201,00"))
    elif flow == "loan":
        ledger = "0,00" if i == 6 else "240 000,00"
        document(folder / "agreement.pdf", "Låneavtale", dict(**binding, schedule="P01"))
        if i != 8:
            document(folder / "plan.pdf", "Nedbetalingsplan - avdrag utan renter", dict(
                **binding, schedule="P01", **{f"principal {nxt}-03-15": "100 000,25",
                f"principal {nxt}-09-15": "139 999,75",
                f"principal {year+2}-01-15": "90 000,00", "interest": "650,00"}))
    else:
        ledger = "85 000,00"
        service = nxt if i == 11 else str(year)
        month = "01" if i == 11 else "12"
        document(folder / "invoice.pdf", "Leverandørfaktura - tenesteperiode", dict(
            **binding, invoice_date=nxt+"-01-15", service_start=service+"-"+month+"-01",
            service_end=service+"-"+month+"-10", total="85 000,00"), i == 12)
    date = close if i not in (9, 11) else nxt + "-01-15"
    row = list(binding.values()) + [date, ledger]
    wrong = row.copy()
    wrong[2] = "USD"
    wrong[-1] = "901,17"
    write_csv(folder / ("ledger.csv" if flow == "cutoff" else "trial.csv"),
              [*binding, "posted", "amount"], [wrong, row])


if __name__ == "__main__":
    for index in range(1, 13):
        build(index)
    hashes = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted((ROOT / "packs").rglob("*")) if p.is_file()}
    (ROOT / "freeze.json").write_text(json.dumps(hashes, indent=2), encoding="utf8")

