"""Build word localization patches using the original training annotations only."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import cv2
import numpy as np
cv2.setNumThreads(1)


def patches(folder, language):
    data = json.loads((folder/"annotations_train.json").read_bytes())
    groups = defaultdict(list)
    for row in data["annotations"]:
        if row["category_id"] == 0:
            xy = np.array(row["segmentation"][0]).reshape(-1, 2)
            groups[row["image_id"]].append([*xy.min(0), *xy.max(0)])
    del data["annotations"]
    with ZipFile(folder/"images.zip") as z:
        def page(item):
            rects = np.float32(groups[item["id"]])
            if not len(rects):
                return []
            rng = np.random.default_rng(95431 + item["id"])
            gray = cv2.imdecode(np.frombuffer(z.read("images/"+item["file_name"]), np.uint8),
                                cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION)
            scale = 1600 / max(gray.shape)
            img = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            rects *= scale
            result = []
            for _ in range(16 if language=="EN" else 5):
                side = int(rng.uniform(210, 475))
                cx, cy = rects[rng.integers(len(rects))].reshape(2, 2).mean(0)
                x, y = np.maximum(0, np.minimum([img.shape[1]-side, img.shape[0]-side],
                                  [cx, cy] - side*rng.uniform(.2, .8, 2))).astype(int)
                crop = cv2.resize(img[y:y+side, x:x+side], (320, 320))
                boxes = (rects - [x, y, x, y])*80/side
                target = np.zeros((5, 80, 80), dtype=np.float32)
                for x0, y0, x1, y1 in boxes:
                    w, h = x1-x0, y1-y0
                    if min(w,h)<1.2 or max(w,h)>82 or x1<=0 or y1<=0 or x0>=80 or y0>=80:
                        continue
                    left, top = max(0, round(x0+.27*w)), max(0, round(y0+.27*h))
                    right, bottom = min(80, round(x1-.27*w)), min(80, round(y1-.27*h))
                    if right <= left or bottom <= top:
                        continue
                    mx = np.arange(left, right)+.5
                    my = np.arange(top, bottom)[:,None]+.5
                    t = target[:, top:bottom, left:right]
                    t[0] = 1
                    t[1], t[2], t[3], t[4] = mx-x0, my-y0, x1-mx, y1-my
                result.append((crop, np.uint8(np.clip(target*4, 0, 255))))
            return result
        with ThreadPoolExecutor(5) as pool:
            for batch in pool.map(page, data["images"]):
                yield from batch


if __name__ == "__main__":
    root = Path(sys.argv[1])
    with (root/"loc-images.bin").open("wb") as f, (root/"loc-targets.bin").open("wb") as g:
        for lang in ["EN", "RU"]:
            count = 0
            for im, target in patches(root/lang, lang):
                f.write(im.tobytes())
                g.write(target.tobytes())
                count += 1
            print(lang, count, flush=True)
