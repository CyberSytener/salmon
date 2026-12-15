"""Make word arrays from annotated page polygons, preserving upstream train/val/test."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
from handwriting import ALPHABET, word_pixels

cv2.setNumThreads(1)


def prepare(root, lang, split):
    directory = root / lang
    data = json.loads((directory / f"annotations_{split}.json").read_bytes())
    labels = defaultdict(list)
    for entry in data["annotations"]:
        if entry["category_id"] != 0:
            continue
        label = (entry["attributes"].get("translation") or "").lower().strip(" .,!?:;()[]«»\"")
        if not label or len(label) > 18 or not all(ch in ALPHABET[1:] for ch in label):
            continue
        labels[entry["image_id"]].append((entry["segmentation"][0], label))
    del data["annotations"]
    with ZipFile(directory / "images.zip") as z:
        def crops(image):
            raw = z.read("images/" + image["file_name"])
            gray = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION)
            if gray.shape != (image["height"], image["width"]):
                raise ValueError((gray.shape, image["height"], image["width"]))
            words = []
            for polygon, label in labels[image["id"]]:
                x, y, w, h = cv2.boundingRect(np.asarray(polygon, np.float32).reshape(-1, 2))
                crop = gray[max(0, y):y+h, max(0, x):x+w]
                if min(crop.shape) >= 8:
                    words.append((word_pixels(crop), label, image["file_name"]))
            return words
        with ThreadPoolExecutor(6) as pool:
            samples = [s for page in pool.map(crops, data["images"]) for s in page]
    x, y, pages = zip(*samples)
    np.savez(directory / split, x=np.stack(x), y=np.array(y), pages=np.array(pages))
    print(lang, split, len(set(pages)), len(y), flush=True)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    for lang in ("EN", "RU"):
        for split in ("val", "test", "train"):
            if not (root / lang / (split + ".npz")).exists():
                prepare(root, lang, split)
