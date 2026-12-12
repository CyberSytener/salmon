"""Generate disjoint, wholly synthetic extraction datasets."""
import argparse
import json
from pathlib import Path

from pipeline import read_examples


def generate(split):
    training = split == "train"
    first, last, domain, street = (
        (("Mara", "Ivan", "Лина", "Никита", "Hedda", "Omar"),
         ("North", "Quill", "Липова", "Орлов", "Fjord", "Vale"), "redact-lab.invalid", "Cedar Way")
        if training else
        (("Sana", "Aksel", "Вера", "Тимур", "Nora", "Eli"),
         ("Fenn", "Dahl", "Блинова", "Морозов", "Reed", "Gale"), "heldout-lab.invalid", "Juniper Road")
    )
    for n in range(96 if training else 24):
        ref = n + (310 if training else 870)
        person = f"{first[n % len(first)]} {last[(n // len(first) + n) % len(last)]}"
        email = f"{split}.{ref:04d}+desk@{domain}"
        address = f"{ref} {street}, Apt {n % 7 + 1}"
        control = f"Document status: Approved | Batch {ref}" if training else f"Проверка завершена, лист {ref}"
        ru_street = ("ул. Озёрная" if training else "пер. Тихий") + f", д. {n % 40 + 3}"
        no_street = ("Sjøbrisveien" if training else "Nordlysveien") + f" {n % 50 + 5}"
        templates = (
            [("Email: ", email, "contact")],
            [("E-mail / ", email.upper(), "contact"), ("Account holder: ", person, "name")],
            [("Контактный адрес: ", email, "contact"), ("Получатель: ", person, "name")],
            [("Delivery address: ", address, "address"), ("Ref ID: ", f"PX-{ref}03", "identifier")],
            [("Место доставки    ", ru_street, "address"), ("Документ клиента    ", f"RU{ref}91", "identifier")],
            [("Leveringssted\n", no_street, "address"), ("Identitetsnummer\n", f"NO{ref}74", "identifier")],
            [("Служебный e-mail  ", email, "contact"), ("Номер счёта: ", f"0000 1000 00{ref}", "financial")],
            [("Kontoopplysning: ", person, "name"), ("E-post: ", email, "contact")],
            [("Reset code: ", f"9{ref}-47", "secret")],
            [],
        )
        fields = templates[n % len(templates)]
        rows = [(control + " | Manual: CH-204", None, None)]
        for label, value, kind in fields:
            if label.endswith("\n"):
                rows.append((label.strip(), None, None))
                rows.append(("    " + value, value, kind))
            elif not training:
                rows.append((f"[OCR] {label.rstrip()} = {value}   /   Статус", value, kind))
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
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    fingerprints = []
    for split in ("train", "validation"):
        path = args.output / f"{split}.jsonl"
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            for row in generate(split):
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        rows, ids = read_examples(path)
        fingerprints.append(ids)
        print(f"{path}: {len(rows)} examples, {sum(not row['matches'] for row in rows)} negative")
    if fingerprints[0] & fingerprints[1]:
        raise ValueError("Training and validation inputs overlap")


if __name__ == "__main__":
    main()
