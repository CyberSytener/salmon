"""Run from the local model directory with two private BRREG snapshots in registry26/."""

import hashlib, json, sys, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server

root = Path("registry26")
pages = [root / f"page{i}.json" for i in range(2)]
rows = [r for p in pages for r in json.loads(p.read_bytes())["_embedded"]["enheter"]]
assert len(rows) == len({r["organisasjonsnummer"] for r in rows}) == 1000
old = {p.name.split(".")[0][6:] for p in Path(sys.argv[1]).glob("brreg-*.raw.json")}
assert old


def values(r):
    a = r["forretningsadresse"]
    return [
        ("Forretningsadresse", " ".join(a.get("adresse") or []), "address"),
        ("Telefon", r.get("telefon"), "contact"),
        ("Mobil", r.get("mobil"), "contact"),
        ("E-postadresse", r.get("epostadresse"), "contact"),
        ("Navn", r["navn"], "public"),
        ("Næringskode", r["naeringskode1"]["beskrivelse"], "public"),
        ("Antall ansatte", str(r["antallAnsatte"]), "public"),
    ]


def keys(r):
    return {
        re.sub(r"\W", "", s.casefold()) for _, s, k in values(r) if s and k != "public"
    }


def doc(r, bare=False):
    fields = []
    gold = []
    lines = {}
    for i, (label, value, kind) in enumerate(values(r), 1):
        if not value:
            continue
        s = value if bare else f"{label}: {value}"
        if kind != "public":
            gold.append([i, value, kind])
        lines[i] = (s, [(j, j + 1, (j, i, j + 1, i + 1)) for j in range(len(s))])
        fields.append([i, s, value, False])
    rules = [
        [m["box"][1], m["text"], m["kind"]]
        for m in server.scan_page(0, lines, False)[0]
    ]
    for f in fields:
        f[3] = any(f[0] == i and f[2] == v for i, v, _ in rules)
    return dict(fields=fields, gold=gold, rules=rules)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


pool = sorted(
    [r for r in rows if r["organisasjonsnummer"] not in old],
    key=lambda r: digest(r["organisasjonsnummer"]),
)
test = pool[:400]
blocked = set().union(*map(keys, test))
train = [r for r in pool[400:] if keys(r).isdisjoint(blocked)][:200]
assert len(train) == 200
data = dict(
    train=list(map(doc, train)),
    registry=list(map(doc, test)),
    bare=[doc(r, True) for r in test],
)
# Keep the second test separate from both development and training.
used = {r["organisasjonsnummer"] for r in train + test}
seen = blocked.union(*map(keys, train))
blind = [
    r for r in pool if r["organisasjonsnummer"] not in used and keys(r).isdisjoint(seen)
][:300]
assert len(blind) == 300
data["train_bare"] = [doc(r, True) for r in train]
data["blind"] = [doc(r) for r in blind]
data["blind_bare"] = [doc(r, True) for r in blind]
meta = dict(
    pages=[hashlib.sha256(p.read_bytes()).hexdigest() for p in pages],
    old_excluded=len(rows) - len(pool),
)
for k, docs in data.items():
    meta[k] = [
        len(docs),
        sum(len(d["fields"]) for d in docs),
        sum(len(d["gold"]) for d in docs),
    ]
print(meta)
(root / "dataset.json").write_text(json.dumps(data))
(root / "meta.json").write_text(json.dumps(meta, indent=2))
