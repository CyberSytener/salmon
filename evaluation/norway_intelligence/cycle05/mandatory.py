"""Post-freeze safety audit. Never changes the test panel or policy."""

from run import *
from common04 import inputs, local
from metrics import raster
from score import np, pdf
from collections import Counter
import tempfile

stats = Counter()
with tempfile.TemporaryDirectory(dir=work) as tmp:
    path = Path(tmp) / "check.pdf"
    for i, text in inputs("test"):
        lines = dict(read(local / (i + ".lines")))
        base = base_hits(i, lines, False)
        mandatory = {x.bounding_box for x in base if x.mandatory}
        fixed = {x.bounding_box for x in base if x.mandatory or not x.review_only}
        ev, _ = normalize(i, text, lines, read(local / (i + ".pred"))["spans"])
        masks, pending, _ = policy(i, lines, base, ev, False)
        assert mandatory <= fixed <= masks
        stats.update(pages=1, mandatory=len(mandatory), fixed=len(fixed))
        if not mandatory:
            continue
        data = (local / (i + ".pdf")).read_bytes()
        with pdf.open(stream=data, filetype="pdf") as doc:
            ink = np.asarray(s.page_image(doc[0], 2400).convert("L")) < 150
        for stage, boxes in [("preview", masks), ("confirm", masks.union(*pending))]:
            items = [dict(page=0, kind="other", box=list(b)) for b in sorted(boxes)]
            output = s.export_pdf(data, items)
            s.pdf_verify.verify_exported_pdf(output, 1, s.masks_by_page(items, 1))
            path.write_bytes(output)
            check = raster(path, ink, boxes)
            assert all(check(b) == "full" for b in mandatory)
            stats[stage + "Full"] += len(mandatory)
assert stats["mandatory"] == 45
save(raw5 / "mandatory.json", stats)
print(stats)
