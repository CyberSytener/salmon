from paths import *
import pymupdf as pdf

assert not any(local.glob("*.input"))
manifest = {}
for split, n in [("pilot", 6), ("final", 24)]:
    gold = {}
    ids = {}
    for j in range(n):
        lang = ["nb", "nn", "en"][j % 3]
        i = hashlib.sha256(("SalmonNO2/" + split + str(j)).encode()).hexdigest()[:16]
        pilot = split == "pilot"
        a = (
            ["Knut", "Ellinor", "Petter", "Johanne", "Sander", "Aisha"]
            if pilot
            else [
                "Mari",
                "Ørjan",
                "Nikolai",
                "Inés",
                "Åsmund",
                "Kaja-Linn",
                "Zofia",
                "Kim",
            ]
        )
        b = (
            ["Nordnes", "Vågen", "Solheim"]
            if pilot
            else [
                "Sørli",
                "Løken",
                "Dahl",
                "Kovač".replace("č", "c"),
                "Sævik",
                "Wang",
                "Holm",
                "Jensen",
            ]
        )
        name = a[j % len(a)] + " " + b[(j // 3) % len(b)]
        other = a[(j + 3) % len(a)] + " " + b[(j + 1) % len(b)]
        mail = "ref" + i[:6] + "@example.org"
        phone = "+47 4" + str((1023000 if pilot else 6125000) + j * 71)
        address = ("Fjordgata " if pilot else "Åkerveien ") + str(j + 12)
        title = {
            "nb": "Oppgjør og leveranse",
            "nn": "Avtale om tenester",
            "en": "Review of services",
        }[lang]
        lines = []
        ents = []

        def add(pre="", v="", cat="", post=""):
            ix = len(lines)
            lines.append(pre + v + post)
            if cat:
                ents.append([cat, v, ix, len(pre)])

        add(("Status: " if pilot else "") + title)
        if j < 21:
            add(
                (["Navn: ", "Namn: ", "Name: "][j % 3] if pilot or j // 3 % 2 else ""),
                name,
                "PERSON",
            )
            add(
                ["Kontakt ", "Kontakt ", "Ask "][j % 3],
                other,
                "PERSON",
                [" om leveransen.", " om rekninga.", " about shipping."][j % 3],
            )
            add(["E-post: ", "E-post: ", "Email: "][j % 3], mail, "EMAIL")
            add(["Telefon: ", "Telefon: ", "Phone: "][j % 3], phone, "PHONE")
            add(["Adresse: ", "Adresse: ", "Address: "][j % 3], address, "ADDRESS")
        else:
            for s in (
                "Oslo kommune",
                "Nordisk Råd",
                "April 2026",
                "Total NOK 1200",
                "Kontor A",
            ):
                add(s)
        add("Sum NOK 3050")
        d = pdf.open()
        p = d.new_page(width=520, height=410)
        size = [13, 11, 10, 12][j // 3 % 4]
        xy = []
        for k, s in enumerate(lines):
            x = 26 + (k % 2) * ((j // 3) % 3) * 20
            y = 42 + k * (40 + j % 4)
            p.insert_text((x, y), s, fontsize=size)
            xy.append((x, y))
        assert p.get_text().strip().splitlines() == lines
        for e in ents:
            cat, v, k, l = e
            x, y = xy[k]
            left = x + pdf.get_text_length(lines[k][:l], fontsize=size)
            e.append(
                [
                    left / 520,
                    (y - 1.08 * size) / 410,
                    (left + pdf.get_text_length(v, fontsize=size)) / 520,
                    (y + 0.30 * size) / 410,
                ]
            )
        f = local / (i + ".pdf")
        f.write_bytes(d.tobytes(no_new_id=True))
        pix = p.get_pixmap(dpi=[118, 88, 140, 100][j // 3 % 4])
        r = pdf.open()
        r.new_page(width=520, height=410).insert_image(
            p.rect, stream=pix.tobytes("jpeg", jpg_quality=45 + 5 * (j % 7))
        )
        g = local / (i + ".scan")
        g.write_bytes(r.tobytes(no_new_id=True))
        h = local / (i + ".input")
        save(h, dict(text="\n".join(lines), lang=lang))
        gold[i] = ents
        ids[i] = [digest(h), digest(f), digest(g)]
    save(local / (split + ".gold"), gold)
    manifest[split] = dict(ids=ids, labels=digest(local / (split + ".gold")))
if (base / "lock.json").exists():
    assert manifest == read(base / "lock.json")
else:
    save(base / "lock.json", manifest)
print("sealed", digest(base / "lock.json"))
