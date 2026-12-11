"""Test video export for retained visual signal using pairs of synthetic clips."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outputs/redactor"))
import media

WIDTH, HEIGHT, FPS, FRAMES = 320, 240, 24, 48
SECRET = [[0, 1, 0, 1, 1, 0], [1, 1, 0, 0, 0, 1]]


def bounds(i):
    left = 32 + 2 * i
    return left, 64, left + 144, 164


def make_frames(pattern):
    y, x = np.indices((HEIGHT, WIDTH))
    background = ((x // 3 + y // 4) % 60 + 87).astype(np.uint8)
    frames = []
    for i in range(FRAMES):
        a, b, c, d = bounds(i)
        image = np.repeat(background[..., None], 3, axis=2)
        tiles = np.where(np.array(pattern), 235, 21).astype(np.uint8)
        stripe = np.repeat(np.repeat(tiles, 50, axis=0), 24, axis=1)
        image[b:d, a:c] = stripe[..., None]
        frames.append(image)
    return np.array(frames)


def write_source(path, frames, variant):
    command = [
        str(media.FFMPEG), "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "pipe:0", "-f", "lavfi", "-i",
        f"sine=frequency={440 + 220 * variant}:duration=2", "-c:v", "libx264rgb", "-crf", "0",
        "-pix_fmt", "bgr24", "-c:a", "aac", "-metadata", f"comment=PRIVATE-{variant}", str(path),
    ]
    subprocess.run(command, input=frames.tobytes(), check=True)


def frames_from(path):
    with media.read_frames(path, WIDTH, HEIGHT, str(FPS)) as sequence:
        result = np.array(list(sequence))
    if len(result) != FRAMES:
        raise ValueError(f"{path.name}: expected {FRAMES} frames, received {len(result)}")
    return result


def metadata(path):
    raw = subprocess.check_output([str(media.FFPROBE), "-v", "error", "-show_chapters", "-show_streams",
                                   "-show_format", "-of", "json", str(path)])
    return json.loads(raw)


def recovery(frames, pattern):
    bit_total = 0
    matching_frames = 0
    for i, frame in enumerate(frames):
        x, y, _, _ = bounds(i)
        guesses = [[bool(frame[y + j * 50 + 21:y + j * 50 + 29, x + k * 24 + 9:x + k * 24 + 15].mean() > 128)
                    for k in range(6)] for j in range(2)]
        matches = int(np.sum(np.array(guesses) == np.array(pattern)))
        bit_total += matches
        matching_frames += matches == 12
    return {"bits_correct": bit_total, "bits_total": 12 * FRAMES,
            "frames_with_complete_pattern": matching_frames}


def evaluate(root):
    root.mkdir(parents=True, exist_ok=False)
    patterns = [SECRET, [[1 - bit for bit in row] for row in SECRET]]
    results = {}
    originals = []
    track = []
    for i in (0, FRAMES - 1):
        x, y, x1, y1 = bounds(i)
        track.append([i / FPS, [x / WIDTH, y / HEIGHT, x1 / WIDTH, y1 / HEIGHT]])
    for j, pattern in enumerate(patterns):
        original = root / f"fixture-{j}.mp4"
        supplied = make_frames(pattern)
        write_source(original, supplied, j)
        originals.append(frames_from(original))
        if not np.array_equal(supplied, originals[-1]):
            raise ValueError("The source encoder altered the positive control")
    for effect in ("blur", "solid"):
        pixels, artifacts, measurements = [], [], []
        for j, pattern in enumerate(patterns):
            data = (root / f"fixture-{j}.mp4").read_bytes()
            info = media.video_info(data)
            output = root / f"{effect}-{j}.mp4"
            mask = {"effect": effect, "start": 0, "end": info["duration"], "keys": track}
            output.write_bytes(media.export_video(data, info, [mask], preserve_audio=False))
            decoded = frames_from(output)
            probe = metadata(output)
            tags = probe["format"].get("tags", {})
            measurements.append({**recovery(decoded, pattern),
                                 "streams": [stream["codec_type"] for stream in probe["streams"]],
                                 "chapters": len(probe["chapters"]), "private_tag_retained":
                                 any("PRIVATE-" in val for val in tags.values()),
                                 "mean_public_pixel_error": float(np.abs(
                                     decoded[:, 10:55].astype(float) - originals[j][:, 10:55]).mean())})
            pixels.append(decoded)
            artifacts.append(hashlib.sha256(output.read_bytes()).hexdigest())
        results[effect] = {"identical_files": artifacts[0] == artifacts[1],
                           "identical_decoded_frames": bool(np.array_equal(*pixels)),
                           "different_frames": int((pixels[0] != pixels[1]).any(axis=(1, 2, 3)).sum()),
                           "fixtures": measurements}
    (root / "video-report.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results))


def check_tracks(bundle, root):
    gold_path = ROOT / "work/pilot-kit/targets.json"
    truth = json.loads(gold_path.read_text(encoding="utf-8"))
    files = []
    for variant, case in truth.items():
        data = (bundle / "Pilot/Cases" / variant / "video.mp4").read_bytes()
        info = media.video_info(data)
        width, height = info["width"], info["height"]
        chosen = media.video_findings(data, info)
        if not chosen or any(track["effect"] != "solid" for track in chosen):
            raise ValueError(f"{variant}: detected video tracks must default to opaque")
        output = root / f"{variant}-default.mp4"
        output.write_bytes(media.export_video(data, info, chosen, preserve_audio=False))
        counts = {kind: {"opportunities": 0, "at_least_99_percent": 0, "minimum": 1.0}
                  for kind in media.OBJECT_CATEGORIES}
        status_minimum = 1.0
        status = np.s_[round(.79 * height):round(.86 * height), round(.06 * width):round(.49 * width)]
        with (media.clip_on_disk(data) as original,
              media.read_frames(original, width, height, info["fps"]) as sources,
              media.read_frames(output, width, height, info["fps"]) as exports):
            for source, frame, targets in zip(sources, exports, case["video"], strict=True):
                match = media.cv2.matchTemplate(frame[status], source[status], media.cv2.TM_CCOEFF_NORMED)
                status_minimum = min(status_minimum, match.item())
                for target in targets:
                    x, y, x1, y1 = [round(value * dimension)
                                     for value, dimension in zip(target["box"], (width, height, width, height))]
                    coverage = float((frame[y:y1, x:x1].max(axis=2) < 32).mean())
                    report = counts[target["kind"]]
                    report["opportunities"] += 1
                    report["at_least_99_percent"] += coverage >= .99
                    report["minimum"] = min(report["minimum"], coverage)
        extracted = metadata(output)
        streams = [item["codec_type"] for item in extracted["streams"]]
        files.append({"fixture": variant, "auto_tracks": len(chosen), "effect": "solid", "coverage": counts,
                      "streams": streams, "chapters": len(extracted["chapters"]),
                      "min_status_correlation": status_minimum,
                      "passed": (streams == ["video"] and not extracted["chapters"] and status_minimum >= .8
                                 and all(row["opportunities"] == row["at_least_99_percent"]
                                         for row in counts.values()))})
    (root / "automatic-tracks.json").write_text(json.dumps(files, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(files), flush=True)
    if not all(row["passed"] for row in files):
        raise SystemExit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tracks-bundle", type=Path)
    args = parser.parse_args()
    if args.tracks_bundle:
        check_tracks(args.tracks_bundle, args.output)
    else:
        evaluate(args.output)
