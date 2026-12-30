from common import *
import server as s, pymupdf as pdf, psutil

proc = psutil.Process()
packs = s.salmon_packs.load_builtin_packs()
assert len(packs) == 3 and all(
    x["mode"] == "DISABLED" for x in s.saap_hooks.REGISTRY.status().values()
)
for i in read(here / "plan.json")["order"]:
    b = (lab / "inputs" / (i + ".pdf")).read_bytes()
    t = ms()
    with pdf.open(stream=b, filetype="pdf") as d:
        page = d[0]
        raster = not page.get_text("words")
        lines, failed = s.page_lines(page)
    parse = ms() - t
    t = ms()
    items, status = s.scan_page(
        0, lines, False, raster_text=raster, review_indirect=True
    )
    items.extend(
        s.salmon_packs.scan_lines_with_packs(lines, packs, categories=s.TEXT_CATEGORIES)
    )
    unique = {}
    for a in items:
        key = a["kind"], tuple(a["box"])
        unique.setdefault(key, [*key, bool(a.get("reviewOnly"))])
    row = dict(
        boxes=list(unique.values()),
        dt=ms() - t,
        parse=parse,
        failed=failed,
        raster=raster,
        ram=proc.memory_info().peak_wset,
    )
    save(lab / (i + ".lines"), lines)
    save(lab / (i + ".N0"), row)
print("N0 complete")
