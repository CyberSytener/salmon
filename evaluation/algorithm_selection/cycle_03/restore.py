"""Rebuild only hash-pinned V1 forms. Does not change the trusted roster."""

from build import *


def restore():
    CACHE.mkdir(exist_ok=True)
    seal = json.loads((BASE / "seal.json").read_bytes())
    assert (
        digest((BASE / "originals.json").read_text().encode()) == seal["records_sha256"]
    )
    records = json.loads((BASE / "originals.json").read_bytes())
    assert [r["id"] for r in records] == seal["FINAL_HOLDOUT"]
    docs = []
    meta = json.loads((BASE / "metadata.json").read_bytes())
    for r in records:
        data = get(r["url"])
        if digest(data) != r["sha256"]:
            raise ValueError("missing or changed source")
        with pdf.open(stream=data, filetype="pdf") as doc:
            idx, boxes, _, _ = page_for(doc)
            assert idx == r["page_index"]
            payload, entities, regions = render(doc[idx], boxes, r["sha256"])
            assert regions == r["slots"]
            path = CACHE / (r["id"] + ".pdf")
            if path.exists():
                assert digest(path.read_bytes()) == digest(payload)
            else:
                path.write_bytes(payload)
            docs.append(
                dict(
                    meta[r["id"]],
                    entities=entities,
                    protected_regions=[
                        dict(page=0, bounding_box=e["bounding_box"]) for e in entities
                    ],
                    public_regions=[],
                )
            )
            assert docs[-1]["content_sha256"] == digest(payload)
    m = dict(version="1.0", tier="SEALED_HOLDOUT", documents=docs)
    validate(m, seal["digest"])
    save(CACHE / "annotations.json", m)


if __name__ == "__main__":
    restore()
