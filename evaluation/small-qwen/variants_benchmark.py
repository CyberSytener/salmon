"""Aggregate-only local evaluation. Raw BRREG names and images stay in memory."""

import json, sys
from pathlib import Path
from collections import Counter
import numpy as np
import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server, phrase_index
from archive_eval import inspect_export


def names(folder):
    unique = {}
    for path in sorted(folder.glob("brreg-*.raw.json")):
        data = json.loads(path.read_bytes())
        for group in (data.get("roles") or {}).get("rollegrupper", []):
            for role in group["roller"]:
                parts = (role.get("person") or {}).get("navn") or {}
                name = " ".join(
                    parts[k].strip()
                    for k in ("fornavn", "mellomnavn", "etternavn")
                    if parts.get(k)
                )
                if not role.get("fratraadt") and name:
                    unique.setdefault(phrase_index._name_key(name), name)
    return list(unique.values())


def render(batch, dpi, quality):
    with pdf.open() as doc, pdf.open() as raster:
        p = doc.new_page(width=600, height=800)
        font = Path("C:/Windows/Fonts/arial.ttf")
        p.insert_font(fontname="test", fontfile=str(font))
        for i, name in enumerate(batch):
            p.insert_text((55, 80 + i * 56), name, fontsize=13, fontname="test")
        targets = []
        for i in range(len(batch)):
            words = [
                list(w[:4])
                for w in p.get_text("words")
                if abs(w[1] - (80 + i * 56)) < 25
            ]
            assert words and max(w[2] for w in words) < 595
            targets.append(words)
        scan = raster.new_page(width=600, height=800)
        scan.insert_image(
            scan.rect,
            stream=p.get_pixmap(dpi=dpi).tobytes("jpeg", jpg_quality=quality),
            keep_proportion=False,
        )
        return raster.tobytes(), targets


def detect(lines, opts, terms):
    modules = phrase_index.compile_dictionaries(
        {"name": {"terms": terms, "exceptions": []}},
        server.TEXT_CATEGORIES,
        review_names=True,
    )
    return server.scan_page(0, lines, False, {"name"}, modules=modules, **opts)[0]


def measure(roster, dpi, quality):
    stats = Counter()
    for offset in range(0, len(roster), 12):
        batch = roster[offset : offset + 12]
        source, targets = render(batch, dpi, quality)
        with pdf.open(stream=source, filetype="pdf") as doc:
            page = doc[0]
            lines, failed, opts = server.scan_text_inputs(page, {"name"})
            if failed:
                raise RuntimeError("OCR failed")
            items = detect(lines, opts, roster)
            direct = [m for m in items if not m.get("reviewOnly")]
            confirmed = direct.copy()
            for item in items:
                if not item.get("reviewOnly"):
                    continue
                a, b, c, d = item["box"]
                candidates = [
                    name
                    for i, name in enumerate(batch)
                    if b * 800 < 80 + i * 56 < d * 800 + 4
                ]
                if candidates == [item["suggestion"]]:
                    confirmed.append(item)
                    stats["right_suggestion"] += 1
                else:
                    stats["wrong_suggestion"] += 1
            absent = detect(
                lines, opts, roster[:offset] + roster[offset + len(batch) :]
            )
            stats["absent_suggestions"] += sum(
                bool(m.get("reviewOnly")) for m in absent
            )
            stats["absent_exact"] += sum(not m.get("reviewOnly") for m in absent)
            image = np.asarray(server.page_image(page, 2400).convert("L"))
            for key, masks in (
                ("exact_missed", direct),
                ("reviewed_missed", confirmed),
            ):
                output = server.export_pdf(source, json.loads(json.dumps(masks)))
                stats[key] += len(inspect_export(output, targets, image)[0])
    print(dpi, quality, len(roster), dict(stats), flush=True)


if __name__ == "__main__":
    roster = names(Path(sys.argv[1]))
    assert 12 < len(roster) <= 256
    for settings in [(110, 60), (85, 45)]:
        measure(roster, *settings)
