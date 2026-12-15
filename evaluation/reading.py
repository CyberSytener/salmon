"""Evaluate the shipped ONNX on held-out annotated words and deterministic noisy variants."""
from pathlib import Path
import json
import sys
from time import perf_counter

import cv2
import numpy as np
from rapidfuzz.distance import Levenshtein

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
import handwriting

cv2.setNumThreads(4)


def stress(crop, rng):
    angle = rng.choice([-8, -5, 5, 8])
    width = max(8, int(np.where(crop.max(0)>0)[0].max(initial=0)) + 1)
    center = (width/2, 16)
    rot = cv2.getRotationMatrix2D(center, float(angle), .87)
    tilted = cv2.warpAffine(crop, rot, (160, 32))
    faded = 218 - tilted * .26 + rng.normal(0, 4, tilted.shape)
    image = cv2.GaussianBlur(np.uint8(np.clip(faded, 0, 255)), (3, 3), .6)
    return handwriting.word_pixels(image[:, :width])


def measure(x, labels):
    start = perf_counter()
    results = handwriting.predict(x)
    errors = exact = kept = correct_kept = 0
    for label, (word, score) in zip(labels, results):
        errors += Levenshtein.distance(word, label)
        exact += int(word == label)
        if score >= .90:
            kept += 1
            correct_kept += int(word == label)
    return dict(words=len(labels), exact=exact, charErrors=errors, characters=sum(map(len, labels)),
                exactRate=round(exact/len(labels), 5), cer=round(errors/sum(map(len, labels)), 5),
                highScore=kept, highScoreCorrect=correct_kept, seconds=round(perf_counter()-start, 2))


if __name__ == "__main__":
    root = Path(sys.argv[1])
    rng = np.random.default_rng(2213)
    report = {}
    for lang in ("RU", "EN"):
        folder = root / lang
        with np.load(folder / "test.npz") as test, np.load(folder / "train.npz") as train, np.load(folder / "val.npz") as val:
            test_pages = set(test["pages"])
            assert not test_pages & (set(train["pages"]) | set(val["pages"]))
            x, y = test["x"], test["y"].tolist()
            report[lang] = {"pages": len(test_pages), "original": measure(x, y)}
            noisy = [stress(crop, rng) for crop in x]
            report[lang]["stress"] = measure(noisy, y)
            print(lang, report[lang], flush=True)
            (root/"reading-test.json").write_text(json.dumps(report, indent=2))
