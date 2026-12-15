"""Generate multilingual noisy OCR extraction pairs with exact quotes and held-out labels."""
import argparse
import json
import random
from pathlib import Path
from pipeline import read_examples


FIELDS = {
    "name": ("Пациент|Søker|Employee", "Получатель|Signert av|Applicant", "Представитель|Kontaktperson|Passenger"),
    "contact": ("Почта|E-post|Email", "Написать|Epostadresse|Reply via", "Эл. адрес|Kontakt|Send to"),
    "identifier": ("Полис|Kundenummer|Client ID", "Номер клиента|Saksnummer|Patient ID", "Пропуск|Kunde-ID|Student number"),
    "address": ("Доставка|Bosted|Home address", "Адрес|Leveringssted|Ship to", "Прописка|Gateadresse|Residence"),
    "secret": ("Пароль|Passord|Password", "Код входа|PIN-kode|Login code", "Код сброса|Tilgangskode|Access key"),
    "financial": ("Счёт|Kontonr|Bank account", "Банк. счёт|Konto|Account no", "Номер счёта|Kontonummer|Transfer account"),
    "phone": ("Телефон|Telefon|Mobile", "Тел.|Tlf|Call", "Мобильный|Mobil|Phone number"),
    "negative": ("Партия|Parti|Batch", "Маршрут|Rute|Route", "Модель|Modell|Model"),
}
NOISE = {"о": "0", "O": "0", "l": "1", "а": "a", "e": "е", "i": "l", "o": "0"}


def example(idx, split):
    lang = idx // len(FIELDS) % 3
    kind = list(FIELDS)[idx % len(FIELDS)]
    label = FIELDS[kind][split].split("|")[lang]
    num = 1300 + split*1000 + idx
    variant = idx // (len(FIELDS)*3)
    person = (("Нина Луговая", "Arne Fjord", "Hanna Lake"),
              ("Егор Ветров", "Hilde Vik", "Rita Elm"),
              ("Мирон Котов", "Ola Nord", "Joan Hill"))[split][lang]
    road = (("ул. Кленовая", "Strandveien", "North Street"),
            ("пер. Вишнёвый", "Åsveien", "Oak Avenue"),
            ("пр. Туманный", "Lyngveien", "Elm Lane"))[split][lang]
    value = {"name": person, "contact": f"post{num} @ example . invalid",
             "identifier": f"CX-{num}O5", "address": f"{road} {num}",
             "secret": f"pIn-{num}-Q", "financial": f"0000 {num} 00O0 1234",
             "phone": f"+1 2O2 555 01{num%100:02}", "negative": f"TX-{num}"}[kind]
    def corrupt(text):
        for j, c in enumerate(text):
            if c in NOISE:
                return text[:j] + NOISE[c] + text[j+1:]
        return text
    if variant % 2 == 0:
        label = corrupt(label)
    if variant % 3 != 1:
        value = corrupt(value)
    context = (("Заявление", "Søknad", "Rental form"), ("Квитанция", "Kvittering", "Invoice"),
               ("Анкета", "Reisebrev", "Registration"))[split][lang]
    lines = {"1": f"{context} / {num} шт.", "2": label + (": " if variant % 2 else " | ") + value,
             "3": ("Готово", "Ferdig", "Approved")[lang]}
    if variant % 3 == 2:
        lines["2"], lines["3"] = label, "  " + value
    match = dict(line=3 if variant % 3 == 2 else 2, quote=value, kind="contact" if kind=="phone" else kind)
    return dict(lines=lines, matches=[] if kind == "negative" else [match])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--replay", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    rng = random.Random(721)
    seen = set()
    for i, (split, count) in enumerate([("train", 144), ("validation", 24), ("holdout", 48)]):
        rows = [example(n, i) for n in range(count)]
        if split == "train":
            rows.extend(rng.sample(read_examples(args.replay)[0], 48))
            rng.shuffle(rows)
        path = args.out / (split+".jsonl")
        path.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows), encoding="utf-8")
        _, ids = read_examples(path)
        if seen & ids:
            raise ValueError("Duplicate across splits")
        seen.update(ids)
        print(split, len(rows))


if __name__ == "__main__":
    main()
