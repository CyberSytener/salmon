"""Remove each family from the library before applying visual registration."""

from acquire import *


def run():
    templates, _ = forms.load_templates(root)
    results = []
    for j, d in enumerate(read(root / "cases.json")):
        if d["key"].endswith("text"):
            continue
        name = d["key"].split("-")[0]
        available = {k: v for k, v in templates.items() if k != name}
        with pdf.open(root / (d["key"] + ".pdf")) as doc:
            m, failed = geometry(forms.gray(doc[0]), available)
            results.append(
                dict(
                    id=oid("irs", j),
                    family=oid("layout", j // 3),
                    abstain=failed,
                    false_match=not failed,
                    boxes=len(m),
                )
            )
    save("unseen.json", results)
    print(Counter(r["abstain"] for r in results))


if __name__ == "__main__":
    run()
