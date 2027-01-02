from build import *

sys.path.insert(0, str(BASE.parent / "cycle_02"))
from error_overlap import training, ROOT, read, corpus


def audit():
    raw = read(ROOT / "parsed.json")["general"]
    seen = training()
    by = Counter()
    shared = set()
    docs = set()
    for j, d in enumerate(raw):
        for _, s, v, c in d["fields"]:
            if s in seen:
                by[
                    (
                        "service_label"
                        if ":" in s
                        else (
                            "bare_cyr"
                            if re.search("[а-яё]", s.lower())
                            else "bare_latin"
                        )
                    )
                ] += 1
                docs.add(j)
                shared.add(s)
    result = dict(
        previous_overlap=by, unique_strings=len(shared), affected_docs=len(docs)
    )
    manifest = read(CACHE / "annotations.json")
    assert fingerprint(manifest) == read(BASE / "inventory.json")["digest"]
    fields = {norm(s) for s in seen}
    gen = {norm(s) for d in raw for _, s, v, c in d["fields"]}
    count = Counter()
    for d in manifest["documents"]:
        key = d["document_id"]
        b = (CACHE / (key + ".pdf")).read_bytes()
        assert digest(b) == d["content_sha256"]
        with pdf.open(stream=b, filetype="pdf") as doc:
            lines = {norm(s) for s in doc[0].get_text().splitlines() if s.strip()}
        for k, prior in [("train", fields), ("general", gen)]:
            count[k + "_target_overlap"] += sum(
                norm(v) in prior for c, v in values(key)
            )
            count[k + "_common_lines"] += len(lines & prior)
            count[k + "_common_line_docs"] += bool(lines & prior)
    result["new"] = count
    save(BASE / "leakage.json", result)
    print(result)


if __name__ == "__main__":
    audit()
