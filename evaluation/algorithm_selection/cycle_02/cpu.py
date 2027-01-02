"""Paired complete CPU runs on two 2848 raster versions."""

from acquire import *
from features import page, document


def run():
    t = clock()
    templates, _ = forms.load_templates(root)
    init = (clock() - t) * 1000
    samples = []
    cases = read(root / "cases.json")[-2:]
    for rep in range(4):
        for j, d in enumerate(cases):
            data = (root / (d["key"] + ".pdf")).read_bytes()
            for mode in (["O0", "O9"] if (j + rep) % 2 == 0 else ["O9", "O0"]):
                t = clock()
                with pdf.open(stream=data, filetype="pdf") as doc:
                    p = doc[0]
                    ev, ctx = timed(p)
                    with ctx:
                        lines, failed, opts = server.scan_text_inputs(
                            p, server.TEXT_CATEGORIES
                        )
                    assert not failed
                    m = scan(lines, opts)
                    u = clock()
                    x = document(
                        [
                            page(
                                [s for s, _ in lines.values()],
                                [b for _, spans in lines.values() for _, _, b in spans],
                                False,
                            )
                        ]
                    )
                    v = clock()
                    extra = mode == "O9" and not x["layer"]
                    w = clock()
                    if extra:
                        g, fail = geometry(forms.gray(p), templates)
                        assert not fail
                        m = merge(m, g)
                    end = clock()
                    orig = forms.gray(p)
                z = verify(data, m, orig, d["gold"])
                total = (end - t) * 1000 + z["export_ms"] + z["verify_ms"]
                samples.append(
                    dict(
                        z,
                        rep=rep,
                        case=j,
                        mode=mode,
                        total_ms=total,
                        pre_export_ms=(end - t) * 1000,
                        ocr_ms=sum(a["ms"] for a in ev),
                        feature_ms=(v - u) * 1000,
                        route_ms=(w - v) * 1000,
                        geometry_ms=(end - w) * 1000,
                        share=(w - u) * 1000 / total,
                    )
                )
    out = dict(
        load_ms=init,
        peak_ram=psutil.Process().memory_info().peak_wset / 2**20,
        samples=samples,
    )
    for k in ["O0", "O9"]:
        group = [r for r in samples if r["mode"] == k and r["rep"]]
        out[k] = {
            f: np.percentile([r[f] for r in group], [50, 95]).tolist()
            for f in group[0]
            if f.endswith("_ms") or f == "share"
        }
    out["paired_change"] = np.percentile(
        [
            next(
                z["total_ms"]
                for z in samples
                if z["case"] == r["case"] and z["rep"] == r["rep"] and z["mode"] == "O9"
            )
            / r["total_ms"]
            - 1
            for r in samples
            if r["mode"] == "O0" and r["rep"]
        ],
        [5, 50, 95],
    ).tolist()
    save("cpu.json", out)
    print(out["O0"], out["O9"], out["paired_change"])


if __name__ == "__main__":
    run()
