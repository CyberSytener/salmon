"""Offline handwritten word recognition for Salmon."""
from functools import lru_cache
import hashlib
from pathlib import Path
from threading import Lock
from resource_dispatch import POOL

import cv2
import numpy as np
from word_hints import hints

ALPHABET = "_абвгдеёжзийклмнопрстуфхцчшщъыьэюяabcdefghijklmnopqrstuvwxyz0123456789-'.@"
HEIGHT, WIDTH = 32, 160
LINE_ALPHABET = ALPHABET + " æøå,/:;()+!?\""
LINE_WIDTH = 640
MODEL = Path(__file__).with_name("reading.onnx")
NO_SHA = "81a191b4667cb6ff2b3131b5b04a12f5cb36aff1b04840c2aac5875c3ce630be"
LINES_SHA = "0d3c07d30bc7f9c9ed264430a2af01c34adabc52557da62b457a8effcd794a96"
LOCATE_SHA = "e5c03fa8238264373a2cc4fac122bb0bf4bdb794fe6d18a1d21a07f8f2477982"
SHA256 = "f44261f3fe066addedb7c11ed4ad480a732f4a1efdeffdb7ff2c7690357216bf"
LOCK = Lock()


def word_pixels(gray, canvas=WIDTH):
    """Normalize crop height and ink contrast. Preserve word proportions up to the width limit."""
    height, width = gray.shape
    w = min(canvas - 4, max(8, round(width * 28 / height)))
    resized = cv2.resize(gray, (w, HEIGHT - 4), interpolation=cv2.INTER_AREA)
    lo, hi = np.partition(resized.ravel(), [resized.size // 25, resized.size * 4 // 5])[
        [resized.size // 25, resized.size * 4 // 5]]
    out = np.zeros((HEIGHT, canvas), dtype=np.uint8)
    ink = (float(hi) - resized.astype(np.float32)) * (255 / max(15, int(hi)-int(lo)))
    out[2:-2, 2:w+2] = np.clip(ink, 0, 255)
    return out


@lru_cache(maxsize=4)
def network(path, digest):
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Модель почерка отсутствует или повреждена.")
    return cv2.dnn.readNetFromONNX(str(path))


def predict(pixels, *, lines=False, suggestions=None, norwegian=False):
    alphabet = LINE_ALPHABET if lines else ALPHABET
    result = []
    for offset in range(0, len(pixels), 32):
        batch = np.asarray(pixels[offset:offset+32], dtype=np.float32)[:, None] / 255
        with LOCK, POOL.slot("model"):
            if lines:
                net = (network(MODEL.with_name("norwegian.onnx"), NO_SHA) if norwegian else
                       network(MODEL.with_name("lines.onnx"), LINES_SHA))
            else:
                net = network(MODEL, SHA256)
            net.setInput(batch)
            logits = net.forward()[:, :, 0, :]
        probs = np.exp(logits - logits.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        for indices, scores in zip(probs.argmax(axis=1), probs.max(axis=1)):
            keep = (indices != 0) & (indices != np.r_[0, indices[:-1]])
            text = "".join(alphabet[i] for i in indices[keep]).strip()
            result.append((text, float(scores[keep].min()) if text else 0.))
        if suggestions is not None and not lines:
            suggestions.extend(hints(probs, [r[0] for r in result[offset:]], alphabet))
    return result


def read_lines(crops, *, norwegian=False):
    return predict([word_pixels(crop,LINE_WIDTH) for crop in crops], lines=True, norwegian=norwegian)


def word_boxes(gray):
    """Group nearby pen strokes into word proposals and suppress long notebook rulings."""
    height, width = gray.shape
    if min(height, width) < 12:
        return []
    threshold = min(33, max(9, int((np.percentile(gray, 85) - np.percentile(gray, 1)) * .35)))
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY_INV, 41, threshold)
    for kernel in [(1, max(27, width//40)), (max(36, height//26), 1)]:
        ruling = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones(kernel, np.uint8))
        ink = cv2.subtract(ink, ruling)
    edges, _ = cv2.findContours(ink, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    rects = [cv2.boundingRect(c) for c in edges if cv2.contourArea(c) >= 5]
    heights = [h for _, _, w, h in rects if max(6, height/230) < h < height*.85 and w > 3]
    if not heights:
        return []
    unit = int(np.percentile(heights, 65))
    a, b = max(1, unit//4), max(1, unit//10)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(ink)
    keep = stats[:, 4] >= .018 * unit**2
    keep[0] = False
    ink = keep[labels].astype(np.uint8) * 255
    grouped = cv2.dilate(ink, np.ones((2*b+1, 2*a+1), np.uint8))
    contours, _ = cv2.findContours(grouped, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if .58*unit < h < 3.7*unit and .28*h < w < 11*h and w > 2*a+4:
            boxes.append((max(x+a-2, 0), max(y+b-2, 0), min(x+w-a+2, width), min(y+h-b+2, height)))
    return sorted(boxes, key=lambda r: (round((r[1]+r[3])/(2*unit)), r[0]))


def locate(gray):
    h, w = gray.shape
    scale = min(1., 1600/max(h, w))
    if min(h,w) < 120 or max(h,w) < 500:
        return word_boxes(gray)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA).astype(np.float32)
    ink = ((cv2.blur(small, (17,17)) - small)/100).clip(-.5, 1.6)
    ink = np.pad(ink, ((0, -len(ink)%16), (0, -ink.shape[1]%16)))
    with LOCK, POOL.slot("model"):
        net = network(MODEL.with_name("locate.onnx"), LOCATE_SHA)
        net.setInput(ink[None, None])
        outputs = net.forward()[0]
    rows, cols = np.where(outputs[0] > .15)
    if not len(rows):
        return []
    values = outputs[0, rows, cols]
    distances = np.exp(outputs[1:, rows, cols].clip(-2, 4.5))
    x0, y0 = cols+.5-distances[0], rows+.5-distances[1]
    x1, y1 = cols+.5+distances[2], rows+.5+distances[3]
    boxes = np.rint(np.stack((x0, y0, x1, y1), axis=1)*4/scale).astype(np.int32)
    boxes = np.clip(boxes, 0, [w, h, w, h])
    boxes[:, 2:] -= boxes[:, :2]
    keep = cv2.dnn.NMSBoxes(boxes.tolist(), values.tolist(), .15, .32, top_k=12000)
    result = []
    for i in keep:
        x, y, width, height = boxes[i].tolist()
        if min(width, height) >= 6:
            result.append((x, y, x+width, y+height))
    return sorted(result, key=lambda rect: (rect[1], rect[0]))


def recognize(image, selection=None, *, line=False):
    import media

    aligned = None if selection else media.flatten_sheet(image) or media.deskew_text(image)
    sheet, matrix = aligned if aligned else (image, None)
    gray = np.asarray(sheet.convert("L"))
    w, h = sheet.size
    if selection:
        bounds = np.rint(np.array(selection) * [w, h, w, h]).astype(int)
        if min(bounds[2:] - bounds[:2]) < 6:
            raise ValueError("Выделите слово крупнее.")
        boxes = [bounds]
    else:
        boxes = locate(gray)
    crops = [gray[y:v, x:u] for x, y, u, v in boxes[:400]]
    suggestions = [] if not selection else None
    readings = (read_lines(crops) if line and selection else
                predict([word_pixels(c) for c in crops], suggestions=suggestions))
    results = []
    for index, ((x, y, u, v), (text, score)) in enumerate(zip(boxes, readings)):
        pad = 0 if selection else max(2, int((v-y)*.1))
        box = [max(0., (x-pad)/w), max(0., (y-pad)/h), min(1., (u+pad)/w), min(1., (v+pad)/h)]
        if matrix is not None:
            box, _ = media.project_box(box, sheet.size, image.size, matrix)
        if box[0] < box[2] and box[1] < box[3]:
            results.append(dict(box=box, text=text, uncertain=score < .90))
            if suggestions and suggestions[index]:
                results[-1]["suggestion"] = suggestions[index]
    return {"words": results, "truncated": len(boxes) > 400}
