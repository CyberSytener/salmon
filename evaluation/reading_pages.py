"""Score full-page word proposals by position AND transcript against original page annotations."""
import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
import handwriting
import media


def evaluate(folder, split="test", limit=0):
    data = json.loads((folder / f"annotations_{split}.json").read_bytes())
    groups = defaultdict(list)
    for ann in data["annotations"]:
        if ann["category_id"] != 0:
            continue
        word = (ann["attributes"].get("translation") or "").lower().strip(' .,!?:;()[]«»"')
        if not 1 <= len(word) <= 18 or not all(c in handwriting.ALPHABET[1:] for c in word):
            continue
        xy = np.array(ann["segmentation"][0]).reshape(-1, 2)
        groups[ann["image_id"]].append((word, np.r_[xy.min(0), xy.max(0)]))
    total = proposed = localized = correct = truncated = 0
    suggested = fixed = spoiled = 0
    pages = data["images"][:limit or None]
    with ZipFile(folder / "images.zip") as archive:
        for entry in pages:
            image = Image.open(io.BytesIO(archive.read("images/" + entry["file_name"])))
            size = np.tile(image.size, 2)
            image.thumbnail((2600, 2600))
            result = handwriting.recognize(image)
            truncated += int(result["truncated"])
            gold = groups[entry["id"]]
            predictions = result["words"]
            proposed += len(predictions)
            total += len(gold)
            if not predictions or not gold:
                continue
            a = np.array([box/size for _, box in gold])[:, None, :]
            b = np.array([p["box"] for p in predictions])[None, :, :]
            common = np.maximum(0, np.minimum(a[:,:,2:], b[:,:,2:]) - np.maximum(a[:,:,:2], b[:,:,:2])).prod(axis=2)
            area = lambda z: (z[:,:,2:]-z[:,:,:2]).prod(axis=2)
            overlap = common / (area(a) + area(b) - common)
            matched, used = set(), set()
            for i, j in sorted(zip(*np.where(overlap >= .5)), key=lambda pair: -overlap[pair]):
                if i in matched or j in used:
                    continue
                matched.add(i)
                used.add(j)
                localized += 1
                correct += int(gold[i][0] == predictions[j]["text"])
                if predictions[j].get("suggestion"):
                    suggested += 1
                    fixed += int(gold[i][0] == predictions[j]["suggestion"])
                    spoiled += int(gold[i][0] == predictions[j]["text"])
    return dict(pages=len(pages), words=total, proposed=proposed, localized=localized,
                exactAndLocalized=correct, truncatedPages=truncated, suggestedOnMatched=suggested,
                fixed=fixed, spoiled=spoiled, ifAccepted=correct+fixed-spoiled)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--output", type=Path)
    p.add_argument("--split", choices=["val", "test"], default="test")
    args = p.parse_args()
    report = {}
    for language in ("EN", "RU"):
        report[language] = evaluate(args.root / language, args.split, args.limit)
        print(language, report[language], flush=True)
    (args.output or args.root/f"pages-{args.split}-{args.limit}.json").write_text(json.dumps(report, indent=2))
