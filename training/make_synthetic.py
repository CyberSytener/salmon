"""Generate disjoint, multilingual synthetic & Foundry business extraction datasets (EN / RU / NO)."""
import argparse
import hashlib
import json
from pathlib import Path

from pipeline import read_examples


def _fingerprint(row):
    return hashlib.sha256(json.dumps(
        [" ".join(line.split()).casefold() for line in row["lines"].values()],
        ensure_ascii=False,
    ).encode()).hexdigest()


def generate(split, count=None):
    training = split == "train"
    total = count or (160 if training else 40)
    first, last, domain, street = (
        (("Mara", "Ivan", "Лина", "Никита", "Hedda", "Omar", "Павел", "Ingrid"),
         ("North", "Quill", "Липова", "Орлов", "Fjord", "Vale", "Соколов", "Bakke"),
         "redact-lab.invalid", "Cedar Way")
        if training else
        (("Sana", "Aksel", "Вера", "Тимур", "Nora", "Eli", "Дарья", "Henrik"),
         ("Fenn", "Dahl", "Блинова", "Морозов", "Reed", "Gale", "Громова", "Solberg"),
         "heldout-lab.invalid", "Juniper Road")
    )
    ru_prefixes = ("ул. Озёрная", "пер. Лесной", "пр. Северный", "наб. Речная") if training else (
        "ул. Садовая", "пер. Тихий", "пр. Морской", "наб. Заводская"
    )
    no_streets = ("Sjøbrisveien", "Fjellveien", "Granittveien") if training else ("Nordlysveien", "Kystveien", "Elveveien")

    for n in range(total):
        ref = n + (310 if training else 870)
        person = f"{first[n % len(first)]} {last[(n // len(first) + n) % len(last)]}"
        email = f"{split}.{ref:04d}+desk@{domain}"
        phone = f"+47 9{ref % 10} {(ref * 3) % 90 + 10:02d} {(ref * 7) % 90 + 10:02d} {(n * 11) % 90 + 10:02d}"
        ru_phone = f"8 (9{n % 10}{ref % 10}) 555-{ref % 90 + 10:02d}-{(n * 3) % 90 + 10:02d}"
        address = f"{ref} {street}, Apt {n % 7 + 1}"
        ru_street = f"{ru_prefixes[n % len(ru_prefixes)]}, д. {n % 40 + 3}, кв. {n % 18 + 1}"
        no_street = f"{no_streets[n % len(no_streets)]} {n % 50 + 5}"
        control = f"Document status: Approved | Batch {ref}" if training else f"Проверка завершена, лист {ref}"
        org_name = f'ООО «{"СеверПром" if training else "АрктикСервис"}-{ref % 9 + 1}»'
        contract_code = f"ДГ-2026-{ref}"
        invoice_code = f"СЧ-{ref}-А"

        id_prefixes = ("XY", "KL", "AB", "TR", "RU", "NO", "ID", "ZX") if training else ("QW", "MN", "CD", "VK", "RU", "NO", "ID", "PL")
        doc_id = f"{id_prefixes[n % len(id_prefixes)]}00{ref}{n % 90 + 10}"
        templates = (
            [("Email: ", email, "contact")],
            [("E-mail / ", email.upper(), "contact"), ("Account holder: ", person, "name")],
            [("Контактный адрес: ", email, "contact"), ("Получатель: ", person, "name")],
            [("Delivery address: ", address, "address"), ("Ref ID: ", f"PX-{ref}03", "identifier")],
            [("Место доставки ", ru_street, "address"), ("Документ клиента ", doc_id, "identifier")],
            [("Место доставки\n", ru_street, "address"), ("Паспорт / ID\n", f"45 18 {ref:03d}912", "identifier")],
            [("Leveringssted\n", no_street, "address"), ("Identitetsnummer\n", doc_id, "identifier")],
            [("Kunde: ", person, "name"), ("Leveringssted\n", no_street, "address"),
             ("Место доставки ", ru_street, "address"), ("Документ клиента ", doc_id, "identifier")],
            [("Заказчик: ", person, "name"), ("Телефон: ", ru_phone, "contact"), ("E-mail: ", email, "contact"),
             ("Адрес доставки: ", ru_street, "address"), ("Номер документа ", doc_id, "identifier")],
            [("Customer: ", person, "name"), ("Delivery address: ", address, "address"),
             ("Client document ", doc_id, "identifier"), ("Phone: ", phone, "contact"),
             ("IBAN: ", f"NO93 8601 111{ref % 10} 947", "financial"), ("API key: ", f"sk-synth-{ref}AbCdEf987654", "secret")],
            [("Служебный e-mail ", email, "contact"), ("Номер счёта: ", f"0000 1000 00{ref}", "financial"),
             ("Получатель: ", person, "name")],
            [("Kontoopplysning: ", person, "name"), ("Telefon: ", phone, "contact"),
             ("Leveringssted\n", no_street, "address")],
            [(f"Договор №{contract_code} с {org_name} | Контакт: ", ru_phone, "contact"),
             ("Адрес объекта физлица: ", ru_street, "address"), ("Паспорт клиента ", doc_id, "identifier")],
            [(f"Счёт №{invoice_code} | Насосный узел CH-204 | IBAN: ", f"NO93 8601 111{ref % 10} 947", "financial")],
            [("Reset code: ", f"9{ref}-47", "secret"), ("API key: ", f"sk-synth-{ref}AbCdEf987654", "secret")],
            [],
            [(f"Акт осмотра стенда CH-204 по договору №{contract_code} ({org_name})", None, None)],
        )
        fields = templates[n % len(templates)]
        rows = [(control + " | Manual: CH-204", None, None)]
        for label, value, kind in fields:
            if value is None:
                rows.append((label, None, None))
            elif label.endswith("\n"):
                rows.append((label.strip(), None, None))
                suffix = " / Статус: OK" if (n % 2 == 1) else ""
                rows.append((value + suffix, value, kind))
            elif n % 2 == 0 and not label.rstrip().endswith((":", "/")):
                rows.append((f"{label}{value} / Статус", value, kind))
            elif not training or n % 4 == 3:
                rows.append((f"[OCR] {label.rstrip()} = {value} / Статус", value, kind))
            else:
                rows.append((label + value, value, kind))
        rows.append(("Retention period: 30 days | Public help page" if training else
                     "Поле Email | Форма утверждена | 10 рабочих дней", None, None))
        offset = n % len(rows)
        rows = rows[offset:] + rows[:offset]
        yield {
            "lines": {str(i): line for i, (line, _, _) in enumerate(rows, 1)},
            "matches": [{"line": i, "quote": value, "kind": kind}
                        for i, (_, value, kind) in enumerate(rows, 1) if value is not None],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--train-count", type=int, default=160)
    parser.add_argument("--val-count", type=int, default=40)
    parser.add_argument("--extra-verified", type=Path, help="Optional verified-training.jsonl exported from Foundry Hub")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    val_path = args.output / "validation.jsonl"
    train_path = args.output / "train.jsonl"
    mode = "w" if args.overwrite else "x"

    with val_path.open(mode, encoding="utf-8", newline="\n") as stream:
        for row in generate("validation", args.val_count):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    val_rows, val_ids = read_examples(val_path)

    seen_train = set()
    extra_added = 0
    with train_path.open(mode, encoding="utf-8", newline="\n") as stream:
        for row in generate("train", args.train_count):
            fp = _fingerprint(row)
            seen_train.add(fp)
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        if args.extra_verified and args.extra_verified.is_file():
            extra_rows, _ = read_examples(args.extra_verified)
            for row in extra_rows:
                fp = _fingerprint(row)
                if fp not in seen_train and fp not in val_ids:
                    seen_train.add(fp)
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                    extra_added += 1

    train_rows, train_ids = read_examples(train_path)
    if train_ids & val_ids:
        raise ValueError("Training and validation inputs overlap")
    print(f"{train_path}: {len(train_rows)} examples ({sum(not r['matches'] for r in train_rows)} negative, {extra_added} from verified hub)")
    print(f"{val_path}: {len(val_rows)} examples ({sum(not r['matches'] for r in val_rows)} negative)")


if __name__ == "__main__":
    main()
