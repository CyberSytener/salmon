from paths import *

# Additional free-text surface, no tuning between batches.
ids = {}
gold = {}
names = [
    "Ragna",
    "Eivind",
    "Synnøve",
    "Maja-Liv",
    "Bjørn",
    "Tiril",
    "Zoë",
    "Alma",
    "Ståle",
    "Isak",
    "Kari",
    "Mikkel",
]
surnames = [
    "Lia",
    "Næss",
    "Bø",
    "Rønning",
    "Lund",
    "Håland",
    "Aasen",
    "Øde",
    "Alvik",
    "Dalen",
    "Tran",
    "Berg",
]
for j in range(36):
    lang = ["nb", "nn", "en"][j % 3]
    i = hashlib.sha256(("free-" + str(j)).encode()).hexdigest()[:16]
    a = names[j % 12] + " " + surnames[(j + j // 12) % 12]
    b = names[(j + 5) % 12] + " " + surnames[(j + 7 + j // 12) % 12]
    price = str(7800 + 7 * j)
    mail = i[:7] + "@example.invalid"
    prefix = ["Beløp", "Sum", "Amount"][j % 3] + f" NOK {price}\n"
    lines = [
        [f"{a} og {b} signerte.", f"{a} og {b} skreiv under.", f"{a} and {b} signed."],
        [f"{a} → {b} / {mail}"] * 3,
        [f"Frå: {a}\n> {b} ({mail})"] * 3,
        [f"«{b}», sa {a}.", f"«{b}», sa {a}.", f"“{b}”, said {a}."],
        [f"{a} | {mail}\n{b}"] * 3,
        ["Offentlig pris", "Offentleg pris", "Public price"],
    ][j // 6][j % 3]
    f = local / (i + ".input")
    save(f, dict(lang=lang, text=prefix + lines))
    ids[i] = [digest(f)]
    gold[i] = [v for v in (a, b, mail) if v in lines]
p = local / "free.gold"
save(p, gold)
lock = dict(ids=ids, labels=digest(p))
if (base / "free.json").exists():
    assert lock == read(base / "free.json")
else:
    save(base / "free.json", lock)
print(digest(base / "free.json"))
