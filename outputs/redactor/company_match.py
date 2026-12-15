"""Norwegian company suggestions. Never persist fuzzy matches as verified links."""
from collections import defaultdict
import re
from rapidfuzz import fuzz, process


def norm(value):
    return " ".join(re.findall(r"[^\W_]+", (value or "").casefold()))


def street(value):
    return re.sub(r"\b(veien|vegen)\b", "vei", norm(value)).replace(" ", "")


def same(a, b):
    return bool(a and b and a == b)


def features(q, c):
    flags = ""
    if same(street(q.get("street")), street(c.get("street"))):
        flags += "S"
    if same(norm(q.get("zip")), norm(c.get("zip"))):
        flags += "Z"
    if same(norm(q.get("city")), norm(c.get("city"))):
        flags += "C"
    words = norm(q["name"]).split()
    if words and words[-1] in ("as", "asa", "sa", "ks", "ans", "da"):
        form = norm(c.get("form"))
        if form:
            flags += "F" if form == words[-1] else "X"
    return flags or "-"


class Index:
    def __init__(self, catalog):
        self.catalog = catalog
        self.names = {k:norm(c["name"]) for k,c in catalog.items()}
        self.blocks = defaultdict(set)
        for k,c in catalog.items():
            for key in self.keys(c):
                self.blocks[key].add(k)

    @staticmethod
    def keys(c):
        for field, fn in (("street", street), ("zip", norm)):
            if value := fn(c.get(field)):
                yield field, value

    def search(self, q, exclude=None):
        name = norm(q["name"])
        if not name:
            raise ValueError("Missing company name")
        top = process.extract(name, self.names, scorer=fuzz.ratio, limit=12)
        ids = {k for _,_,k in top}
        for key in self.keys(q):
            ids.update(self.blocks.get(key, ()))
        ids.discard(exclude)
        ranked = []
        for k in sorted(ids):
            n = self.names[k]
            flags = features(q, self.catalog[k])
            raw = fuzz.ratio(name, n)
            score = max(raw, fuzz.token_sort_ratio(name, n))
            score += 23*("S" in flags) + 10*("Z" in flags) + 3*("C" in flags) - 18*("X" in flags)
            ranked.append((n, round(raw, 3), k, flags, round(score, 3)))
        return sorted(ranked, key=lambda o:-o[4])[:5], [x for x in top if x[2]!=exclude][:5]


def rules(options):
    order = sorted(range(len(options)), key=lambda i:-options[i][4])
    i, j = order[:2]
    _, raw, _, flags, value = options[i]
    gap = value-options[j][4]
    conflict = "X" in flags
    pick = i+1 if not conflict and (raw == 100 or (value >= 91 and gap >= 6)) and gap > 0 else 0
    high = pick and (raw == 100 or ("S" in flags and "Z" in flags and raw >= 75 and gap >= 10))
    return pick, bool(high)


def supports_candidate(option, agrees_with_rules):
    _, ratio, _, flags, value = option
    return "X" not in flags and (
        agrees_with_rules
        or ("S" in flags and "Z" in flags and ratio >= 48)
        or (ratio >= 75 and value >= 84)
    )


def needs_model(options):
    """Skip inference when its answer cannot change the final decision."""
    pick, high = rules(options)
    return not high and any(
        supports_candidate(option, i == pick) for i, option in enumerate(options, 1)
    )


def hybrid(options, llm):
    pick, high = rules(options)
    if high:
        return pick
    if llm and supports_candidate(options[llm-1], llm == pick):
        return llm
    return 0
