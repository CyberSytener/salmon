"""Known-name redaction on real FUNSD test scans. No OCR text in reports."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from archive_eval import inspect_export
from variants_benchmark import detect

# Frozen before running OCR. IDs of selected two-word answer fields.
FIELDS = {
    "82092117": [14],
    "82250337_0338": [13],
    "82562350": [23],
    "83443897": [17],
    "83553333_3334": [16],
    "83594639": [13],
    "83624198": [23],
    "83635935": [12],
    "83772145": [22, 30],
    "83823750": [25],
    "83996357": [13, 14],
    "86075409_5410": [23, 24],
    "86220490": [12, 13],
    "86263525": [23, 27],
    "86328049_8050": [49, 51, 53, 55, 59, 65, 67, 71, 73, 75, 78],
    "87137840": [35],
    "87528321": [66],
    "92380595": [77],
    "93106788": [19],
}
ROOT = "dataset/testing_data/"
DIGEST = "c31735649e4f441bcbb4fd0f379574f7520b42286e80b01d80b445649d54761f"


def fields(archive, key):
    form = json.loads(archive.read(ROOT + "annotations/" + key + ".json"))["form"]
    by_id = {item["id"]: item for item in form}
    return [by_id[i] for i in FIELDS[key]]


def check(archive, key, roster):
    entries = fields(archive, key)
    targets = [[w["box"] for w in entry["words"]] for entry in entries]
    png = archive.read(ROOT + "images/" + key + ".png")
    pix = pdf.Pixmap(png)
    w, h = pix.width, pix.height
    with pdf.open() as doc:
        page = doc.new_page(width=w, height=h)
        blank = doc.tobytes()
        page.insert_image(page.rect, stream=png)
        source = doc.tobytes()
        lines, failed, opts = server.scan_text_inputs(page, {"name"})
        if failed:
            raise RuntimeError("OCR failed on " + key)
        hits = json.loads(json.dumps(detect(lines, opts, roster)))
        english, failed = server.page_lines(page, language="eng")
        if failed:
            raise RuntimeError("English OCR failed on " + key)
        extra = detect(english, {"raster_text": True, "page_aspect": h / w}, roster)
        image = np.asarray(server.page_image(page, 2400).convert("L"))

    stats = Counter(pages=1, fields=len(entries))
    masks = [m for m in hits if not m.get("reviewOnly")]
    accepted = []
    for hit in hits:
        if not hit.get("reviewOnly"):
            continue
        a, b, c, d = hit["box"]
        matches = []
        for entry in entries:
            x, y, u, v = entry["box"]
            if a < (x + u) / (2 * w) < c and b < (y + v) / (2 * h) < d:
                matches.append(entry["text"])
        if matches == [hit["suggestion"]]:
            accepted.append(hit)
        else:
            stats["unverified"] += 1
    stats["confirmed"] += len(accepted)
    stages = [("direct", masks)]
    if accepted:
        stages.append(("reviewed", masks + accepted))
    combined = masks + accepted
    for item in extra:
        if not item.get("reviewOnly") and not any(
            server.media.overlap(old["box"], item["box"]) > 0.5 for old in combined
        ):
            combined.append(json.loads(json.dumps(item)))
            stats["english_added"] += 1
    if stats["english_added"]:
        stages.append(("combined", combined))
    for stage, items in stages:
        # A black source pixel alone cannot prove the mask covered it.
        # Repeat the same export on white paper, using the original ink map.
        missed, _ = inspect_export(server.export_pdf(source, items), targets, image)
        uncovered, _ = inspect_export(server.export_pdf(blank, items), targets, image)
        stats[stage + "_visible"] += len(missed)
        unsafe = set(missed) | set(uncovered)
        stats[stage + "_unsafe"] += len(unsafe)
        for i in unsafe:
            x, y, u, v = entries[i]["box"]
            center = any(
                a < (x + u) / (2 * w) < c and b < (y + v) / (2 * h) < d
                for a, b, c, d in (m["box"] for m in items)
            )
            stats[stage + ("_partial" if center else "_no_center")] += 1
    if not accepted:
        for k in list(stats):
            if k.startswith("direct_"):
                stats[k.replace("direct_", "reviewed_")] = stats[k]
    if not stats["english_added"]:
        for k in list(stats):
            if k.startswith("reviewed_"):
                stats[k.replace("reviewed_", "combined_")] = stats[k]
    return stats


def run(path):
    if sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Expected original FUNSD dataset.zip")
    total = Counter()
    with ZipFile(path) as archive:
        names = sorted({e["text"] for key in FIELDS for e in fields(archive, key)})
        for key in FIELDS:
            stats = check(archive, key, names)
            print(key, dict(stats), flush=True)
            total.update(stats)
    print("TOTAL", len(names), dict(total))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
