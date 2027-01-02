import json
from pathlib import Path

root = Path(__file__).parent


def obj(**props):
    return dict(
        type="object",
        properties=props,
        required=list(props),
        additionalProperties=False,
    )


def arr(item, n=0, m=100000):
    return dict(type="array", items=item, minItems=n, maxItems=m)


def enum(s):
    return dict(enum=s.split())


string = dict(type="string", minLength=1, maxLength=2048, pattern=r"\S")
key = dict(type="string", pattern="^[A-Za-z0-9_-]{1,128}$")
unit = dict(type="number", minimum=0, maximum=1)
index = dict(type="integer", minimum=0)
box = arr(unit, 4, 4)
region = obj(page=index, bounding_box=box)
cat = enum(
    "PERSON ORGANIZATION ADDRESS EMAIL PHONE DATE_OF_BIRTH NATIONAL_ID BANK_ACCOUNT IBAN CUSTOMER_ID DOCUMENT_ID FINANCIAL SECRET INDIRECT_IDENTIFIER OTHER"
)
entity = obj(
    entity_id=key,
    category=cat,
    subcategory=string,
    page=index,
    bounding_box=box,
    polygon=dict(anyOf=[arr(arr(unit, 2, 2), 3, 64), dict(type="null")]),
    text_span=dict(anyOf=[arr(index, 2, 2), dict(type="null")]),
    sensitivity=string,
    required_action=enum("MASK KEEP REVIEW IGNORE"),
    annotation_confidence=unit,
    provenance=string,
)
annotation = obj(
    document_id=key,
    source_id=key,
    family_id=key,
    supplier_id=key,
    original_id=key,
    language=key,
    country=key,
    document_type=string,
    modality=enum("native_pdf scanned_pdf jpeg png mixed_pdf photo"),
    license=string,
    source_reference=string,
    content_sha256=dict(type="string", pattern="^[a-f0-9]{64}$"),
    split=enum("DEVELOPMENT CALIBRATION VALIDATION FINAL_HOLDOUT"),
    annotation_version=dict(const="1.0"),
    annotation_method=enum("manual programmatic dataset automatic"),
    annotation_quality=enum("verified pixel_checked unconfirmed"),
    pages=arr(
        obj(
            width=dict(type="number", exclusiveMinimum=0),
            height=dict(type="number", exclusiveMinimum=0),
        ),
        1,
        1000,
    ),
    entities=arr(entity),
    protected_regions=arr(region),
    public_regions=arr(region),
)
manifest = obj(
    version=dict(const="1.0"),
    tier=enum("COMMUNITY VERIFIED DEVELOPMENT SEALED_HOLDOUT"),
    documents=arr(annotation, 1),
)
prediction = obj(
    document_id=key, masks=arr(obj(page=index, bounding_box=box, category=cat))
)
if __name__ == "__main__":
    for name, s in [
        ("annotation", annotation),
        ("manifest", manifest),
        ("prediction", prediction),
    ]:
        (root / (name + ".schema.json")).write_text(
            json.dumps(
                {"$schema": "https://json-schema.org/draft/2020-12/schema", **s},
                indent=2,
            )
        )
