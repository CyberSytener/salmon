from threats import *
import tempfile

doc, path, lines = next(inputs())
ctx, batch = bind_ledger(doc, path, lines)
d = read(work6 / "A.pred")
with tempfile.TemporaryDirectory(dir=work6) as tmp:
    other = Path(tmp) / "changed.pdf"
    other.write_bytes(path.read_bytes() + b"\n")
    for p, l in [(other, lines), (path, dict(reversed(list(lines.items()))))]:
        r = process(
            doc,
            p,
            l,
            dict(d, source=digest(p), layout=fingerprint(list(l.items()))),
            batch,
            SCOPE,
        )
        assert r["failed"] and not r["release"] and not kept(r)
