"""Offline evaluation of known names on XFUND. No raw text in reports."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from phrase_index import compile_dictionaries

# Document index -> manually selected two-word answer IDs, before OCR.
FIELDS = {
    "it": {
        1: [71],
        4: [284],
        5: [42, 51],
        6: [132],
        7: [108, 539],
        8: [46, 83, 104],
        9: [88, 114, 179, 251],
        10: [852],
        11: [509],
        12: [68, 74, 86],
        13: [84, 93],
        14: [115, 500],
        15: [33, 84],
        16: [373],
        18: [26, 53],
        19: [50],
        20: [92],
        22: [208, 343],
        23: [62, 220],
        24: [86, 254, 299],
        26: [24, 47, 180, 240, 283],
        27: [81, 186],
        28: [125, 742],
        29: [370, 762],
        31: [28],
        32: [58, 75, 892, 987],
        33: [459],
        35: [21],
        36: [494, 804],
        37: [362],
        38: [23],
        39: [67],
        40: [35],
        42: [30, 104],
        43: [39],
        46: [36],
        47: [95],
        48: [581],
    },
    "de": {
        0: [48],
        1: [44],
        2: [67],
        6: [29, 125],
        7: [17, 65, 90, 111, 134, 159, 180],
        8: [88],
        10: [46],
        11: [11],
        12: [68, 184, 196],
        13: [22],
        14: [35, 188],
        16: [121, 187],
        17: [17, 235],
        19: [81],
        23: [11],
        24: [55],
        25: [250],
        26: [17],
        27: [214],
        28: [32, 149],
        29: [8],
        30: [97],
        31: [10],
        32: [121, 187],
        33: [20],
        34: [416, 421],
        36: [228, 250],
        37: [207, 300],
        42: [79],
        43: [35, 114, 121, 131, 375],
        44: [7, 62, 65, 76],
        45: [29],
        47: [149],
    },
}
DIGESTS = {
    "it": (
        "3A3D505790607B7CF3E2C581C29BA317ABEC9A4059F04F378CBB8C3FBA47BB7A",
        "4E2232D9ABB562BBD2B394CF8A2932CEDA20F7402EEB61A7EF65859BBEAD9D16",
    ),
    "de": (
        "C51F7B1DE2622EC404AC46A457BCF3DAD57894DF45962B3A2B23608A66C9F230",
        "13DD9929BF6854A4C6A97889C277358B803609043A1E35335A8E2A1AC3F3ECCC",
    ),
}


def cases(folder, lang):
    paths = [folder / f"{lang}.val.{suffix}" for suffix in ("json", "zip")]
    for path, digest in zip(paths, DIGESTS[lang]):
        if sha256(path.read_bytes()).hexdigest().upper() != digest:
            raise ValueError(f"Unexpected dataset file: {path.name}")
    docs = json.loads(paths[0].read_bytes())["documents"]
    pages = {}
    for i, ids in FIELDS[lang].items():
        doc = docs[i]
        by_id = {e["id"]: e for e in doc["document"]}
        entries = [by_id[k] for k in ids]
        assert all(
            e["label"] == "answer" and len(e["text"].split()) == 2 and e["words"]
            for e in entries
        )
        pages[i] = (doc["img"], entries)
    return paths[1], pages


def covers_center(item, entry, w, h):
    x, y, u, v = entry["box"]
    a, b, c, d = item["box"]
    return a < (x + u) / (2 * w) < c and b < (y + v) / (2 * h) < d


def coverage(data, entries, masks):
    source = np.asarray(server.media.picture(data).convert("L"))
    exported = server.media.export_photo(data, json.loads(json.dumps(masks)))
    pixels = np.asarray(server.media.picture(exported))
    h, w = source.shape
    assert pixels.shape == (h, w, 3)
    # Require actual mask coverage even for originally black pixels.
    footprint = np.full((h, w, 3), 255, np.uint8)
    server.media.apply_masks(
        footprint, server.media.checked_masks(json.loads(json.dumps(masks)))
    )
    covered = set()
    for entry in entries:
        for word in entry["words"]:
            x, y, u, v = word["box"]
            assert 0 <= x < u <= w and 0 <= y < v <= h
            ink = source[y:v, x:u] < 145
            if (
                not ink.any()
                or pixels[y:v, x:u][ink].any()
                or footprint[y:v, x:u][ink].any()
            ):
                break
        else:
            covered.add(entry["id"])
    return covered


def evaluate(data, info, entries, modules, use_model=False):
    w, h = info["width"], info["height"]
    assert server.media.picture(data).size == (w, h)
    result = server.scan_photo(data, use_model, {"name"}, modules=modules)
    stats = Counter(pages=1, fields=len(entries), failed=int(result["ocrFailed"]))
    if use_model:
        stats["model_" + result["model"]] += 1
    direct = []
    accepted = []
    for hit in result["findings"]:
        if not hit.get("reviewOnly"):
            direct.append(hit)
            continue
        matches = [e["text"].casefold() for e in entries if covers_center(hit, e, w, h)]
        if matches == [hit.get("suggestion", hit["text"]).casefold()]:
            accepted.append(hit)
        else:
            stats["unverified"] += 1
    before = coverage(data, entries, direct)
    regular = [hit for hit in accepted if not hit.get("formRetry")]
    baseline = coverage(data, entries, direct + regular) if regular else before
    stats["without_cleaning"] = len(baseline)
    after = (
        coverage(data, entries, direct + accepted)
        if len(accepted) > len(regular)
        else baseline
    )
    assert baseline <= after
    assert before <= after
    stats.update(direct=len(before), reviewed=len(after), confirmed=len(accepted))
    for entry in entries:
        if entry["id"] not in after:
            center = any(covers_center(hit, entry, w, h) for hit in direct + accepted)
            stats["partial" if center else "missed"] += 1
    return stats


def controls(folder, lang, archive, pages, names):
    """Use remaining pages and exclude even names embedded in annotated URLs."""
    docs = json.loads((folder / f"{lang}.val.json").read_bytes())["documents"]
    total = Counter()

    def compact(value):
        return "".join(ch for ch in value.casefold() if ch.isalnum())

    for i, doc in enumerate(docs):
        if i in pages:
            continue
        annotated = compact(" ".join(e["text"] for e in doc["document"]))
        absent = [name for name in names if compact(name) not in annotated]
        assert absent
        modules = compile_dictionaries(
            {"name": dict(terms=absent, exceptions=[])},
            server.TEXT_CATEGORIES,
            review_names=True,
        )
        data = archive.read(doc["img"]["fname"])
        result = server.scan_photo(data, False, {"name"}, modules=modules)
        hits = result["findings"]
        stats = Counter(
            pages=1,
            terms=len(absent),
            failed=int(result["ocrFailed"]),
            direct=sum(not h.get("reviewOnly") for h in hits),
            suggestions=sum(bool(h.get("reviewOnly")) for h in hits),
            form_retry=sum(bool(h.get("formRetry")) for h in hits),
        )
        print(lang, i, dict(stats), flush=True)
        total.update(stats)
    print("CONTROL", lang, dict(total))


def run(folder, lang, control=False, hard=False):
    path, pages = cases(folder, lang)
    names = sorted({e["text"] for _, entries in pages.values() for e in entries})
    modules = compile_dictionaries(
        {"name": dict(terms=names, exceptions=[])},
        server.TEXT_CATEGORIES,
        review_names=True,
    )
    total = Counter()
    with ZipFile(path) as archive:
        if control:
            return controls(folder, lang, archive, pages, names)
        for i, (info, entries) in pages.items():
            if hard and i not in (7, 8, 12, 37, 44):
                continue
            stats = evaluate(
                archive.read(info["fname"]), info, entries, modules, use_model=hard
            )
            print(lang, i, dict(stats), flush=True)
            total.update(stats)
    print("TOTAL", lang, len(names), dict(total))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("lang", choices=FIELDS)
    parser.add_argument(
        "--controls",
        action="store_true",
        help="Check names absent from annotations on remaining pages",
    )
    parser.add_argument(
        "--hard-model",
        action="store_true",
        help="Recheck five difficult German pages using an authenticated local Salmon model",
    )
    args = parser.parse_args()
    if args.hard_model and (
        args.lang != "de" or args.controls or not server.model_available()
    ):
        parser.error("Use --hard-model only with de and a running local model")
    run(args.folder, args.lang, args.controls, args.hard_model)
