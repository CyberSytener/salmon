import json, hashlib, math
from pathlib import Path
from typing import Protocol
from jsonschema import Draft202012Validator
from .schemas import manifest, prediction


class Detector(Protocol):
    def detect(self, document_id: str, payload: bytes) -> dict: ...


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    p = Path(path)
    if p.suffix != ".json" or p.stat().st_size > 32000000:
        raise ValueError("expected bounded JSON file")

    def pairs(items):
        if len(dict(items)) != len(items):
            raise ValueError("duplicate JSON key")
        return dict(items)

    return json.loads(
        p.read_bytes(), object_pairs_hook=pairs, parse_constant=lambda _: math.nan
    )


def check(condition, message):
    if not condition:
        raise ValueError(message)


def schema(obj, s):
    err = next(Draft202012Validator(s).iter_errors(obj), None)
    check(err is None, "schema violation")


def check_region(r, n):
    a, b, c, d = r["bounding_box"]
    check(r["page"] < n and 0 <= a < c <= 1 and 0 <= b < d <= 1, "invalid region")
    pts = r.get("polygon")
    if pts:
        check(all(a <= x <= c and b <= y <= d for x, y in pts), "polygon outside box")
        check(
            abs(sum(x * v - y * u for (x, y), (u, v) in zip(pts, pts[1:] + pts[:1])))
            > 1e-12,
            "degenerate polygon",
        )
    if r.get("text_span"):
        check(r["text_span"][0] < r["text_span"][1], "empty span")


def validate(m, trusted_digest=None):
    schema(m, manifest)
    check(json.dumps(m, allow_nan=False) is not None, "finite JSON")
    seen = set()
    groups = {}
    for d in m["documents"]:
        for k in ("document_id", "content_sha256"):
            v = (k, d[k])
            check(v not in seen, "duplicate " + k)
            seen.add(v)
        for k in ("original_id", "supplier_id", "source_id", "family_id"):
            check(
                groups.setdefault((k, d[k]), d["split"]) == d["split"],
                "cross-split leakage",
            )
        check(
            d["license"].strip().casefold()
            not in {"unknown", "none", "n/a", "tbd", "unspecified"},
            "unverified license",
        )
        if d["split"] == "FINAL_HOLDOUT":
            check(
                m["tier"] == "SEALED_HOLDOUT"
                and d["annotation_method"] != "automatic"
                and d["annotation_quality"] != "unconfirmed",
                "untrusted final",
            )
        if m["tier"] == "SEALED_HOLDOUT":
            check(d["split"] == "FINAL_HOLDOUT", "mixed sealed split")
        if m["tier"] != "COMMUNITY" and m["tier"] != "DEVELOPMENT":
            check(trusted_digest == fingerprint(m), "requires pinned manifest")
        check(
            len({e["entity_id"] for e in d["entities"]}) == len(d["entities"]),
            "duplicate entity",
        )
        for r in d["entities"] + d["protected_regions"] + d["public_regions"]:
            check_region(r, len(d["pages"]))
    return m


def fingerprint(m):
    return digest(json.dumps(m, sort_keys=True, separators=(",", ":")).encode())


def inspect(m):
    return {
        k: len({d[k] for d in m["documents"]})
        for k in ["document_id", "family_id", "source_id", "original_id", "supplier_id"]
    } | dict(
        entities=sum(len(d["entities"]) for d in m["documents"]), digest=fingerprint(m)
    )


def overlap(a, b):
    x, y, u, v = a
    i, j, k, l = b
    return (
        max(0, min(u, k) - max(x, i))
        * max(0, min(v, l) - max(y, j))
        / ((u - x) * (v - y))
    )


def evaluate(m, preds):
    docs = m["documents"]
    check(isinstance(preds, list) and len(preds) == len(docs), "prediction count")
    rows = []
    for d, p in zip(docs, preds, strict=True):
        schema(p, prediction)
        check(p["document_id"] == d["document_id"], "misaligned prediction")
        masks = p["masks"]
        for r in masks:
            check_region(r, len(d["pages"]))
        gold = [e for e in d["entities"] if e["required_action"] == "MASK"]
        matches = [
            {
                i
                for i, r in enumerate(masks)
                if e["page"] == r["page"]
                and overlap(e["bounding_box"], r["bounding_box"]) >= 0.95
            }
            for e in gold
        ]
        rows.append(
            dict(
                targets=len(gold),
                fn=sum(not s for s in matches),
                extra=len(masks) - len(set().union(*matches)),
                wrong=sum(
                    bool(s)
                    and not any(masks[i]["category"] == e["category"] for i in s)
                    for e, s in zip(gold, matches)
                ),
                public_hits=sum(
                    any(
                        e["page"] == r["page"]
                        and overlap(e["bounding_box"], r["bounding_box"]) > 0
                        for r in masks
                    )
                    for e in d["public_regions"]
                    + [e for e in d["entities"] if e["required_action"] == "KEEP"]
                ),
            )
        )
    return dict(
        manifest=fingerprint(m),
        documents=len(rows),
        zero=sum(r["fn"] == 0 for r in rows),
        **{k: sum(r[k] for r in rows) for k in rows[0]}
    )
