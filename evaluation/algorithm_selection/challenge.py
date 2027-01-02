"""Development probes only. No files containing examples or output images."""

from pdf_probe import pdf, server, Path, json, sys
from features import page, document
from photo_names import run
import contextlib, io


def check(folder):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        run(folder)
    rows = stream.getvalue().splitlines()
    assert len(rows) == 10
    result = {
        stage: sum(" " + stage + " 0 warning" in line for line in rows)
        for stage in ("direct", "reviewed")
    }
    scores = {}
    for language, heading, label in [
        ("nb", "Jeg har ikke", "Kundenummer"),
        ("nn", "Eg har ikkje", "Kundenummer"),
        ("en", "New table", "Client number"),
        ("de", "Neue Tabelle", "Kundennummer"),
    ]:
        with pdf.open() as doc:
            p = doc.new_page(width=460, height=260)
            p.insert_text((30, 45), heading, fontsize=14)
            p.insert_text((50, 115), label, fontsize=15)
            p.insert_text((182, 115), "12345", fontsize=15)
            for y in [90, 130]:
                p.draw_line((35, y), (290, y))
            for x in [35, 170, 290]:
                p.draw_line((x, 90), (x, 130))
            image = p.get_pixmap(dpi=150).tobytes("png")
            p = doc.new_page(width=460, height=260)
            p.insert_image(p.rect, stream=image)
            pages = []
            hits = []
            for p in doc:
                lines, failed, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
                found, _ = server.scan_page(p.number, lines, False, **opts)
                pages.append(
                    page(
                        [s for s, _ in lines.values()],
                        [b for _, spans in lines.values() for _, _, b in spans],
                        not opts["raster_text"],
                    )
                )
                hits.append(
                    dict(
                        located=any(
                            m["kind"] == "identifier" and m["text"] == "12345"
                            for m in found
                        ),
                        failed=failed,
                    )
                )
            assert document(pages)["mixed"]
            scores[language] = hits
    return dict(photo_zero_masks=result, mixed_tables=scores)


if __name__ == "__main__":
    Path("challenge.json").write_text(json.dumps(check(Path(sys.argv[1])), indent=2))
