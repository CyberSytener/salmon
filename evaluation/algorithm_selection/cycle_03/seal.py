"""Pre-score curation. Invoke immediately after build, never after scoring."""

from leakage import *


def family(r):
    n = r["url"].split("/")[-1].lower()
    s = r["source"]
    if s == "opm":
        return (
            s + "_" + next((x for x in ("sf", "ri", "of") if n.startswith(x)), "agency")
        )
    if s == "dol":
        return s + "_" + n.split("-")[0]
    if s == "uscis":
        return s + "_" + n[0]
    if s == "courts":
        return (
            s
            + "_"
            + (
                "ao"
                if n.startswith("ao")
                else "bankruptcy" if n.startswith(("form_b", "b_")) else "pleadings"
            )
        )
    return "uk_" + ("adoption" if re.match(r"a\d", n) else "other")


def curate():
    ann = read(CACHE / "annotations.json")
    records = read(BASE / "originals.json")
    prior = {norm(s) for s in training()} | {
        norm(s)
        for d in read(ROOT / "parsed.json")["general"]
        for _, s, _, _ in d["fields"]
    }
    prev = []
    docs = []
    accepted = []
    reasons = Counter()
    for d, r in zip(ann["documents"], records, strict=True):
        with pdf.open(CACHE / (r["id"] + ".pdf")) as doc:
            text = doc[0].get_text()
        lines = {norm(s) for s in text.splitlines() if s.strip()}
        words = re.sub(r"\d+", "#", norm(text)).split()
        grams = set(zip(words, words[1:], words[2:]))
        if lines & prior:
            reasons["shared_line"] += 1
            continue
        if "cm-623s.pdf" in r["url"].lower() or "owcp-1500" in r["url"].lower():
            reasons["language_or_third_party"] += 1
            continue
        if any(len(g & grams) > 0.8 * len(g | grams) for g in prev):
            reasons["near_text"] += 1
            continue
        prev.append(grams)
        d["family_id"] = family(r)
        docs.append(d)
        accepted.append(r)
    ann["documents"] = docs
    validate(ann, fingerprint(ann))
    inv = read(BASE / "inventory.json")
    inv.update(
        inspect(ann),
        additional_exclusions=reasons,
        by_source=Counter(d["source_id"] for d in docs),
        groups=Counter(d["family_id"] for d in docs),
    )
    save(BASE / "inventory.json", inv)
    save(BASE / "originals.json", accepted)
    save(CACHE / "annotations.json", ann)
    save(
        BASE / "seal.json",
        dict(
            digest=fingerprint(ann),
            records_sha256=digest(
                (BASE / "originals.json").read_text().replace("\r\n", "\n").encode()
            ),
            seed=42,
            DEVELOPMENT=["general", "IRS", "archive", "all_previous"],
            CALIBRATION=["local_control_values"],
            VALIDATION=["synthetic_transform_tests"],
            FINAL_HOLDOUT=[d["document_id"] for d in docs],
        ),
    )
    print(inv)
    audit()


if __name__ == "__main__":
    curate()
