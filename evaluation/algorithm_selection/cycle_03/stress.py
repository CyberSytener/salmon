"""Synthetic transformations and repeated development-only latency. Never touch the seal."""

from recovery import *
from acquire import verify, read, root, clock
from sources import BASE, json
from refine import refine
from review_adapter import preview
from address import proposals
import psutil, cv2 as cv


def challenge():
    rng = np.random.default_rng(42)
    blank = np.full((450, 600), 255, np.uint8)
    for i in range(7):
        cv.putText(
            blank,
            "FORM SECTION " + str(i),
            (15, i * 50 + 32),
            cv.FONT_HERSHEY_SIMPLEX,
            0.52,
            0,
            1,
        )
    cv.rectangle(blank, (220, 155), (565, 210), 0, 1)
    box = [220 / 600, 155 / 450, 565 / 600, 210 / 450]
    trials = {}
    for op in (
        "clean",
        "noise",
        "shift",
        "second_line",
        "outside",
        "tilt",
        "scale",
        "version",
    ):
        im = blank.copy()
        if op == "version":
            im[:100] = 255
        target = np.full_like(blank, 255)
        cv.putText(
            target,
            "TEST",
            (230 + (315 if op == "shift" else 0), 185 if op != "outside" else 250),
            cv.FONT_HERSHEY_SIMPLEX,
            0.6,
            0,
            2,
        )
        if op == "second_line":
            cv.putText(target, "OTHER", (231, 203), cv.FONT_HERSHEY_SIMPLEX, 0.4, 0, 1)
        if op == "noise":
            im = np.clip(im.astype(float) + rng.normal(0, 35, im.shape), 0, 255).astype(
                "uint8"
            )
        if op in ("tilt", "scale"):
            mat = cv.getRotationMatrix2D(
                (300, 225), 3 if op == "tilt" else 0, 1.06 if op == "scale" else 1
            )
            im = cv.warpAffine(im, mat, (600, 450), borderValue=255)
            target = cv.warpAffine(target, mat, (600, 450), borderValue=255)
        bs, refused = refine(np.minimum(im, target), blank, [box], {}, 6)
        a, b, c, d = np.rint(np.array(bs[0]) * [600, 450, 600, 450]).astype(int)
        missing = target < 145
        missing[b:d, a:c] = False
        trials[op] = dict(refused=refused, uncovered=int(missing.sum()))
    return trials


def latency():
    d = read(root / "cases.json")[-1]
    data = (root / (d["key"] + ".pdf")).read_bytes()
    out = []
    with pdf.open(stream=data, filetype="pdf") as doc:
        p = doc[0]
        im = forms.gray(p)
        lines, fail, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
        assert not fail
        base = server.scan_page(0, lines, False, **opts)[0]
        for j in range(4):
            for dpi in ([240, 300] if j % 2 == 0 else [300, 240]):
                t = clock()
                more, events = recover(p, lines, base, dpi)
                ms = (clock() - t) * 1000
                assert more[: len(base)] == base
                out.append(
                    dict(
                        rep=j,
                        dpi=dpi,
                        ms=ms,
                        events=events,
                        **verify(data, more, im, d["gold"])
                    )
                )
        assert preview(base)[0] is base
        assert preview(base, enabled=True, fields=[dict(unexpected=1)])[3]
    return out


if __name__ == "__main__":
    out = dict(
        scenarios=challenge(),
        timings=latency(),
        peak_ram=psutil.Process().memory_info().peak_wset / 2**20,
    )
    print(
        out["scenarios"],
        [(r["dpi"], round(r["ms"]), r["hits"][-1]) for r in out["timings"]],
    )
    (BASE / "stress.json").write_text(json.dumps(out, indent=2))
