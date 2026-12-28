"""Run the local photo name check with original Commons JPEGs. See PHOTO_NAMES.md."""

import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from phrase_index import compile_dictionaries

# Approximate rectangles around visible lettering, in original image pixels.
CASES = {
    "GeorgeOrwell.jpg": ("George Orwell", []),
    "George_Orwell_(5020641703).jpg": (
        "George Orwell",
        [(724, 425, 1598, 562), (483, 605, 1873, 830)],
    ),
    "Virginia_Woolf_1882-1941_Novelist_and_Critic_lived_here_1907-1911_Blue_Plaque.jpg": (
        "Virginia Woolf",
        [],
    ),
    "Dickens-plaque-tavistock.jpg": (
        "Charles Dickens",
        [(76, 94, 234, 122), (68, 126, 240, 156)],
    ),
    "Charles_Dickens'_Blue_Plaque,_Woburn_Place,_London_WC1_-_geograph.org.uk_-_730161.jpg": (
        "Charles Dickens",
        [(195, 247, 270, 260), (192, 261, 274, 275)],
    ),
}


def run(folder):
    terms = sorted({name for name, _ in CASES.values()})
    modules = compile_dictionaries(
        {"name": dict(terms=terms, exceptions=[])},
        server.TEXT_CATEGORIES,
        review_names=True,
    )
    for filename, (expected, targets) in CASES.items():
        data = (folder / filename).read_bytes()
        result = server.scan_photo(data, False, {"name"}, modules=modules)
        assert not result["ocrFailed"]
        hits = result["findings"]
        assert all(hit["text"].casefold() == expected.casefold() for hit in hits)
        direct = [hit for hit in hits if not hit.get("reviewOnly")]
        assert bool(direct) or result["nameReviewNeeded"]
        for stage, masks in (("direct", direct), ("reviewed", hits)):
            output = server.media.export_photo(data, json.loads(json.dumps(masks)))
            pixels = np.asarray(server.media.picture(output))
            h, w = pixels.shape[:2]
            for item in masks:
                a, b, c, d = item["box"]
                area = pixels[int(b * h) : int(d * h), int(a * w) : int(c * w)]
                assert area.size and not area.any()
            covered = []
            for x, y, u, v in targets:
                assert 0 <= x < u <= w and 0 <= y < v <= h
                covered.append(not pixels[y:v, x:u].any())
            print(
                filename,
                stage,
                len(masks),
                "warning",
                result["nameReviewNeeded"],
                "regions",
                covered,
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
