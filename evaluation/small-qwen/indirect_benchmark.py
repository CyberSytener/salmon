"""Evaluate only aggregate risk on local BRREG records. No identifying output."""

import json, sys
from pathlib import Path
from collections import Counter
import pymupdf as pdf
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
from archive_eval import inspect_export


def population(folder):
    seen = set()
    rows = []
    for path in sorted(folder.glob("brreg-*.raw.json")):
        data = json.loads(path.read_bytes())
        place = data["entity"]["forretningsadresse"].get("kommune")
        for group in (data.get("roles") or {}).get("rollegrupper", []):
            for role in group["roller"]:
                person = role.get("person") or {}
                if (
                    role.get("fratraadt")
                    or not person.get("navn")
                    or not person.get("fodselsdato")
                    or not place
                ):
                    continue
                # Use local name + birth date only for deduplication, never as model inputs.
                key = (
                    json.dumps(person["navn"], sort_keys=True).casefold(),
                    person["fodselsdato"],
                )
                if key in seen:
                    continue
                seen.add(key)
                rows.append(
                    (place, role["type"]["beskrivelse"], person["fodselsdato"][:4])
                )
    return rows


def render(rows, scan):
    with pdf.open() as doc:
        p = doc.new_page(width=600, height=800)
        targets = []
        for i, (place, role, year) in enumerate(rows):
            y = 45 + 94 * i
            for j, text in enumerate(
                ("Rolle: " + role, "Kommune: " + place, "Fødselsår: " + year)
            ):
                p.insert_text((45, y + 18 * j), text, fontsize=12)
            box = pdf.Rect(40, y + 21, 350, y + 41)
            hits = p.search_for(year, clip=box)
            assert len(hits) == 1
            targets.append([list(hits[0])])
        if not scan:
            return doc.tobytes(), targets
        with pdf.open() as raster:
            page = raster.new_page(width=600, height=800)
            page.insert_image(
                page.rect,
                stream=p.get_pixmap(dpi=150).tobytes("jpeg", jpg_quality=70),
                keep_proportion=False,
            )
            return raster.tobytes(), targets


def check(rows, scan):
    counts = Counter(rows)
    seen = Counter()
    for offset in range(0, len(rows), 8):
        batch = rows[offset : offset + 8]
        source, targets = render(batch, scan)
        with pdf.open(stream=source, filetype="pdf") as doc:
            page = doc[0]
            lines, failed, opts = server.scan_text_inputs(
                page, {"other"}, review_indirect=True
            )
            if failed:
                raise RuntimeError("OCR failed")
            findings, _ = server.scan_page(
                0, lines, False, {"other"}, review_indirect=True, **opts
            )
            items = [m for m in findings if m.get("reviewOnly")]
            output = server.export_pdf(source, json.loads(json.dumps(items)))
            image = np.asarray(server.page_image(page, 2400).convert("L"))
            missed, _ = inspect_export(output, targets, image)
            seen["incomplete"] += len(missed)
            matched = set()
            for m in items:
                a, b, c, d = m["box"]
                hits = [
                    i
                    for i, ((x, y, u, v),) in enumerate(targets)
                    if a <= (x + u) / 1200 <= c and b <= (y + v) / 1600 <= d
                ]
                if len(hits) == 1:
                    matched.add(hits[0])
                else:
                    seen["off_target"] += 1
            for i, row in enumerate(batch):
                seen[
                    ("unique" if counts[row] == 1 else "shared")
                    + ("_flagged" if i in matched else "_missed")
                ] += 1
    print("scan" if scan else "text", dict(seen), flush=True)
    return seen


if __name__ == "__main__":
    rows = population(Path(sys.argv[1]))
    assert rows
    print(
        "records",
        len(rows),
        "unique triples",
        sum(v == 1 for v in Counter(rows).values()),
        "unique pairs",
        sum(v == 1 for v in Counter(r[:2] for r in rows).values()),
        flush=True,
    )
    for scan in (False, True):
        totals = check(rows, scan)
        assert not totals["off_target"] and not totals["incomplete"]
        assert totals["unique_flagged"] + totals["shared_flagged"] == len(rows)
    # Leave one attribute out, preserving the labels and real values of the other two.
    from indirect import suggestions

    controls = alarms = 0
    for place, role, year in rows:
        fields = ["Kommune: " + place, "Rolle: " + role, "Fødselsår: " + year]
        for absent in range(3):
            text = " | ".join(s for i, s in enumerate(fields) if i != absent)
            controls += 1
            alarms += bool(
                list(suggestions({1: (text, [(0, len(text), (0, 0, 1, 1))])}))
            )
    print("two-field controls", controls, "warnings", alarms)
    assert alarms == 0
