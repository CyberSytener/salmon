"""Count Cyrillic words seen across multiple training pages."""
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

import numpy as np


def build(source, target):
    pages = defaultdict(set)
    with np.load(source/"RU/train.npz") as data:
        for word, page in zip(data["y"].tolist(), data["pages"].tolist()):
            if re.fullmatch("[а-яё]{4,20}",word):
                pages[word].add(page)
    counts = {w:len(p) for w,p in sorted(pages.items()) if len(p)>=4}
    target.write_text(json.dumps(counts,ensure_ascii=False,indent=1),encoding="utf-8")
    print(len(counts),"frequent words")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
