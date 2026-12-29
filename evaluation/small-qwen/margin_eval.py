"""Fit and validate photo mask margins using disjoint XFUND pages and names."""

from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import json
import argparse
import math
from collections import Counter
from itertools import product
from unittest.mock import patch
import numpy as np
from xfund_names import (
    server,
    compile_dictionaries,
    covers_center,
    coverage,
    cases,
    controls,
)

TRAIN = {
    1: [15, 99, 105, 690],
    3: [308, 411],
    4: [47, 187],
    5: [148, 387],
    6: [78, 102],
    11: [102, 173],
    18: [217, 231, 238, 245, 252, 294],
    20: [114, 453],
    22: [107, 241, 254],
    27: [186, 360],
    28: [33, 71],
    29: [326, 402],
    30: [6, 69],
    31: [18, 50],
    36: [34, 346],
    41: [585, 775, 784],
    45: [37, 122, 155, 345],
    51: [34, 43, 68, 101, 154, 217, 280, 289, 314, 347, 399, 462],
    53: [747, 765],
    57: [38, 268],
    60: [10, 393],
    64: [67, 376],
    65: [131, 560],
    68: [60, 154],
    72: [84, 339],
    75: [146, 505],
    79: [29, 161, 377],
    81: [212, 517],
    82: [387, 476, 578],
    84: [142, 493],
    85: [242, 363, 410, 422, 439],
    87: [159, 320, 596, 709],
    94: [55, 154],
    102: [94, 129],
    104: [381, 411, 468],
    123: [227, 233],
    127: [91, 116],
    129: [182, 253],
    133: [177, 224, 249, 687, 768],
    135: [32, 112],
    137: [34, 488],
    143: [26, 63, 122, 131],
    146: [59, 348],
    148: [257, 284, 946],
}
TEST = {
    0: [937],
    2: [53, 63, 75, 446],
    3: [10],
    5: [99, 108, 117, 433],
    6: [105],
    7: [59, 178, 207],
    8: [31],
    11: [407],
    12: [374, 384],
    15: [61, 73],
    20: [80],
    21: [114, 126, 303],
    22: [238, 545],
    23: [64, 70, 152, 158, 260],
    25: [317, 362, 426],
    26: [24],
    27: [427, 430, 446, 463, 485, 722, 858],
    28: [237, 256, 264, 285],
    30: [49, 83],
    32: [24],
    38: [213],
    40: [1000, 1003],
    41: [387],
    42: [43, 150, 181, 217],
    43: [334, 339, 344, 349, 354],
    44: [357, 365, 374, 382],
    45: [42],
}
SPANISH = {
    0: [18],
    1: [403, 470, 473],
    2: [45, 190],
    3: [45],
    5: [130],
    7: [157],
    8: [218, 306, 632, 675, 712],
    12: [132],
    13: [95, 106],
    18: [482],
    19: [110],
    20: [110, 115],
    21: [13, 272],
    23: [72, 148, 173],
    26: [931],
    28: [147],
    30: [60, 245, 258],
    33: [166],
    34: [145],
    35: [79],
    36: [215],
    38: [105, 167],
    40: [97, 117],
    41: [102],
    42: [122],
    43: [30, 205],
    44: [137],
    45: [34],
    47: [99, 255],
    48: [99, 125],
    49: [147],
}
DIGESTS = {
    "es.val": (
        "780acc900d7996210819ed4a205b32f64bc0e4ee3d1088de0e8e67fa7fe4139d",
        "8c0994e9132396d80175da9261dba5c3cb4f8083139b92c02bd30b4e5401aa0c",
    ),
    "it.train": (
        "a5513300f86719b458b429f036ed8c4f6a8f714dbebdf2e4d6af586466ba0a81",
        "8a721084c1d265974fbfc8f32d72fec15ed84db4799b3efbd0a95c4380fed6dc",
    ),
    "pt.val": (
        "10fd07ef1d9f66b0d72e55cb329a0172eee408d62e6f1dd271e1ff1a95a06c7b",
        "4c50146dfa75afa3dcacf4c850fb54359bf28e221ffb779eb4957c4d226535f6",
    ),
}


def load(folder, key, selection):
    paths = [folder / f"{key}.{ext}" for ext in ("json", "zip")]
    for path, digest in zip(paths, DIGESTS[key]):
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(path.name)
    docs = json.loads(paths[0].read_bytes())["documents"]
    pages = {}
    for i, ids in selection.items():
        doc = docs[i]
        fields = {e["id"]: e for e in doc["document"]}
        entries = [fields[k] for k in ids]
        assert all(e["words"] and e["label"] == "answer" for e in entries)
        pages[i] = (doc["img"], entries)
    return paths[1], pages


def split(folder):
    train = load(folder, "it.train", TRAIN)
    test = load(folder, "pt.val", TEST)
    held = [test, cases(folder, "it"), cases(folder, "de")]

    def name(e):
        return tuple(sorted(e["text"].casefold().split()))

    reserved = {name(e) for _, pages in held for _, ee in pages.values() for e in ee}
    hashes = set()
    for path, _ in held:
        with ZipFile(path) as z:
            hashes.update(
                sha256(z.read(n)).digest() for n in z.namelist() if n.endswith(".jpg")
            )
    unique = {}
    with ZipFile(train[0]) as z:
        for i, (info, entries) in train[1].items():
            digest = sha256(z.read(info["fname"])).digest()
            if digest in hashes:
                continue
            hashes.add(digest)
            entries = [e for e in entries if name(e) not in reserved]
            if entries:
                unique[i] = (info, entries)
    return (train[0], unique), test


def dictionary(pages):
    terms = sorted({e["text"] for _, entries in pages.values() for e in entries})
    return compile_dictionaries(
        {"name": dict(terms=terms, exceptions=[])},
        server.TEXT_CATEGORIES,
        review_names=True,
    )


def predict(data, info, entries, modules, extended=False):
    from contextlib import ExitStack

    with ExitStack() as stack:
        stack.enter_context(patch.object(server, "PHOTO_EDGE_THRESHOLD", 0))
        if not extended:
            stack.enter_context(
                patch.object(
                    server.phrase_index.NameVariants, "form_variants", return_value=()
                )
            )
        result = server.scan_photo(data, False, {"name"}, modules=modules)
    if result["ocrFailed"]:
        raise RuntimeError("OCR failed")
    masks = []
    rejected = 0
    for hit in result["findings"]:
        if hit.get("reviewOnly"):
            names = [
                e["text"].casefold()
                for e in entries
                if covers_center(hit, e, info["width"], info["height"])
            ]
            if names != [hit.get("suggestion", hit["text"]).casefold()]:
                rejected += 1
                continue
        masks.append(
            {
                k: hit[k]
                for k in (
                    "box",
                    "polygon",
                    "effect",
                    "reviewOnly",
                    "formRetry",
                    "suggestion",
                )
                if k in hit
            }
        )
    for m in masks:
        if m.pop("suggestion", None) and m.get("formRetry"):
            m["extraVariant"] = True
    return masks, rejected


def adjust(masks, gray, pair):
    def expand(box):
        if not isinstance(pair, tuple):
            return server.photo_name_box(box, gray, pair)
        h, w = gray.shape
        a, b, c, d = box
        if d - b > 0.04 or c - a > 0.5:
            return box
        height = (d - b) * h / w
        return max(0, a - height * pair[0]), b, min(1, c + height * pair[1]), d

    return [(m if m.get("polygon") else dict(m, box=expand(m["box"]))) for m in masks]


def rectangles(masks, w, h):
    for m in masks:
        a, b, c, d = m["box"]
        yield math.floor(a * w), math.floor(b * h), math.ceil(c * w), math.ceil(d * h)


def points(gray, word):
    x, y, u, v = word["box"]
    ys, xs = np.where(gray[y:v, x:u] < 145)
    return xs + x, ys + y


def outside(x, y, boxes):
    missing = np.ones(len(x), dtype=bool)
    for a, b, c, d in boxes:
        missing &= (x < a) | (x >= c) | (y < b) | (y >= d)
    return missing


def training_stats(gray, entries, doc, masks, grid):
    # Static masks with a projective transform do not participate in fitting.
    h, w = gray.shape
    masks = [m for m in masks if not m.get("polygon")]
    base = list(rectangles(masks, w, h))
    limit = list(rectangles(adjust(masks, gray, (0.35, 0.35)), w, h))
    targets = {e["id"] for e in entries}
    goals = []
    other = []
    for e in doc["document"]:
        if e["id"] in targets:
            words = [points(gray, word) for word in e["words"]]
            if all(len(x) for x, _ in words):
                goals.append(tuple(np.concatenate(axis) for axis in zip(*words)))
        else:
            for word in e["words"]:
                x, y, u, v = word["box"]
                if not any(a < u and c > x and b < v and d > y for a, b, c, d in limit):
                    continue
                xx, yy = points(gray, word)
                added = outside(xx, yy, base) & ~outside(xx, yy, limit)
                if added.any():
                    other.append((xx[added], yy[added]))
    for pair, stats in grid.items():
        boxes = list(rectangles(adjust(masks, gray, pair), w, h))
        stats["covered"] += sum(not outside(x, y, boxes).any() for x, y in goals)
        stats["other_words"] += sum(not outside(x, y, boxes).all() for x, y in other)


def fit(folder, train):
    path, pages = train
    docs = json.loads((folder / "it.train.json").read_bytes())["documents"]
    modules = dictionary(pages)
    adaptive = {k: Counter() for k in (0, 0.08, 0.10, 0.15, 0.20, 0.25, 0.30)}
    grid = {p: Counter() for p in product([i / 20 for i in range(7)], repeat=2)}
    with ZipFile(path) as archive:
        for i, (info, entries) in pages.items():
            data = archive.read(info["fname"])
            masks, _ = predict(data, info, entries, modules)
            gray = np.asarray(server.media.picture(data).convert("L"))
            training_stats(gray, entries, docs[i], masks, grid)
            training_stats(gray, entries, docs[i], masks, adaptive)

    # One extra neighbouring word costs one fully recovered field. Prefer smaller margins on ties.
    def score(pair):
        stats = grid[pair]
        return (
            stats["covered"] - stats["other_words"],
            -stats["other_words"],
            -sum(pair),
        )

    best = max(grid, key=score)
    print(
        "fit",
        len(pages),
        sum(len(es) for _, es in pages.values()),
        "baseline",
        dict(grid[(0, 0)]),
        "chosen",
        best,
        dict(grid[best]),
        "max",
        dict(grid[(0.3, 0.3)]),
    )
    best_edge = max(
        adaptive,
        key=lambda k: (
            adaptive[k]["covered"] - adaptive[k]["other_words"],
            -adaptive[k]["other_words"],
            k == 0,
            k,
        ),
    )
    print("edge", best_edge, adaptive)
    return best_edge


def check_pair(data, info, entries, doc, masks, pair):
    w, h = info["width"], info["height"]
    gray = np.asarray(server.media.picture(data).convert("L"))
    expanded = adjust(masks, gray, pair)
    before = coverage(data, entries, masks)
    after = coverage(data, entries, expanded) if expanded != masks else before
    assert before <= after
    stats = Counter(fields=len(entries), pages=1, before=len(before), after=len(after))
    for e in entries:
        if e["id"] not in after:
            centered = any(covers_center(m, e, w, h) for m in expanded)
            stats["partial" if centered else "missed"] += 1
    grid = {pair: Counter()}
    training_stats(gray, entries, doc, masks, grid)
    stats["other_words"] = grid[pair]["other_words"]
    return stats


def evaluate(folder, test, pair, extended=False):
    path, pages = test
    docs = json.loads(path.with_suffix(".json").read_bytes())["documents"]
    modules = dictionary(pages)
    total = Counter()
    with ZipFile(path) as archive:
        for i, (info, entries) in pages.items():
            data = archive.read(info["fname"])
            masks, rejected = predict(data, info, entries, modules, extended)
            stats = check_pair(data, info, entries, docs[i], masks, pair)
            if extended:
                old = [m for m in masks if not m.get("extraVariant")]
                stats["original"] = (
                    len(coverage(data, entries, old))
                    if len(old) != len(masks)
                    else stats["before"]
                )
                stats["new_suggestions"] = len(masks) - len(old)
            stats["unverified"] = rejected
            total.update(stats)
            print(i, dict(stats), flush=True)
    print("TOTAL", dict(total))


def hybrid(folder):
    """Post-hoc selection of Spanish forms with incomplete coverage."""
    from xfund_names import evaluate as score_page

    if not server.model_available():
        raise RuntimeError("Authenticated local Salmon model required")
    path, pages = load(folder, "es.val", SPANISH)
    modules = dictionary(pages)
    total = Counter()
    with ZipFile(path) as archive:
        for i in [0, 3, 5, 7, 8, 12, 19, 20, 30, 35, 40, 42]:
            info, entries = pages[i]
            stats = score_page(
                archive.read(info["fname"]), info, entries, modules, use_model=True
            )
            print(i, dict(stats), flush=True)
            total.update(stats)
    print("HYBRID", dict(total))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "mode", choices=["fit", "test", "spanish", "control-pt", "control-es", "hybrid"]
    )
    args = parser.parse_args()
    train, test = split(args.folder)
    if args.mode == "hybrid":
        hybrid(args.folder)
    elif args.mode.startswith("control-"):
        lang = args.mode.split("-")[1]
        path, pages = test if lang == "pt" else load(args.folder, "es.val", SPANISH)
        names = sorted({e["text"] for _, entries in pages.values() for e in entries})
        with ZipFile(path) as archive:
            controls(args.folder, lang, archive, pages, names)
    elif args.mode == "spanish":
        es = load(args.folder, "es.val", SPANISH)

        def keys(pages):
            return {
                tuple(sorted(e["text"].casefold().split()))
                for _, entries in pages.values()
                for e in entries
            }

        assert not keys(train[1]) & keys(es[1])
        with ZipFile(train[0]) as tr, ZipFile(es[0]) as va:
            hashes = {
                sha256(tr.read(d["fname"])).digest() for d, _ in train[1].values()
            }
            assert not any(
                sha256(va.read(d["fname"])).digest() in hashes
                for d, _ in es[1].values()
            )
        evaluate(args.folder, es, server.PHOTO_EDGE_THRESHOLD, True)
    elif args.mode == "fit":
        fit(args.folder, train)
    else:
        evaluate(args.folder, test, server.PHOTO_EDGE_THRESHOLD)
