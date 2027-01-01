"""Local object detection and redacted media exports."""

import io
from hashlib import sha256
from resource_dispatch import POOL
import json
import math
import os
import subprocess
from bisect import bisect_right
from contextlib import contextmanager
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


from portable_layout import APP, PORTABLE

WORK = (APP.parent / "resources" if PORTABLE else Path(os.environ.get("REDACTOR_RESOURCES", APP / "../../work"))).resolve()
FFMPEG = WORK / "ffmpeg" / "ffmpeg.exe"
FFPROBE = WORK / "ffmpeg" / "ffprobe.exe"
MODEL_DIR = WORK / "media-models"
VIDEO_LIMIT = 80 * 1024 * 1024
VIDEO_SECONDS = 60
DETECTION_FPS = 6
VIDEO_DETECTION_FRAMES = VIDEO_SECONDS * DETECTION_FPS
LABELS = {"face": "Лицо", "plate": "Автомобильный номер"}
OBJECT_CATEGORIES = frozenset(LABELS)
DETECT_LOCK = Lock()
MEDIA_JOB = Lock()
WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
cv2.setNumThreads(4)


def picture(data):
    try:
        with Image.open(io.BytesIO(data)) as original:
            if original.format not in {"JPEG", "PNG"}:
                raise ValueError("Выберите фото JPG или PNG.")
            if not 1 <= original.width * original.height <= 24_000_000:
                raise ValueError("Допустимо фото до 24 мегапикселей.")
            image = ImageOps.exif_transpose(original).convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Не удалось прочитать фото.") from error
    background = Image.new("RGB", image.size, "white")
    background.paste(image, mask=image.getchannel("A"))
    return background


def as_png(image):
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def deskew_text(image):
    """Return an aligned OCR image and its transform back to the source, if text is tilted."""
    preview = image.convert("L")
    preview.thumbnail((900, 900))
    gray = np.asarray(preview)
    _, foreground = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(foreground)
    height, width = gray.shape
    # Ignore page borders and illustrations. Measure alignment using glyph-sized components.
    sizes = stats[1:]
    glyphs = ((sizes[:, 2] >= 2) & (sizes[:, 2] <= width / 15)
              & (sizes[:, 3] >= 4) & (sizes[:, 3] <= height / 10)
              & (sizes[:, 4] >= 8))
    if np.count_nonzero(glyphs) < 16:
        return None
    text = np.r_[False, glyphs][labels].astype(np.float32)
    center = (width / 2, height / 2)

    def score(angle):
        matrix = cv2.getRotationMatrix2D(center, angle, 1)
        rotated = cv2.warpAffine(text, matrix, (width, height))
        bands = np.diff(rotated.sum(axis=1))
        return float(bands @ bands)

    angle = max(range(-14, 15, 2), key=score)
    angle = max((angle + offset for offset in (-1, -0.5, 0, 0.5, 1)), key=score)
    if abs(angle) < 1.5 or score(angle) < 1.3 * score(0):
        return None

    width, height = image.size
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    aligned_width = math.ceil(width * cos + height * sin)
    aligned_height = math.ceil(width * sin + height * cos)
    matrix[:, 2] += ((aligned_width - width) / 2, (aligned_height - height) / 2)
    # Continue the paper tone at the border so low-contrast text survives OCR binarization.
    aligned = cv2.warpAffine(np.asarray(image.convert("L")), matrix, (aligned_width, aligned_height),
                             borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(aligned), cv2.invertAffineTransform(matrix)


def email_after_colon(image, box, fraction):
    width, height = image.size
    x0, y0, x1, y1 = np.array(box) * (width, height, width, height)
    left, top, right, bottom = math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)
    crop = np.asarray(image)[top:bottom, left:right]
    if not crop.size:
        return None
    _, ink = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    _, _, stats, centers = cv2.connectedComponentsWithStats(ink)
    text_height, text_width = crop.shape
    estimated = fraction * text_width
    dots = [(x, y, row[0] + row[2]) for row, (x, y) in zip(stats[1:], centers[1:])
            if max(row[2], row[3]) <= text_height * 0.24
            and row[4] >= 3 and abs(x - estimated) <= text_height * 0.8]
    pairs = [(abs((x + next_x) / 2 - estimated), max(end, next_end))
             for i, (x, y, end) in enumerate(dots) for next_x, next_y, next_end in dots[i + 1:]
             if abs(x - next_x) <= text_height * 0.08
             and text_height * 0.18 <= abs(y - next_y) <= text_height * 0.65]
    if not pairs:
        return None
    _, label_end = min(pairs)
    # Use the actual blank column after the two dots.
    following = np.flatnonzero(ink[:, label_end:].any(axis=0))
    if following.size and following[0] > 0:
        return (left + label_end + following[0] / 2) / width
    return None


def flatten_sheet(image):
    """Rectify a prominent bright sheet surrounded by a darker background."""
    preview = image.convert("L")
    preview.thumbnail((1000, 1000))
    gray = np.asarray(preview)
    h, w = gray.shape
    if min(w, h) < 100:
        return None
    _, binary = cv2.threshold(cv2.GaussianBlur(gray, (9, 9), 0), 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    largest = max(contours, key=cv2.contourArea)
    quad = cv2.approxPolyDP(largest, .018 * cv2.arcLength(largest, True), True)
    if len(quad) != 4 or not cv2.isContourConvex(quad) or not .34 < cv2.contourArea(quad)/(w*h) < .96:
        return None
    points = quad.reshape(4, 2)
    if np.any(points < 2) or np.any(points >= (w-2, h-2)):
        return None
    # Order as top left, top right, bottom right, bottom left.
    points = points[np.argsort(points[:, 1])]
    tl, tr = sorted(points[:2], key=lambda v: v[0])
    bl, br = sorted(points[2:], key=lambda v: v[0])
    ordered = np.float32([tl, tr, br, bl]) * np.float32([image.width/w, image.height/h])
    if not cv2.isContourConvex(ordered):
        return None
    sides = np.linalg.norm(ordered - np.roll(ordered, -1, axis=0), axis=1)
    width, height = int(max(sides[::2])), int(max(sides[1::2]))
    if min(sides) < 70 or min(sides/np.roll(sides, 2)) < .45:
        return None
    corners = np.float32([[0, 0], [width-1, 0], [width-1, height-1], [0, height-1]])
    matrix = cv2.getPerspectiveTransform(ordered, corners)
    corrected = cv2.warpPerspective(np.asarray(image.convert("L")), matrix, (width, height))
    return Image.fromarray(corrected), cv2.getPerspectiveTransform(corners, ordered)


def project_box(box, aligned_size, source_size, transform):
    width, height = aligned_size
    x0, y0, x1, y1 = box
    corners = np.array([[(x0 * width, y0 * height), (x1 * width, y0 * height),
                         (x1 * width, y1 * height), (x0 * width, y1 * height)]], dtype=np.float64)
    project = cv2.perspectiveTransform if transform.shape == (3, 3) else cv2.transform
    points = project(corners, transform)[0] / source_size
    left, top = np.clip(points.min(axis=0), 0, 1)
    right, bottom = np.clip(points.max(axis=0), 0, 1)
    return (float(left), float(top), float(right), float(bottom)), points.tolist()


@contextmanager
def clip_on_disk(data):
    with TemporaryDirectory(prefix="redactor-media-", dir=WORK) as directory:
        source = Path(directory) / "input.mp4"
        source.write_bytes(data)
        yield source


def probe(path):
    if not FFPROBE.is_file() or not FFMPEG.is_file():
        raise ValueError("Для видео требуется локальный FFmpeg.")
    command = [
        str(FFPROBE), "-v", "error", "-protocol_whitelist", "file,pipe", "-f", "mov",
        "-show_entries", ("stream=codec_type,codec_name,width,height,duration,avg_frame_rate:"
                          "stream_side_data=rotation:format=duration"), "-of", "json", str(path),
    ]
    try:
        run = subprocess.run(command, capture_output=True, check=True, timeout=10,
                             creationflags=WINDOW_FLAGS)
        return json.loads(run.stdout)
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        raise ValueError("Не удалось прочитать MP4.") from error


def video_info(data):
    with clip_on_disk(data) as source:
        result = probe(source)
    streams = result.get("streams", [])
    videos = [item for item in streams if item.get("codec_type") == "video"]
    if not videos or videos[0].get("codec_name") != "h264":
        raise ValueError("Выберите MP4 с видео H.264.")
    stream = videos[0]
    width, height = stream.get("width", 0), stream.get("height", 0)
    try:
        duration_text = stream.get("duration")
        if duration_text in (None, "N/A"):
            duration_text = result.get("format", {}).get("duration", 0)
        duration = float(duration_text)
        fps = Fraction(stream.get("avg_frame_rate", "30"))
    except (TypeError, ValueError, ZeroDivisionError):
        raise ValueError("Не удалось определить длительность и частоту кадров MP4.") from None
    if not 0 < duration <= VIDEO_SECONDS or not 1 <= fps <= 60:
        raise ValueError("Допустимо видео до 60 секунд с частотой от 1 до 60 кадров/с.")
    if min(width, height) < 8 or max(width, height) > 1920 or width * height > 1920 * 1080:
        raise ValueError("Выберите видео до 1920×1080 или 1080×1920.")
    rotation = next((item["rotation"] for item in stream.get("side_data_list", []) if "rotation" in item), 0)
    if abs(rotation) % 180 == 90:
        width, height = height, width
    return {
        "width": width + width % 2, "height": height + height % 2, "duration": duration,
        "fps": str(fps), "hasAudio": any(item.get("codec_type") == "audio" for item in streams),
        "scanEveryFrame": round(duration * float(fps)) <= VIDEO_DETECTION_FRAMES,
    }


@lru_cache(maxsize=1)
def face_detector():
    return cv2.FaceDetectorYN.create(str(MODEL_DIR / "yunet.onnx"), "", (320, 320), 0.58, 0.3, 500)


@lru_cache(maxsize=1)
def plate_detector():
    return cv2.dnn.readNetFromONNX(str(MODEL_DIR / "plates.onnx"))


def expanded_box(x0, y0, x1, y1, width, height, pad):
    dx, dy = (x1 - x0) * pad, (y1 - y0) * pad
    box = [max(0, (x0 - dx) / width), max(0, (y0 - dy) / height),
           min(1, (x1 + dx) / width), min(1, (y1 + dy) / height)]
    if box[0] < box[2] and box[1] < box[3]:
        return box


def face_boxes(frame):
    height, width = frame.shape[:2]
    face = face_detector()
    scale = min(1.0, 800 / max(width, height))
    resized = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))))
    fh, fw = resized.shape[:2]
    face.setInputSize((fw, fh))
    _, faces = face.detect(resized)
    if faces is not None:
        for x, y, w, h, *_ in faces.tolist():
            box = expanded_box(x, y, x + w, y + h, fw, fh, 0.17)
            if box:
                yield box


def plate_boxes(frame):
    height, width = frame.shape[:2]
    plate = plate_detector()
    scale = 640 / max(width, height)
    resized = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))))
    canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
    ph, pw = resized.shape[:2]
    canvas[:ph, :pw] = resized
    plate.setInput(cv2.dnn.blobFromImage(canvas, scalefactor=1 / 255, swapRB=True))
    predictions = plate.forward().reshape(5, -1).T
    hits = predictions[predictions[:, 4] >= 0.27]
    if hits.size:
        boxes = np.column_stack((hits[:, :2] - hits[:, 2:4] / 2, hits[:, 2:4]))
        indices = cv2.dnn.NMSBoxes(boxes.tolist(), hits[:, 4].tolist(), 0.27, 0.4, top_k=100)
        for index in np.asarray(indices).reshape(-1):
            x, y, w, h = boxes[index].tolist()
            box = expanded_box(x, y, x + w, y + h, pw, ph, 0.14)
            if box:
                yield box


def detect_objects(frame, categories=OBJECT_CATEGORIES):
    result = []
    with DETECT_LOCK:
        if "face" in categories:
            result.extend(("face", box) for box in face_boxes(frame))
        if "plate" in categories:
            result.extend(("plate", box) for box in plate_boxes(frame))
    return result


def photo_findings(image, categories=OBJECT_CATEGORIES):
    frame = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    return [{"page": 0, "box": box, "kind": kind, "label": LABELS[kind],
             "effect": "blur", "source": "Детектор"}
            for kind, box in detect_objects(frame, categories)]


def video_args(source):
    return [str(FFMPEG), "-hide_banner", "-nostdin", "-loglevel", "error",
            "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(source)]


@contextmanager
def read_frames(source, width, height, rate):
    vf = f"setpts=PTS-STARTPTS,fps={rate},scale={width}:{height},setsar=1"
    command = video_args(source) + ["-map", "0:v:0", "-an", "-vf", vf,
                                    "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          creationflags=WINDOW_FLAGS) as reader:
        def frames():
            size = width * height * 3
            while chunk := reader.stdout.read(size):
                if len(chunk) != size:
                    raise ValueError("Кадр прочитан не полностью.")
                yield np.frombuffer(chunk, dtype=np.uint8).reshape(height, width, 3)
            if reader.wait(timeout=10):
                raise ValueError("При чтении кадров произошла ошибка.")
        try:
            yield frames()
        finally:
            if reader.poll() is None:
                reader.kill()


def overlap(a, b):
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / union


def connect_tracks(tracks, points, moment):
    used = set()
    for kind, box in points:
        best_id, score = None, 0.12
        for index, (current, keys) in enumerate(tracks):
            if current != kind or index in used or moment - keys[-1][0] > 0.52:
                continue
            shared = overlap(keys[-1][1], box)
            if shared > score:
                best_id, score = index, shared
        if best_id is None:
            tracks.append((kind, [[moment, box]]))
            used.add(len(tracks) - 1)
        else:
            tracks[best_id][1].append([moment, box])
            used.add(best_id)


def video_findings(data, info, categories=OBJECT_CATEGORIES):
    if not categories:
        return []
    token = (sha256(data).digest(),json.dumps(info,sort_keys=True),frozenset(categories))
    return POOL.once("video",token,lambda:_video_findings(data,info,categories))


def _video_findings(data,info,categories):
    with MEDIA_JOB, POOL.slot("video"), clip_on_disk(data) as source:
        size = max(info["width"], info["height"])
        scale = min(1.0, 800 / size)
        width = max(2, round(info["width"] * scale / 2) * 2)
        height = max(2, round(info["height"] * scale / 2) * 2)
        scan_rate = info["fps"] if info.get("scanEveryFrame") else str(DETECTION_FPS)
        frames_per_second = float(Fraction(scan_rate))
        tracks = []
        with read_frames(source, width, height, scan_rate) as frames:
            for index, frame in enumerate(frames):
                moment = index / frames_per_second
                if moment > VIDEO_SECONDS:
                    raise ValueError("Видео превышает допустимую длительность.")
                if moment < info["duration"]:
                    connect_tracks(tracks, detect_objects(frame, categories), round(moment, 4))
        return [
            {"page": 0, "kind": kind, "label": LABELS[kind], "effect": "solid", "source": "Детектор",
             "start": max(0, round(keys[0][0] - 0.23, 4)),
             "end": min(info["duration"], round(keys[-1][0] + 0.28, 4)), "keys": keys}
            for kind, keys in tracks if keys[0][0] < info["duration"]
        ]


def checked_box(box):
    if (not isinstance(box, list) or len(box) != 4
            or any(type(value) not in (int, float) or not 0 <= value <= 1 for value in box)
            or box[0] >= box[2] or box[1] >= box[3]):
        raise ValueError("Маска выходит за границы изображения.")
    return box


def checked_masks(items, duration=None):
    if not isinstance(items, list) or len(items) > 600:
        raise ValueError("Для экспорта допустимо до 600 масок.")
    masks = []
    for item in items:
        if not isinstance(item, dict) or item.get("effect") not in ("blur", "solid"):
            raise ValueError("Некорректный тип маски.")
        if duration is None:
            box = checked_box(item.get("box"))
            polygon = item.get("polygon")
            if polygon is not None:
                if (item["effect"] != "solid" or not isinstance(polygon, list) or not 3 <= len(polygon) <= 64
                        or any(not isinstance(point, list) or len(point) != 2
                               or any(type(value) not in (int, float) or not math.isfinite(value) or not -1 <= value <= 2 for value in point)
                               for point in polygon)):
                    raise ValueError("Некорректная форма маски.")
                pts = np.asarray(polygon, dtype=np.float32)
                if not cv2.isContourConvex(pts) or cv2.contourArea(pts) <= 1e-7:
                    raise ValueError("Некорректная форма маски.")
                masks.append((item["effect"], polygon))
            else:
                masks.append((item["effect"], box))
            continue
        start, end, keys = (item.get(key) for key in ("start", "end", "keys"))
        if (type(start) not in (int, float) or type(end) not in (int, float)
                or not 0 <= start < end <= duration + 0.001
                or not isinstance(keys, list) or not 1 <= len(keys) <= 400):
            raise ValueError("Проверьте временной интервал маски.")
        times, boxes = [], []
        for key in keys:
            if (not isinstance(key, list) or len(key) != 2 or type(key[0]) not in (int, float)
                    or not start - 0.001 <= key[0] <= end + 0.001
                    or (times and key[0] <= times[-1])):
                raise ValueError("Некорректное время ключевого кадра.")
            times.append(key[0])
            boxes.append(checked_box(key[1]))
        masks.append((item["effect"], start, end, times, boxes))
    return masks


def box_at(moment, times, boxes):
    index = bisect_right(times, moment)
    if index == 0:
        return boxes[0]
    if index == len(times):
        return boxes[-1]
    mix = (moment - times[index - 1]) / (times[index] - times[index - 1])
    return [a + (b - a) * mix for a, b in zip(boxes[index - 1], boxes[index])]


def apply_masks(frame, zones):
    height, width = frame.shape[:2]
    for effect, shape in sorted(zones, key=lambda item: item[0] == "solid"):
        if isinstance(shape[0], list):
            points = np.rint(np.asarray(shape) * (width, height)).astype(np.int32)
            cv2.fillConvexPoly(frame, points, (0, 0, 0))
            continue
        x0, y0, x1, y1 = shape
        roi = frame[math.floor(y0 * height):math.ceil(y1 * height),
                    math.floor(x0 * width):math.ceil(x1 * width)]
        h, w = roi.shape[:2]
        if effect == "solid":
            roi[:] = 0
        else:
            # Reduce detail before upsampling so fine features are removed from the export.
            grid = cv2.resize(roi, (max(1, min(6, w // 7)), max(1, min(5, h // 7))),
                              interpolation=cv2.INTER_AREA)
            roi[:] = cv2.resize(grid, (w, h), interpolation=cv2.INTER_LINEAR)


def export_photo(data, items):
    frame = np.asarray(picture(data)).copy()
    apply_masks(frame, checked_masks(items))
    return as_png(Image.fromarray(frame))


def export_video(data, info, items, preserve_audio):
    masks = checked_masks(items, info["duration"])
    w, h, fps = info["width"], info["height"], info["fps"]
    rate = float(Fraction(fps))
    with MEDIA_JOB, POOL.slot("video"), clip_on_disk(data) as source:
        output = source.with_name("redacted.mp4")
        command = [
            str(FFMPEG), "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
            "-pixel_format", "bgr24", "-video_size", f"{w}x{h}", "-framerate", fps, "-i", "pipe:0",
        ]
        if preserve_audio and info["hasAudio"]:
            command += ["-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(source),
                        "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k"]
        else:
            command += ["-map", "0:v:0", "-an"]
        command += [
            "-t", str(info["duration"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-pix_fmt", "yuv420p", "-map_metadata", "-1", "-map_chapters", "-1",
            "-movflags", "+faststart", str(output),
        ]
        with read_frames(source, w, h, fps) as frames:
            with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=WINDOW_FLAGS) as encoder:
                try:
                    for index, frame in enumerate(frames):
                        moment = index / rate
                        if moment > VIDEO_SECONDS + 0.01:
                            raise ValueError("Видео превышает допустимую длительность.")
                        if moment >= info["duration"]:
                            continue
                        frame = frame.copy()
                        apply_masks(frame, [(effect, box_at(moment, times, boxes))
                                            for effect, start, end, times, boxes in masks if start <= moment <= end])
                        encoder.stdin.write(frame.tobytes())
                    encoder.stdin.close()
                    if encoder.wait(timeout=45):
                        raise ValueError("Не удалось закодировать MP4.")
                except (BrokenPipeError, subprocess.TimeoutExpired) as error:
                    raise ValueError("Не удалось закодировать MP4.") from error
                finally:
                    if encoder.poll() is None:
                        encoder.kill()
        streams = probe(output).get("streams", [])
        expected = ["video", "audio"] if preserve_audio and info["hasAudio"] else ["video"]
        if [stream["codec_type"] for stream in streams] != expected:
            raise ValueError("Проверка обработанного видео не прошла.")
        return output.read_bytes()
